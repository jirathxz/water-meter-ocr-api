import io
import base64
from PIL import Image
import numpy as np
from fastapi.testclient import TestClient
from water_meter_ocr.api_fastapi import create_app


def test_health_check_endpoint():
    app = create_app(use_dummy=True)
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "app" in data


def test_ocr_multipart_upload_endpoint():
    app = create_app(use_dummy=True)
    client = TestClient(app)
    
    # Generate test image
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    
    response = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", buf.getvalue(), "image/jpeg")},
    )
    assert response.status_code == 200
    json_data = response.json()
    assert json_data["success"] is True
    assert json_data["data"]["numeric_value"] > 0


def test_ocr_base64_endpoint():
    app = create_app(use_dummy=True)
    client = TestClient(app)
    
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    b64_str = base64.b64encode(buf.getvalue()).decode("utf-8")
    
    response = client.post(
        "/api/v1/ocr/water-meter/base64",
        json={"image_base64": b64_str},
    )
    assert response.status_code == 200
    json_data = response.json()
    assert json_data["success"] is True
