import io
from PIL import Image
import numpy as np
from water_meter_ocr.api_flask import create_flask_app


def test_flask_health_endpoint():
    app = create_flask_app(use_dummy=True)
    client = app.test_client()
    response = client.get("/health")
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "ok"


def test_flask_index_page_returns_html():
    app = create_flask_app(use_dummy=True)
    client = app.test_client()
    response = client.get("/")
    assert response.status_code == 200
    assert b"Water Meter OCR Test Bench" in response.data
    assert b"previewCanvas" in response.data



def test_flask_ocr_file_upload():
    app = create_flask_app(use_dummy=True)
    client = app.test_client()
    
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)
    
    response = client.post(
        "/api/v1/ocr/water-meter",
        data={"file": (buf, "meter.jpg")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["data"]["numeric_value"] > 0
