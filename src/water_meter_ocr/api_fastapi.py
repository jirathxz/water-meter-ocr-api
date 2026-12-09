import asyncio
import base64
import time
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from water_meter_ocr import telemetry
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
    return path.startswith("/api/") and not path.startswith("/api/v1/telemetry")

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


def create_app(
    pipeline: Optional[WaterMeterPipeline] = None,
    settings: Optional[Settings] = None,
    use_dummy: Optional[bool] = None,
    telemetry_store: Optional[TelemetryStore] = None,
) -> FastAPI:
    """FastAPI application factory for Water Meter OCR service."""
    cfg = settings or Settings()
    if use_dummy is None:
        use_dummy = cfg.use_dummy
    pipe = pipeline or WaterMeterPipeline(settings=cfg, use_dummy=use_dummy)

    store = telemetry_store
    if store is None and cfg.telemetry_enabled:
        store = TelemetryStore(cfg.telemetry_db_path, cfg.telemetry_retention_days)

    app = FastAPI(
        title=cfg.app_name,
        description="High-performance Water Meter OCR API using Google SigLIP 2 and Ultralytics YOLO26",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.state.telemetry = store

    @app.middleware("http")
    async def record_request(request: Request, call_next):
        """Time the request, tag it with a trace id, and persist one row.

        Telemetry failures must never break a request, so the write is guarded.
        """
        path = request.url.path
        if store is None or not should_record(path):
            return await call_next(request)

        trace_id = uuid.uuid4().hex
        token = telemetry.start_request_context()
        started = time.perf_counter()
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
            try:
                store.record(
                    RequestRecord(
                        ts_ms=now_ms(),
                        trace_id=trace_id,
                        method=request.method,
                        path=path,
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
                    )
                )
            except Exception:
                pass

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

    # Serve the built observability dashboard. Skipped when the assets have not been
    # built, so the API still runs from a fresh clone without Node installed.
    if _DASHBOARD_DIR.is_dir():
        app.mount(
            "/dashboard",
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