import asyncio
import base64
import csv
import hmac
import io
import json
import time
import uuid
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlparse

import httpx
from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from water_meter_ocr import telemetry
from water_meter_ocr.auth import AuthStore
from water_meter_ocr.config import Settings
from water_meter_ocr.pipeline import WaterMeterPipeline
from water_meter_ocr.schemas import OCRResponse
from water_meter_ocr.telemetry import RequestRecord, TelemetryStore

def should_record(path: str) -> bool:
    """Allowlist for what counts as application traffic.

    A denylist is not enough: browsers request /favicon.ico, crawlers may fetch
    /robots.txt, and every such miss would otherwise appear as a 404 "issue" on the
    dashboard. Only real API calls and the health probe are recorded.
    """
    if path == "/health":
        return True
    return (
        path.startswith("/api/")
        and not path.startswith("/api/v1/telemetry")
        and not path.startswith("/api/v1/model")
        and not path.startswith("/api/v1/benchmark")
    )

# Built dashboard assets (dashboard/ is built into this directory by `pnpm build`).
_DASHBOARD_DIR = Path(__file__).parent / "static" / "dashboard"

_RANGE_UNITS = {"s": 1_000, "m": 60_000, "h": 3_600_000, "d": 86_400_000}
_DEFAULT_RANGE_MS = _RANGE_UNITS["h"]


def now_ms() -> int:
    return int(time.time() * 1000)


def range_to_ms(value: str) -> int:
    """Parse '30s' | '15m' | '1h' | '24h' | '7d' into milliseconds."""
    text = (value or "").strip().lower()
    if len(text) >= 2:
        unit = text[-1]
        if unit in _RANGE_UNITS:
            try:
                return max(int(float(text[:-1]) * _RANGE_UNITS[unit]), 1_000)
            except ValueError:
                pass
    return _DEFAULT_RANGE_MS


class Base64OCRRequest(BaseModel):
    image_base64: str = Field(..., description="Base64-encoded image string (JPEG, PNG, WebP)")


class UrlOCRRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2048, description="HTTP/HTTPS URL of a water meter image")


class BenchmarkRequest(BaseModel):
    dataset_dir: str = Field(default="dataset", max_length=260)
    sample_size: int = Field(default=10, ge=1, le=200)
    mode: Literal["pipeline", "stage2"] = Field(default="pipeline")
    tolerance_m3: float = Field(default=0.05, ge=0.0, le=10.0)


class DeviceCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    location: str = Field(default="", max_length=120)


def create_app(
    pipeline: Optional[WaterMeterPipeline] = None,
    settings: Optional[Settings] = None,
    use_dummy: Optional[bool] = None,
    telemetry_store: Optional[TelemetryStore] = None,
    auth_store: Optional[AuthStore] = None,
) -> FastAPI:
    """FastAPI application factory for Water Meter OCR service."""
    cfg = settings or Settings()
    if use_dummy is None:
        use_dummy = cfg.use_dummy
    pipe = pipeline or WaterMeterPipeline(settings=cfg, use_dummy=use_dummy)

    store = telemetry_store
    if store is None and cfg.telemetry_enabled:
        store = TelemetryStore(cfg.telemetry_db_path, cfg.telemetry_retention_days)

    # Keys and devices share the telemetry database so one file holds all local state.
    auth = auth_store
    if auth is None:
        auth = AuthStore(cfg.telemetry_db_path if cfg.telemetry_enabled else ":memory:")

    app = FastAPI(
        title=cfg.app_name,
        description="High-performance Water Meter OCR API using Google SigLIP 2 and Ultralytics YOLO26",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.state.telemetry = store
    app.state.auth = auth

    def persist(
        trace_id: str,
        request: Request,
        status_code: int,
        elapsed_ms: float,
        context: dict,
        identity: Optional[dict],
    ) -> None:
        """Write one row. Telemetry must never be able to break a request."""
        if store is None:
            return
        try:
            store.record(
                RequestRecord(
                    ts_ms=now_ms(),
                    trace_id=trace_id,
                    method=request.method,
                    path=request.url.path,
                    status=status_code,
                    latency_ms=round(elapsed_ms, 2),
                    stage1_ms=float(context.get("stage1_ms", 0.0) or 0.0),
                    stage2_ms=float(context.get("stage2_ms", 0.0) or 0.0),
                    rotation_ms=float(context.get("rotation_ms", 0.0) or 0.0),
                    rotation_angle=float(context.get("rotation_angle", 0.0) or 0.0),
                    rotation_method=str(context.get("rotation_method", "none")),
                    success=bool(context.get("success", False)),
                    error_code=context.get("error_code"),
                    env=cfg.telemetry_env,
                    api_key_id=(identity or {}).get("key_id"),
                    device_id=(identity or {}).get("device_id"),
                    device_name=(identity or {}).get("device_name"),
                )
            )
        except Exception:
            pass

    @app.middleware("http")
    async def record_request(request: Request, call_next):
        """Authenticate, time the request, tag it with a trace id, and persist one row."""
        path = request.url.path
        if store is None or not should_record(path):
            return await call_next(request)

        trace_id = uuid.uuid4().hex
        presented = request.headers.get("X-API-Key")
        identity = auth.authenticate(presented) if presented else None

        # Key enforcement is scoped to OCR paths and is off unless configured, so a
        # staged rollout can mint keys while the endpoints are still open.
        denial: Optional[str] = None
        denial_status = status.HTTP_401_UNAUTHORIZED

        # Credential management fails closed here rather than only in the route: a
        # route-level check runs after body validation, so an unauthenticated caller
        # with a malformed body would get 422 instead of 403.
        if path.startswith("/api/v1/devices") and request.method in ("POST", "DELETE"):
            if not cfg.admin_token:
                denial = "Device management is disabled. Set OCR_ADMIN_TOKEN to enable it."
                denial_status = status.HTTP_403_FORBIDDEN
            elif not hmac.compare_digest(
                request.headers.get("X-Admin-Token", ""), cfg.admin_token
            ):
                denial = "Invalid admin token"

        if denial is None and cfg.require_api_key and path.startswith("/api/v1/ocr"):
            if presented is None:
                denial = "API key required"
            elif identity is None:
                denial = "Invalid or revoked API key"

        started = time.perf_counter()
        token = telemetry.start_request_context()

        if denial is not None:
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            telemetry.end_request_context(token)
            persist(
                trace_id, request, denial_status, elapsed_ms, {"error_code": "UNAUTHORIZED"}, None
            )
            response = JSONResponse(
                {
                    "success": False,
                    "data": None,
                    "error": denial,
                    "error_code": "UNAUTHORIZED",
                },
                status_code=denial_status,
            )
            response.headers["X-Trace-Id"] = trace_id
            return response

        response = None
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            context = telemetry.current_context() or {}
            telemetry.end_request_context(token)
            if response is not None:
                response.headers["X-Trace-Id"] = trace_id
            persist(trace_id, request, status_code, elapsed_ms, context, identity)

    def require_admin(request: Request) -> None:
        """Gate credential management. An open key-minting endpoint would be a hole."""
        if not cfg.admin_token:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Device management is disabled. Set OCR_ADMIN_TOKEN to enable it.",
            )
        supplied = request.headers.get("X-Admin-Token", "")
        if not hmac.compare_digest(supplied, cfg.admin_token):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin token"
            )

    def require_store() -> TelemetryStore:
        if store is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Telemetry is disabled"
            )
        return store

    @app.get("/health", tags=["System"])
    async def health_check():
        return {
            "status": "ok",
            "app": cfg.app_name,
            "dummy_mode": pipe.use_dummy,
        }

    @app.post(
        "/api/v1/ocr/water-meter",
        response_model=OCRResponse,
        tags=["OCR"],
        summary="Extract water meter reading from uploaded image file",
    )
    async def ocr_upload(file: UploadFile = File(...)) -> OCRResponse:
        # Validate MIME type
        allowed_types = {"image/jpeg", "image/png", "image/webp", "application/octet-stream"}
        if file.content_type and file.content_type not in allowed_types:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported media type '{file.content_type}'. Must be JPEG, PNG, or WebP.",
            )

        content = await file.read()
        max_bytes = cfg.max_upload_size_mb * 1024 * 1024
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Uploaded file exceeds {cfg.max_upload_size_mb}MB limit.",
            )

        # Execute CPU/GPU inference in threadpool to keep event loop responsive
        response = await asyncio.to_thread(pipe.process_image_bytes, content)
        return response

    @app.post(
        "/api/v1/ocr/water-meter/url",
        response_model=OCRResponse,
        tags=["OCR"],
        summary="Extract water meter reading from an image URL",
    )
    async def ocr_url(payload: UrlOCRRequest) -> OCRResponse:
        parsed = urlparse(payload.url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="URL must be a valid http:// or https:// address.",
            )

        max_bytes = cfg.max_upload_size_mb * 1024 * 1024
        try:
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
                resp = await client.get(payload.url.strip())
                resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not fetch image URL: {exc}",
            )

        content_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
        if content_type and not (
            content_type.startswith("image/") or content_type == "application/octet-stream"
        ):
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"URL did not return an image (content-type: '{content_type}').",
            )

        content = resp.content
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Remote image exceeds {cfg.max_upload_size_mb}MB limit.",
            )

        return await asyncio.to_thread(pipe.process_image_bytes, content)

    @app.post(
        "/api/v1/model/validate",
        tags=["System"],
        summary="Validate Stage 1 (SigLIP 2) and Stage 2 (YOLO26) model readiness",
    )
    async def validate_model():
        started = time.perf_counter()

        def _probe():
            buf = io.BytesIO()
            Image.new("RGB", (64, 64), color=(18, 18, 18)).save(buf, format="PNG")
            return pipe.process_image_bytes(buf.getvalue())

        probe_error: Optional[str] = None
        try:
            await asyncio.to_thread(_probe)
        except Exception as exc:
            probe_error = str(exc)

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        s1_loaded = bool(pipe.stage1._model is not None or pipe.stage1.use_dummy)
        s2_loaded = bool(pipe.stage2._model is not None or pipe.stage2.use_dummy)
        valid = probe_error is None and s1_loaded and s2_loaded

        return {
            "valid": valid,
            "dummy_mode": bool(pipe.use_dummy or pipe.stage1.use_dummy or pipe.stage2.use_dummy),
            "check_ms": elapsed_ms,
            "error": probe_error,
            "stage1": {
                "loaded": s1_loaded,
                "dummy": bool(pipe.stage1.use_dummy),
                "model_id": cfg.siglip_model_id,
                "device": getattr(pipe.stage1, "device", "cpu"),
            },
            "stage2": {
                "loaded": s2_loaded,
                "dummy": bool(pipe.stage2.use_dummy),
                "model_path": cfg.yolo_model_path,
            },
            "rotation_enabled": bool(cfg.rotation_enabled),
        }

    def _resolve_benchmark_dataset(dataset_dir: str) -> tuple[Path, Path, Path]:
        workspace_root = Path.cwd().resolve()
        requested = Path(dataset_dir)
        dataset_path = requested.resolve() if requested.is_absolute() else (workspace_root / requested).resolve()
        try:
            dataset_path.relative_to(workspace_root)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="dataset_dir must stay within the workspace directory.",
            )

        csv_path = dataset_path / "data.csv"
        images_dir = dataset_path / "images"
        if not csv_path.is_file() or not images_dir.is_dir():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Dataset not found at '{dataset_path}' (requires data.csv and images/).",
            )
        return dataset_path, csv_path, images_dir

    def _load_benchmark_rows(
        csv_path: Path, images_dir: Path, sample_size: int
    ) -> tuple[int, list[tuple[str, Path, float]]]:
        with open(csv_path, "r", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        valid: list[tuple[str, Path, float]] = []
        for row in rows[:sample_size]:
            photo_name = (row.get("photo_name") or "").strip()
            img_path = images_dir / photo_name
            if not photo_name or not img_path.is_file():
                continue
            try:
                gt_val = float(row["value"])
            except (KeyError, TypeError, ValueError):
                continue
            valid.append((photo_name, img_path, gt_val))
        return len(rows), valid

    def _eval_benchmark_row(
        photo_name: str,
        img_path: Path,
        gt_val: float,
        mode: Literal["pipeline", "stage2"],
        tolerance_m3: float,
    ) -> tuple[dict, bool, bool, int, int, float]:
        t0 = time.perf_counter()
        pred_val = 0.0
        pred_reading = ""
        num_digits = 0
        item_error: Optional[str] = None

        if mode == "stage2":
            from PIL import ImageOps

            img = ImageOps.exif_transpose(Image.open(img_path)).convert("RGB")
            digits = pipe.stage2.detect_digits(img)
            pred_reading, pred_val = pipe.stage2.assemble_reading(digits)
            num_digits = len(digits)
        else:
            res = pipe.process_image_bytes(img_path.read_bytes())
            if res.success and res.data is not None:
                pred_val = float(res.data.numeric_value)
                pred_reading = res.data.raw_reading
                num_digits = len(res.data.digits)
            else:
                item_error = res.error_code or res.error or "rejected"

        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        abs_err = round(abs(pred_val - gt_val), 4)
        gt_fmt = f"{gt_val:.3f}"
        pred_fmt = f"{pred_val:.3f}"
        is_exact = item_error is None and ((abs_err < 1e-4) or (gt_fmt == pred_fmt))
        is_close = item_error is None and (abs_err <= tolerance_m3)

        gt_digits = "".join(filter(str.isdigit, gt_fmt))
        pred_digits = "".join(filter(str.isdigit, pred_fmt)) if item_error is None else ""
        row_gt_digits = len(gt_digits)
        row_correct_digits = sum(
            1 for c1, c2 in zip(reversed(gt_digits), reversed(pred_digits)) if c1 == c2
        )

        item = {
            "photo_name": photo_name,
            "ground_truth": gt_val,
            "predicted": round(pred_val, 3) if item_error is None else None,
            "pred_reading": pred_reading or "—",
            "abs_error": abs_err if item_error is None else None,
            "exact": is_exact,
            "close": is_close,
            "latency_ms": dt_ms,
            "num_digits": num_digits,
            "error": item_error,
        }
        return item, is_exact, is_close, row_gt_digits, row_correct_digits, dt_ms

    def _build_benchmark_summary(
        dataset_path: Path,
        payload: BenchmarkRequest,
        total_available: int,
        total_tested: int,
        exact_matches: int,
        close_matches: int,
        total_gt_digits: int,
        correct_digits: int,
        latencies: list[float],
        total_seconds: float,
        items: list[dict],
    ) -> dict:
        return {
            "dataset_dir": str(dataset_path),
            "mode": payload.mode,
            "tolerance_m3": payload.tolerance_m3,
            "total_available": total_available,
            "total_tested": total_tested,
            "exact_matches": exact_matches,
            "close_matches": close_matches,
            "mrr_exact_pct": round((exact_matches / total_tested) * 100.0, 1) if total_tested else 0.0,
            "mrr_close_pct": round((close_matches / total_tested) * 100.0, 1) if total_tested else 0.0,
            "crr_pct": round((correct_digits / total_gt_digits) * 100.0, 1) if total_gt_digits else 0.0,
            "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
            "p95_latency_ms": telemetry.percentile(latencies, 0.95) if latencies else 0.0,
            "total_seconds": total_seconds,
            "items": items,
        }

    @app.post(
        "/api/v1/benchmark/validate",
        tags=["System"],
        summary="Run validation benchmark against annotated images in dataset/",
    )
    async def validate_benchmark(payload: BenchmarkRequest):
        dataset_path, csv_path, images_dir = _resolve_benchmark_dataset(payload.dataset_dir)

        def _run_bench():
            total_available, valid_rows = _load_benchmark_rows(csv_path, images_dir, payload.sample_size)
            total_tested = 0
            exact_matches = 0
            close_matches = 0
            total_gt_digits = 0
            correct_digits = 0
            latencies: list[float] = []
            items: list[dict] = []
            started_all = time.perf_counter()

            for photo_name, img_path, gt_val in valid_rows:
                item, is_exact, is_close, r_gt, r_ok, dt_ms = _eval_benchmark_row(
                    photo_name, img_path, gt_val, payload.mode, payload.tolerance_m3
                )
                total_tested += 1
                if is_exact:
                    exact_matches += 1
                if is_close:
                    close_matches += 1
                total_gt_digits += r_gt
                correct_digits += r_ok
                latencies.append(dt_ms)
                items.append(item)

            total_seconds = round(time.perf_counter() - started_all, 2)
            return _build_benchmark_summary(
                dataset_path,
                payload,
                total_available,
                total_tested,
                exact_matches,
                close_matches,
                total_gt_digits,
                correct_digits,
                latencies,
                total_seconds,
                items,
            )

        return await asyncio.to_thread(_run_bench)

    @app.post(
        "/api/v1/benchmark/validate/stream",
        tags=["System"],
        summary="Run validation benchmark with live NDJSON checkpoint & progress stream",
    )
    async def validate_benchmark_stream(payload: BenchmarkRequest):
        dataset_path, csv_path, images_dir = _resolve_benchmark_dataset(payload.dataset_dir)

        async def _event_stream():
            def _ndjson(obj: dict) -> str:
                return json.dumps(obj, ensure_ascii=False) + "\n"

            total_available, valid_rows = await asyncio.to_thread(
                _load_benchmark_rows, csv_path, images_dir, payload.sample_size
            )
            total_selected = len(valid_rows)
            yield _ndjson(
                {
                    "type": "checkpoint",
                    "step": "dataset",
                    "label": "ตรวจสอบชุดข้อมูลและอ่านรายการภาพ",
                    "detail": f"พบภาพพร้อมทดสอบ {total_selected} จากทั้งหมด {total_available} รายการ",
                    "percent": 5,
                    "total": total_selected,
                    "total_available": total_available,
                }
            )
            yield _ndjson(
                {
                    "type": "checkpoint",
                    "step": "models",
                    "label": "เตรียมโมเดลประมวลผล",
                    "detail": (
                        "โหมดประมวลผลเฉพาะอ่านตัวเลข"
                        if payload.mode == "stage2"
                        else "โหมดประมวลผลครบชุด คัดกรองและอ่านตัวเลข"
                    ),
                    "percent": 10,
                    "total": total_selected,
                }
            )

            total_tested = 0
            exact_matches = 0
            close_matches = 0
            total_gt_digits = 0
            correct_digits = 0
            latencies: list[float] = []
            items: list[dict] = []
            started_all = time.perf_counter()

            for idx, (photo_name, img_path, gt_val) in enumerate(valid_rows, start=1):
                pre_pct = round(10 + ((idx - 1) / total_selected) * 85, 1) if total_selected else 95
                yield _ndjson(
                    {
                        "type": "checkpoint",
                        "step": "infer",
                        "label": f"กำลังประมวลผลภาพ {idx}/{total_selected}",
                        "detail": photo_name,
                        "percent": pre_pct,
                        "index": idx,
                        "total": total_selected,
                    }
                )
                item, is_exact, is_close, r_gt, r_ok, dt_ms = await asyncio.to_thread(
                    _eval_benchmark_row,
                    photo_name,
                    img_path,
                    gt_val,
                    payload.mode,
                    payload.tolerance_m3,
                )
                total_tested += 1
                if is_exact:
                    exact_matches += 1
                if is_close:
                    close_matches += 1
                total_gt_digits += r_gt
                correct_digits += r_ok
                latencies.append(dt_ms)
                items.append(item)

                post_pct = round(10 + (idx / total_selected) * 85, 1) if total_selected else 95
                yield _ndjson(
                    {
                        "type": "progress",
                        "index": idx,
                        "total": total_selected,
                        "percent": post_pct,
                        "item": item,
                        "stats": {
                            "total_tested": total_tested,
                            "exact_matches": exact_matches,
                            "close_matches": close_matches,
                            "mrr_exact_pct": round((exact_matches / total_tested) * 100.0, 1),
                            "mrr_close_pct": round((close_matches / total_tested) * 100.0, 1),
                            "crr_pct": round((correct_digits / total_gt_digits) * 100.0, 1)
                            if total_gt_digits
                            else 0.0,
                            "avg_latency_ms": round(sum(latencies) / len(latencies), 1),
                            "p95_latency_ms": telemetry.percentile(latencies, 0.95),
                            "total_seconds": round(time.perf_counter() - started_all, 2),
                        },
                    }
                )

            total_seconds = round(time.perf_counter() - started_all, 2)
            summary = _build_benchmark_summary(
                dataset_path,
                payload,
                total_available,
                total_tested,
                exact_matches,
                close_matches,
                total_gt_digits,
                correct_digits,
                latencies,
                total_seconds,
                items,
            )
            yield _ndjson(
                {
                    "type": "done",
                    "step": "summary",
                    "label": "ประมวลผลเสร็จสมบูรณ์",
                    "detail": f"ทดสอบครบ {total_tested} ภาพ ใช้เวลา {total_seconds} วินาที",
                    "percent": 100,
                    "result": summary,
                }
            )

        return StreamingResponse(
            _event_stream(),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post(
        "/api/v1/ocr/water-meter/base64",
        response_model=OCRResponse,
        tags=["OCR"],
        summary="Extract water meter reading from Base64 image payload",
    )
    async def ocr_base64(payload: Base64OCRRequest) -> OCRResponse:
        try:
            # Handle potential data URL prefix (e.g. 'data:image/jpeg;base64,....')
            b64_data = payload.image_base64
            if "," in b64_data:
                b64_data = b64_data.split(",", 1)[1]
            content = base64.b64decode(b64_data)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Base64 string supplied.",
            )

        response = await asyncio.to_thread(pipe.process_image_bytes, content)
        return response

    @app.post(
        "/api/v1/ocr/water-meter/url",
        response_model=OCRResponse,
        tags=["OCR"],
        summary="Extract water meter reading from an image URL",
    )
    async def ocr_url(payload: UrlOCRRequest) -> OCRResponse:
        parsed = urlparse(payload.url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="URL must be a valid http:// or https:// address.",
            )

        max_bytes = cfg.max_upload_size_mb * 1024 * 1024
        try:
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
                resp = await client.get(payload.url.strip())
                resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not fetch image URL: {exc}",
            )

        content_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
        if content_type and not (
            content_type.startswith("image/") or content_type == "application/octet-stream"
        ):
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"URL did not return an image (content-type: '{content_type}').",
            )

        content = resp.content
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Remote image exceeds {cfg.max_upload_size_mb}MB limit.",
            )

        return await asyncio.to_thread(pipe.process_image_bytes, content)

    @app.post(
        "/api/v1/model/validate",
        tags=["System"],
        summary="Validate Stage 1 (SigLIP 2) and Stage 2 (YOLO26) model readiness",
    )
    async def validate_model():
        started = time.perf_counter()

        def _probe():
            buf = io.BytesIO()
            Image.new("RGB", (64, 64), color=(18, 18, 18)).save(buf, format="PNG")
            return pipe.process_image_bytes(buf.getvalue())

        probe_error: Optional[str] = None
        try:
            await asyncio.to_thread(_probe)
        except Exception as exc:
            probe_error = str(exc)

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        s1_loaded = bool(pipe.stage1._model is not None or pipe.stage1.use_dummy)
        s2_loaded = bool(pipe.stage2._model is not None or pipe.stage2.use_dummy)
        valid = probe_error is None and s1_loaded and s2_loaded

        return {
            "valid": valid,
            "dummy_mode": bool(pipe.use_dummy or pipe.stage1.use_dummy or pipe.stage2.use_dummy),
            "check_ms": elapsed_ms,
            "error": probe_error,
            "stage1": {
                "loaded": s1_loaded,
                "dummy": bool(pipe.stage1.use_dummy),
                "model_id": cfg.siglip_model_id,
                "device": getattr(pipe.stage1, "device", "cpu"),
            },
            "stage2": {
                "loaded": s2_loaded,
                "dummy": bool(pipe.stage2.use_dummy),
                "model_path": cfg.yolo_model_path,
            },
            "rotation_enabled": bool(cfg.rotation_enabled),
        }

    def _resolve_benchmark_dataset(dataset_dir: str) -> tuple[Path, Path, Path]:
        workspace_root = Path.cwd().resolve()
        requested = Path(dataset_dir)
        dataset_path = requested.resolve() if requested.is_absolute() else (workspace_root / requested).resolve()
        try:
            dataset_path.relative_to(workspace_root)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="dataset_dir must stay within the workspace directory.",
            )

        csv_path = dataset_path / "data.csv"
        images_dir = dataset_path / "images"
        if not csv_path.is_file() or not images_dir.is_dir():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Dataset not found at '{dataset_path}' (requires data.csv and images/).",
            )
        return dataset_path, csv_path, images_dir

    def _load_benchmark_rows(
        csv_path: Path, images_dir: Path, sample_size: int
    ) -> tuple[int, list[tuple[str, Path, float]]]:
        with open(csv_path, "r", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        valid: list[tuple[str, Path, float]] = []
        for row in rows[:sample_size]:
            photo_name = (row.get("photo_name") or "").strip()
            img_path = images_dir / photo_name
            if not photo_name or not img_path.is_file():
                continue
            try:
                gt_val = float(row["value"])
            except (KeyError, TypeError, ValueError):
                continue
            valid.append((photo_name, img_path, gt_val))
        return len(rows), valid

    def _eval_benchmark_row(
        photo_name: str,
        img_path: Path,
        gt_val: float,
        mode: Literal["pipeline", "stage2"],
        tolerance_m3: float,
    ) -> tuple[dict, bool, bool, int, int, float]:
        t0 = time.perf_counter()
        pred_val = 0.0
        pred_reading = ""
        num_digits = 0
        item_error: Optional[str] = None

        if mode == "stage2":
            from PIL import ImageOps

            img = ImageOps.exif_transpose(Image.open(img_path)).convert("RGB")
            digits = pipe.stage2.detect_digits(img)
            pred_reading, pred_val = pipe.stage2.assemble_reading(digits)
            num_digits = len(digits)
        else:
            res = pipe.process_image_bytes(img_path.read_bytes())
            if res.success and res.data is not None:
                pred_val = float(res.data.numeric_value)
                pred_reading = res.data.raw_reading
                num_digits = len(res.data.digits)
            else:
                item_error = res.error_code or res.error or "rejected"

        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        abs_err = round(abs(pred_val - gt_val), 4)
        gt_fmt = f"{gt_val:.3f}"
        pred_fmt = f"{pred_val:.3f}"
        is_exact = item_error is None and ((abs_err < 1e-4) or (gt_fmt == pred_fmt))
        is_close = item_error is None and (abs_err <= tolerance_m3)

        gt_digits = "".join(filter(str.isdigit, gt_fmt))
        pred_digits = "".join(filter(str.isdigit, pred_fmt)) if item_error is None else ""
        row_gt_digits = len(gt_digits)
        row_correct_digits = sum(
            1 for c1, c2 in zip(reversed(gt_digits), reversed(pred_digits)) if c1 == c2
        )

        item = {
            "photo_name": photo_name,
            "ground_truth": gt_val,
            "predicted": round(pred_val, 3) if item_error is None else None,
            "pred_reading": pred_reading or "—",
            "abs_error": abs_err if item_error is None else None,
            "exact": is_exact,
            "close": is_close,
            "latency_ms": dt_ms,
            "num_digits": num_digits,
            "error": item_error,
        }
        return item, is_exact, is_close, row_gt_digits, row_correct_digits, dt_ms

    def _build_benchmark_summary(
        dataset_path: Path,
        payload: BenchmarkRequest,
        total_available: int,
        total_tested: int,
        exact_matches: int,
        close_matches: int,
        total_gt_digits: int,
        correct_digits: int,
        latencies: list[float],
        total_seconds: float,
        items: list[dict],
    ) -> dict:
        return {
            "dataset_dir": str(dataset_path),
            "mode": payload.mode,
            "tolerance_m3": payload.tolerance_m3,
            "total_available": total_available,
            "total_tested": total_tested,
            "exact_matches": exact_matches,
            "close_matches": close_matches,
            "mrr_exact_pct": round((exact_matches / total_tested) * 100.0, 1) if total_tested else 0.0,
            "mrr_close_pct": round((close_matches / total_tested) * 100.0, 1) if total_tested else 0.0,
            "crr_pct": round((correct_digits / total_gt_digits) * 100.0, 1) if total_gt_digits else 0.0,
            "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
            "p95_latency_ms": telemetry.percentile(latencies, 0.95) if latencies else 0.0,
            "total_seconds": total_seconds,
            "items": items,
        }

    @app.post(
        "/api/v1/benchmark/validate",
        tags=["System"],
        summary="Run validation benchmark against annotated images in dataset/",
    )
    async def validate_benchmark(payload: BenchmarkRequest):
        dataset_path, csv_path, images_dir = _resolve_benchmark_dataset(payload.dataset_dir)

        def _run_bench():
            total_available, valid_rows = _load_benchmark_rows(csv_path, images_dir, payload.sample_size)
            total_tested = 0
            exact_matches = 0
            close_matches = 0
            total_gt_digits = 0
            correct_digits = 0
            latencies: list[float] = []
            items: list[dict] = []
            started_all = time.perf_counter()

            for photo_name, img_path, gt_val in valid_rows:
                item, is_exact, is_close, r_gt, r_ok, dt_ms = _eval_benchmark_row(
                    photo_name, img_path, gt_val, payload.mode, payload.tolerance_m3
                )
                total_tested += 1
                if is_exact:
                    exact_matches += 1
                if is_close:
                    close_matches += 1
                total_gt_digits += r_gt
                correct_digits += r_ok
                latencies.append(dt_ms)
                items.append(item)

            total_seconds = round(time.perf_counter() - started_all, 2)
            return _build_benchmark_summary(
                dataset_path,
                payload,
                total_available,
                total_tested,
                exact_matches,
                close_matches,
                total_gt_digits,
                correct_digits,
                latencies,
                total_seconds,
                items,
            )

        return await asyncio.to_thread(_run_bench)

    @app.post(
        "/api/v1/benchmark/validate/stream",
        tags=["System"],
        summary="Run validation benchmark with live NDJSON checkpoint & progress stream",
    )
    async def validate_benchmark_stream(payload: BenchmarkRequest):
        dataset_path, csv_path, images_dir = _resolve_benchmark_dataset(payload.dataset_dir)

        async def _event_stream():
            def _ndjson(obj: dict) -> str:
                return json.dumps(obj, ensure_ascii=False) + "\n"

            total_available, valid_rows = await asyncio.to_thread(
                _load_benchmark_rows, csv_path, images_dir, payload.sample_size
            )
            total_selected = len(valid_rows)
            yield _ndjson(
                {
                    "type": "checkpoint",
                    "step": "dataset",
                    "label": "ตรวจสอบชุดข้อมูลและอ่านรายการภาพ",
                    "detail": f"พบภาพพร้อมทดสอบ {total_selected} จากทั้งหมด {total_available} รายการ",
                    "percent": 5,
                    "total": total_selected,
                    "total_available": total_available,
                }
            )
            yield _ndjson(
                {
                    "type": "checkpoint",
                    "step": "models",
                    "label": "เตรียมโมเดลประมวลผล",
                    "detail": (
                        "โหมดประมวลผลเฉพาะอ่านตัวเลข"
                        if payload.mode == "stage2"
                        else "โหมดประมวลผลครบชุด คัดกรองและอ่านตัวเลข"
                    ),
                    "percent": 10,
                    "total": total_selected,
                }
            )

            total_tested = 0
            exact_matches = 0
            close_matches = 0
            total_gt_digits = 0
            correct_digits = 0
            latencies: list[float] = []
            items: list[dict] = []
            started_all = time.perf_counter()

            for idx, (photo_name, img_path, gt_val) in enumerate(valid_rows, start=1):
                pre_pct = round(10 + ((idx - 1) / total_selected) * 85, 1) if total_selected else 95
                yield _ndjson(
                    {
                        "type": "checkpoint",
                        "step": "infer",
                        "label": f"กำลังประมวลผลภาพ {idx}/{total_selected}",
                        "detail": photo_name,
                        "percent": pre_pct,
                        "index": idx,
                        "total": total_selected,
                    }
                )
                item, is_exact, is_close, r_gt, r_ok, dt_ms = await asyncio.to_thread(
                    _eval_benchmark_row,
                    photo_name,
                    img_path,
                    gt_val,
                    payload.mode,
                    payload.tolerance_m3,
                )
                total_tested += 1
                if is_exact:
                    exact_matches += 1
                if is_close:
                    close_matches += 1
                total_gt_digits += r_gt
                correct_digits += r_ok
                latencies.append(dt_ms)
                items.append(item)

                post_pct = round(10 + (idx / total_selected) * 85, 1) if total_selected else 95
                yield _ndjson(
                    {
                        "type": "progress",
                        "index": idx,
                        "total": total_selected,
                        "percent": post_pct,
                        "item": item,
                        "stats": {
                            "total_tested": total_tested,
                            "exact_matches": exact_matches,
                            "close_matches": close_matches,
                            "mrr_exact_pct": round((exact_matches / total_tested) * 100.0, 1),
                            "mrr_close_pct": round((close_matches / total_tested) * 100.0, 1),
                            "crr_pct": round((correct_digits / total_gt_digits) * 100.0, 1)
                            if total_gt_digits
                            else 0.0,
                            "avg_latency_ms": round(sum(latencies) / len(latencies), 1),
                            "p95_latency_ms": telemetry.percentile(latencies, 0.95),
                            "total_seconds": round(time.perf_counter() - started_all, 2),
                        },
                    }
                )

            total_seconds = round(time.perf_counter() - started_all, 2)
            summary = _build_benchmark_summary(
                dataset_path,
                payload,
                total_available,
                total_tested,
                exact_matches,
                close_matches,
                total_gt_digits,
                correct_digits,
                latencies,
                total_seconds,
                items,
            )
            yield _ndjson(
                {
                    "type": "done",
                    "step": "summary",
                    "label": "ประมวลผลเสร็จสมบูรณ์",
                    "detail": f"ทดสอบครบ {total_tested} ภาพ ใช้เวลา {total_seconds} วินาที",
                    "percent": 100,
                    "result": summary,
                }
            )

        return StreamingResponse(
            _event_stream(),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # -- telemetry read API ------------------------------------------------ #

    def window_bounds(
        range_value: str,
        since_ms: Optional[int] = None,
        until_ms: Optional[int] = None,
    ):
        """Absolute window when supplied, otherwise the trailing `range` up to now.

        Absolute bounds exist so the client can ask for the preceding window and
        compute a real delta, instead of inventing a baseline for the KPI cards.
        """
        until = until_ms if until_ms is not None else now_ms()
        since = since_ms if since_ms is not None else until - range_to_ms(range_value)
        return since, until

    @app.get(
        "/api/v1/telemetry/summary",
        tags=["Telemetry"],
        summary="Headline KPI and SLO error budget for a time window",
    )
    async def telemetry_summary(
        range: str = "1h",
        since_ms: Optional[int] = None,
        until_ms: Optional[int] = None,
    ):
        since, until = window_bounds(range, since_ms, until_ms)
        result = require_store().summary(
            since,
            until_ms=until,
            slo_availability=cfg.slo_availability,
            slo_latency_p95_ms=cfg.slo_latency_p95_ms,
        )
        # The environment this process is running as. Surfaced read-only rather
        # than as a switcher: one process only holds one environment's data.
        result["env"] = cfg.telemetry_env
        result["auth"] = {
            "require_api_key": cfg.require_api_key,
            "admin_enabled": bool(cfg.admin_token),
        }
        return result

    @app.get(
        "/api/v1/telemetry/series",
        tags=["Telemetry"],
        summary="Time-bucketed request and latency series for charts",
    )
    async def telemetry_series(
        range: str = "1h",
        step: int = 60,
        since_ms: Optional[int] = None,
        until_ms: Optional[int] = None,
    ):
        since, until = window_bounds(range, since_ms, until_ms)
        return require_store().series(since, step_seconds=step, until_ms=until)

    @app.get(
        "/api/v1/telemetry/endpoints",
        tags=["Telemetry"],
        summary="Per-endpoint performance table",
    )
    async def telemetry_endpoints(
        range: str = "1h",
        since_ms: Optional[int] = None,
        until_ms: Optional[int] = None,
    ):
        since, until = window_bounds(range, since_ms, until_ms)
        return {"items": require_store().endpoints(since, until_ms=until)}

    @app.get(
        "/api/v1/telemetry/status-codes",
        tags=["Telemetry"],
        summary="Exact and class-rolled status code counts",
    )
    async def telemetry_status_codes(
        range: str = "1h",
        since_ms: Optional[int] = None,
        until_ms: Optional[int] = None,
    ):
        since, until = window_bounds(range, since_ms, until_ms)
        return require_store().status_breakdown(since, until_ms=until)

    @app.get(
        "/api/v1/telemetry/traces",
        tags=["Telemetry"],
        summary="Recent traces, newest first, with optional filters",
    )
    async def telemetry_traces(
        range: str = "1h",
        limit: int = 50,
        offset: int = 0,
        status_class: Optional[str] = None,
        path: Optional[str] = None,
        since_ms: Optional[int] = None,
        until_ms: Optional[int] = None,
    ):
        since, until = window_bounds(range, since_ms, until_ms)
        return require_store().traces(
            since,
            until_ms=until,
            limit=max(1, min(limit, 500)),
            offset=max(0, offset),
            status_filter=status_class,
            path=path,
        )

    @app.get(
        "/api/v1/telemetry/traces/{trace_id}",
        tags=["Telemetry"],
        summary="One trace with its per-stage waterfall",
    )
    async def telemetry_trace(trace_id: str):
        detail = require_store().trace(trace_id)
        if detail is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found"
            )
        return detail

    # -- edge devices and API keys ----------------------------------------- #

    def device_payload(device, stats: Optional[dict] = None) -> dict:
        entry = stats or {}
        last = entry.get("last_seen_ms") or 0
        now = now_ms()
        window = cfg.device_online_window_seconds * 1000
        return {
            "id": device.id,
            "name": device.name,
            "location": device.location,
            "key_prefix": device.key_prefix,
            "key_masked": f"wmk_{device.key_prefix}_…",
            "revoked": device.revoked,
            "created_at_ms": device.created_at_ms,
            "requests": entry.get("requests", 0),
            "error_rate": entry.get("error_rate", 0.0),
            "rejection_rate": entry.get("rejection_rate", 0.0),
            "p95": entry.get("p95", 0.0),
            "last_seen_ms": last or None,
            "online": bool(last and (now - last) <= window),
        }

    @app.get(
        "/api/v1/devices",
        tags=["Edge"],
        summary="Edge devices with their traffic, rejection rate and online state",
    )
    async def list_devices(
        range: str = "24h",
        since_ms: Optional[int] = None,
        until_ms: Optional[int] = None,
    ):
        since, until = window_bounds(range, since_ms, until_ms)
        stats = require_store().device_stats(since, until_ms=until)
        items = [device_payload(device, stats.get(device.id)) for device in auth.list_devices()]
        items.sort(key=lambda d: (not d["online"], -(d["last_seen_ms"] or 0)))
        return {
            "items": items,
            "online_window_seconds": cfg.device_online_window_seconds,
            "require_api_key": cfg.require_api_key,
            "admin_enabled": bool(cfg.admin_token),
        }

    @app.post(
        "/api/v1/devices",
        tags=["Edge"],
        summary="Register an edge device and issue its API key (admin token required)",
        dependencies=[Depends(require_admin)],
    )
    async def create_device(payload: DeviceCreateRequest):
        plaintext, device = auth.create_device(payload.name, payload.location)
        return {
            "device": device_payload(device),
            "api_key": plaintext,
            "notice": "This key is shown once and cannot be recovered. Store it now.",
        }

    @app.post(
        "/api/v1/devices/{device_id}/rotate",
        tags=["Edge"],
        summary="Issue a new key for a device and revoke the previous one (admin token required)",
        dependencies=[Depends(require_admin)],
    )
    async def rotate_device(device_id: str):
        rotated = auth.rotate(device_id)
        if rotated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Device not found"
            )
        plaintext, device = rotated
        return {
            "device": device_payload(device),
            "api_key": plaintext,
            "notice": "The previous key is now revoked. Store this one now.",
        }

    @app.delete(
        "/api/v1/devices/{device_id}",
        tags=["Edge"],
        summary="Remove a device and revoke its key (admin token required)",
        dependencies=[Depends(require_admin)],
    )
    async def delete_device(device_id: str):
        if not auth.delete_device(device_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Device not found"
            )
        return {"deleted": True, "device_id": device_id}

    # Serve the built observability dashboard at /. Keep /dashboard/ redirecting
    # to / so older links and bookmarks keep working. Skipped when the assets
    # have not been built, so the API still runs from a fresh clone without Node.
    if _DASHBOARD_DIR.is_dir():
        @app.get("/dashboard", include_in_schema=False)
        @app.get("/dashboard/", include_in_schema=False)
        async def dashboard_redirect():
            return RedirectResponse(url="/", status_code=status.HTTP_307_TEMPORARY_REDIRECT)

        app.mount(
            "/",
            StaticFiles(directory=str(_DASHBOARD_DIR), html=True),
            name="dashboard",
        )

    return app


class _LazyASGIApp:
    """Build the FastAPI app on first ASGI call instead of at import time.

    ``uvicorn src.water_meter_ocr.api_fastapi:app`` still works, and the app is built
    during uvicorn's lifespan startup, so models are still loaded before the first
    request. The difference is that merely importing this module no longer loads the
    SigLIP 2 weights, which previously made the test suite fetch them on import.
    """

    def __init__(self) -> None:
        self._app: Optional[FastAPI] = None

    def build(self) -> FastAPI:
        if self._app is None:
            self._app = create_app()
        return self._app

    async def __call__(self, scope, receive, send):
        await self.build()(scope, receive, send)


# Default ASGI application instance for uvicorn (built lazily, see above)
app = _LazyASGIApp()