import io
from PIL import Image
import numpy as np
from fastapi.testclient import TestClient
from water_meter_ocr.api_fastapi import create_app
from water_meter_ocr.api_flask import create_flask_app
from water_meter_ocr.pipeline import WaterMeterPipeline
from water_meter_ocr.schemas import DigitDetection


def create_synthetic_meter_image() -> bytes:
    arr = np.zeros((300, 400, 3), dtype=np.uint8)
    # Dial background
    arr[80:220, 50:350] = 180
    # Black digits window (m3)
    arr[120:180, 80:240] = 30
    # Red digits window (liters)
    arr[120:180, 240:320] = [200, 30, 30]
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_e2e_fastapi_pipeline():
    pipeline = WaterMeterPipeline(use_dummy=True)
    # Custom digit layout: '00142' in black, '85' in red -> '142.85'
    pipeline.stage2.set_dummy_detections([
        DigitDetection(digit="0", confidence=0.97, bbox=[85, 125, 110, 175], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="0", confidence=0.96, bbox=[115, 125, 140, 175], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="1", confidence=0.98, bbox=[145, 125, 170, 175], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="4", confidence=0.95, bbox=[175, 125, 200, 175], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="2", confidence=0.92, bbox=[205, 125, 230, 175], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="8", confidence=0.91, bbox=[245, 125, 270, 175], is_decimal=True, is_half_digit=False),
        DigitDetection(digit="5", confidence=0.89, bbox=[275, 125, 300, 175], is_decimal=True, is_half_digit=False),
    ])
    
    app = create_app(pipeline=pipeline)
    client = TestClient(app)
    
    img_bytes = create_synthetic_meter_image()
    response = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", img_bytes, "image/jpeg")},
    )
    assert response.status_code == 200
    res = response.json()
    assert res["success"] is True
    assert res["data"]["raw_reading"] == "00142.85"
    assert res["data"]["numeric_value"] == 142.85
    assert len(res["data"]["digits"]) == 7
    assert res["data"]["confidence"] > 0.90


def test_e2e_flask_pipeline():
    pipeline = WaterMeterPipeline(use_dummy=True)
    pipeline.stage2.set_dummy_detections([
        DigitDetection(digit="5", confidence=0.95, bbox=[10, 10, 30, 50], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="3", confidence=0.90, bbox=[35, 10, 55, 50], is_decimal=True, is_half_digit=False),
    ])
    app = create_flask_app(pipeline=pipeline)
    client = app.test_client()
    
    img_bytes = create_synthetic_meter_image()
    buf = io.BytesIO(img_bytes)
    response = client.post(
        "/api/v1/ocr/water-meter",
        data={"file": (buf, "meter.jpg")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    res = response.get_json()
    assert res["success"] is True
    assert res["data"]["raw_reading"] == "5.3"
    assert res["data"]["numeric_value"] == 5.3
