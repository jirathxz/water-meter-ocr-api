from PIL import Image
import numpy as np
from water_meter_ocr.stage1_filter import Stage1Filter, resolve_torch_device
from water_meter_ocr.config import Settings


def test_stage1_filter_rejects_blank_image():
    blank_img = Image.fromarray(np.ones((224, 224, 3), dtype=np.uint8) * 255)
    filter_stage = Stage1Filter(use_dummy=True)
    result = filter_stage.verify_and_locate(blank_img)
    assert not result.is_valid_meter
    assert result.meter_probability < 0.5
    assert "Invalid" in result.message or "Blank" in result.message


def test_stage1_filter_accepts_valid_meter_mock():
    # Synthetic meter image with contrast patterns
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200  # counter box
    meter_img = Image.fromarray(arr)
    
    settings = Settings(min_meter_probability=0.5)
    filter_stage = Stage1Filter(settings=settings, use_dummy=True)
    filter_stage.set_dummy_probability(0.88)
    
    result = filter_stage.verify_and_locate(meter_img)
    assert result.is_valid_meter
    assert result.meter_probability == 0.88
    assert result.roi_bbox is not None
    assert len(result.roi_bbox) == 4


def test_stage1_filter_rejects_severe_blur():
    # Flat image with 0 variance
    blurred_img = Image.fromarray(np.full((200, 200, 3), 128, dtype=np.uint8))
    filter_stage = Stage1Filter(use_dummy=True)
    result = filter_stage.verify_and_locate(blurred_img)
    assert not result.is_valid_meter


def test_resolve_torch_device_honours_explicit_cpu():
    assert resolve_torch_device("cpu") == "cpu"


def test_resolve_torch_device_auto_picks_an_available_device():
    assert resolve_torch_device("auto") in {"cpu", "cuda"}


def test_resolve_torch_device_degrades_a_cuda_request_without_a_gpu():
    import torch

    expected = "cuda" if torch.cuda.is_available() else "cpu"
    assert resolve_torch_device("cuda") == expected


def test_stage1_settings_expose_device_preference_default():
    assert Settings().siglip_device == "auto"
