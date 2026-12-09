import os
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OCR_", env_file=".env", extra="ignore")

    app_name: str = "Water Meter OCR Service"
    debug: bool = False
    # Run the pipeline with deterministic stub detections instead of loading models.
    # Useful for demos, CI and dashboard work where weights are not present.
    use_dummy: bool = False

    # Stage 1: SigLIP 2 gatekeeper settings
    siglip_model_id: str = "google/siglip2-base-patch16-224"
    # "auto" uses CUDA when available; a "cuda" request degrades to CPU if there is no GPU.
    siglip_device: str = "auto"
    # Accept/reject rule for the zero-shot gate. "margin" compares the best positive
    # prompt against the best negative prompt, which is far better calibrated than an
    # absolute threshold on a single prompt. Chosen on held-out splits by
    # validate_stage1_gate.py: recall 0.79 -> 0.99 at equal or better specificity.
    siglip_decision: str = "margin"
    siglip_margin_threshold: float = 6.0
    min_meter_probability: float = 0.50

    # Stage 2: YOLO26 digit detection settings
    yolo_model_path: str = (
        "weights/Digit-Analog.pt"
        if os.path.exists("weights/Digit-Analog.pt")
        else "models/yolo26_water_meter_digits.pt"
    )
    digit_confidence_threshold: float = 0.40
    iou_threshold: float = 0.50

    # In-plane rotation deskew (technique adapted from Alves et al., 2026)
    rotation_enabled: bool = True
    # "auto" | "detections" | "projection" | "template"
    rotation_method: str = "auto"
    rotation_max_angle: float = 15.0
    rotation_coarse_step: float = 2.0
    rotation_fine_step: float = 0.5
    # Corrections smaller than this are ignored, so level images are never resampled.
    rotation_min_angle: float = 0.5
    rotation_template_path: Optional[str] = None
    # The source paper shrinks its template by 45% before rotating it, to limit the
    # empty wedges rotation creates in the corners.
    rotation_template_scale: float = 0.55
    rotation_max_side: int = 480

    # Telemetry for the observability dashboard
    telemetry_enabled: bool = True
    telemetry_db_path: str = "data/telemetry.sqlite3"
    telemetry_retention_days: int = 7
    telemetry_env: str = "dev"
    # SLO targets behind the error budget. Availability counts OCR paths only and
    # treats 5xx as failure; a 200 with success=false is a declined reading, not one.
    slo_availability: float = 0.99
    slo_latency_p95_ms: float = 2000.0

    # API keys and edge devices
    # When set, POST/DELETE on /api/v1/devices require this value in X-Admin-Token.
    # Leaving it unset disables key and device management entirely, which is the
    # safe default: an open endpoint that mints credentials would be a hole.
    admin_token: Optional[str] = None
    # When true, OCR paths reject requests without a valid API key. Default false so
    # an existing deployment keeps working; turn it on to actually enforce keys.
    require_api_key: bool = False
    device_online_window_seconds: int = 300

    # API configuration
    max_upload_size_mb: int = 15
    host: str = "0.0.0.0"
    port: int = 8000

