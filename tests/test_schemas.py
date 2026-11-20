from water_meter_ocr.schemas import DigitDetection, MeterReadingResult, OCRResponse, Stage1Result


def test_digit_detection_schema():
    digit = DigitDetection(
        digit="5",
        confidence=0.98,
        bbox=[10, 10, 30, 50],
        is_decimal=False,
        is_half_digit=False,
    )
    assert digit.digit == "5"
    assert digit.confidence == 0.98
    assert digit.bbox == [10, 10, 30, 50]
    assert not digit.is_decimal
    assert not digit.is_half_digit


def test_stage1_result_schema():
    res = Stage1Result(
        is_valid_meter=True,
        meter_probability=0.92,
        roi_bbox=[50, 100, 300, 200],
        message="Meter verified",
    )
    assert res.is_valid_meter
    assert res.meter_probability == 0.92


def test_meter_reading_result_validation():
    digit = DigitDetection(
        digit="5",
        confidence=0.98,
        bbox=[10, 10, 30, 50],
        is_decimal=False,
        is_half_digit=False,
    )
    result = MeterReadingResult(
        raw_reading="00145.2",
        numeric_value=145.2,
        confidence=0.95,
        digits=[digit],
        latency_ms=42.5,
    )
    response = OCRResponse(success=True, data=result, error=None)
    assert response.data.numeric_value == 145.2
    assert response.data.digits[0].digit == "5"
    assert response.error is None
