from water_meter_ocr.config import Settings

def test_default_settings():
    settings = Settings()
    assert settings.app_name == "Water Meter OCR Service"
    assert settings.siglip_model_id == "google/siglip2-base-patch16-224"
    assert settings.min_meter_probability >= 0.5
