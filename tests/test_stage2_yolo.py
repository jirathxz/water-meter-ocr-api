from PIL import Image
import numpy as np
from water_meter_ocr.stage2_yolo import Stage2DigitDetector
from water_meter_ocr.schemas import DigitDetection


def test_digit_horizontal_ordering_and_decimal_resolution():
    detector = Stage2DigitDetector(use_dummy=True)
    # Detections out of order: '4' at x=30, '1' at x=10, decimal '2' at x=50
    detections = [
        DigitDetection(digit="4", confidence=0.95, bbox=[30, 5, 45, 30], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="1", confidence=0.96, bbox=[10, 5, 25, 30], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="2", confidence=0.90, bbox=[50, 5, 65, 30], is_decimal=True, is_half_digit=False),
    ]
    reading_str, numeric_val = detector.assemble_reading(detections)
    assert reading_str == "14.2"
    assert numeric_val == 14.2


def test_rolling_half_digit_suppression():
    detector = Stage2DigitDetector(use_dummy=True)
    # Two overlapping digits in the same reel slot (x ~ 50):
    # '3' (y=0..20, rolling away) and '4' (y=15..35, entering)
    rolling_detections = [
        DigitDetection(digit="0", confidence=0.98, bbox=[10, 5, 25, 30], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="3", confidence=0.60, bbox=[30, 0, 45, 20], is_decimal=False, is_half_digit=True),
        DigitDetection(digit="4", confidence=0.88, bbox=[31, 15, 46, 35], is_decimal=False, is_half_digit=True),
    ]
    filtered = detector.resolve_rolling_digits(rolling_detections)
    assert len(filtered) == 2
    # Should resolve to '4' because of higher confidence and vertical entry
    reading_str, numeric_val = detector.assemble_reading(filtered)
    assert reading_str == "04"
    assert numeric_val == 4.0


def test_rolling_multi_box_and_asymmetric_suppression():
    detector = Stage2DigitDetector(use_dummy=True)
    # 3 detections on the same reel slot:
    # 3 (conf=0.7), 4 (conf=0.9), 5 (conf=0.6)
    rolling_detections = [
        DigitDetection(digit="3", confidence=0.70, bbox=[30, 0, 45, 20], is_decimal=False, is_half_digit=True),
        DigitDetection(digit="4", confidence=0.90, bbox=[31, 10, 46, 30], is_decimal=False, is_half_digit=True),
        DigitDetection(digit="5", confidence=0.60, bbox=[32, 20, 47, 40], is_decimal=False, is_half_digit=True),
    ]
    filtered = detector.resolve_rolling_digits(rolling_detections)
    assert len(filtered) == 1
    assert filtered[0].digit == "4"



def test_detect_digits_mock_mode():
    detector = Stage2DigitDetector(use_dummy=True)
    dummy_img = Image.fromarray(np.zeros((60, 200, 3), dtype=np.uint8))
    detector.set_dummy_detections([
        DigitDetection(digit="1", confidence=0.95, bbox=[10, 5, 25, 30], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="2", confidence=0.92, bbox=[30, 5, 45, 30], is_decimal=False, is_half_digit=False),
    ])
    results = detector.detect_digits(dummy_img)
    assert len(results) == 2
    assert results[0].digit == "1"
    assert results[1].digit == "2"
