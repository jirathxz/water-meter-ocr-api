import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OCR_", env_file=".env", extra="ignore")

    app_name: str = "Water Meter OCR Service"
    debug: bool = False

    # Stage 1: SigLIP 2 gatekeeper settings
    siglip_model_id: str = "google/siglip2-base-patch16-224"
    min_meter_probability: float = 0.50

    # Stage 2: YOLO26 digit detection settings
    yolo_model_path: str = (
        "weights/Digit-Analog.pt"
        if os.path.exists("weights/Digit-Analog.pt")
        else "models/yolo26_water_meter_digits.pt"
    )
    digit_confidence_threshold: float = 0.40
    iou_threshold: float = 0.50

    # API configuration
    max_upload_size_mb: int = 15
    host: str = "0.0.0.0"
    port: int = 8000

