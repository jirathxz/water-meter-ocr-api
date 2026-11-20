import io
from PIL import Image
import numpy as np
from water_meter_ocr.pipeline import WaterMeterPipeline


def test_pipeline_invalid_image_returns_error():
    pipeline = WaterMeterPipeline(use_dummy=True)
    response = pipeline.process_image_bytes(b"invalid image bytes that cannot be decoded")
    assert not response.success
    assert response.error is not None
    assert "Invalid" in response.error or "Corrupt" in response.error


def test_pipeline_valid_flow():
    pipeline = WaterMeterPipeline(use_dummy=True)
    # Create valid synthetic meter image
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200
    img = Image.fromarray(arr)
    
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    
    response = pipeline.process_image_bytes(buf.getvalue())
    assert response.success
    assert response.data is not None
    assert response.data.numeric_value > 0
    assert response.data.latency_ms >= 0
    assert len(response.data.digits) > 0


def test_pipeline_rejects_blank_image():
    pipeline = WaterMeterPipeline(use_dummy=True)
    # Pure white image
    blank = Image.fromarray(np.ones((200, 200, 3), dtype=np.uint8) * 255)
    buf = io.BytesIO()
    blank.save(buf, format="JPEG")
    
    response = pipeline.process_image_bytes(buf.getvalue())
    assert not response.success
    assert response.data is None


def test_pipeline_zero_digits_detected_returns_error():
    pipeline = WaterMeterPipeline(use_dummy=True)
    # Configure stage 2 to find 0 digits
    pipeline.stage2.set_dummy_detections([])
    
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200
    img = Image.fromarray(arr)
    
    response = pipeline.process_image(img)
    assert not response.success
    assert response.data is None
    assert "No digits detected" in response.error

