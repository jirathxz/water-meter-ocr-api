import asyncio
import base64
from typing import Optional
from fastapi import FastAPI, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from water_meter_ocr.config import Settings
from water_meter_ocr.pipeline import WaterMeterPipeline
from water_meter_ocr.schemas import OCRResponse


class Base64OCRRequest(BaseModel):
    image_base64: str = Field(..., description="Base64-encoded image string (JPEG, PNG, WebP)")


def create_app(
    pipeline: Optional[WaterMeterPipeline] = None,
    settings: Optional[Settings] = None,
    use_dummy: bool = False,
) -> FastAPI:
    """FastAPI application factory for Water Meter OCR service."""
    cfg = settings or Settings()
    pipe = pipeline or WaterMeterPipeline(settings=cfg, use_dummy=use_dummy)

    app = FastAPI(
        title=cfg.app_name,
        description="High-performance Water Meter OCR API using Google SigLIP 2 and Ultralytics YOLO26",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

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
