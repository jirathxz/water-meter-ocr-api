from typing import List, Optional
from pydantic import BaseModel, Field


class DigitDetection(BaseModel):
    """Detection metadata for an individual meter digit or dial."""

    digit: str = Field(..., description="Predicted digit character (e.g. '0'-'9')")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Detection confidence score")
    bbox: List[int] = Field(
        ...,
        min_length=4,
        max_length=4,
        description="Bounding box [x1, y1, x2, y2] relative to cropped counter",
    )
    is_decimal: bool = Field(
        default=False,
        description="True if this digit belongs to the red/decimal dial (liters/fractions)",
    )
    is_half_digit: bool = Field(
        default=False,
        description="True if the wheel is caught in a rolling transition state between two digits",
    )
    dial_color: str = Field(
        default="black",
        description="Color classification per OIML R 49-1: 'black' (cubic meters) or 'red' (liters)",
    )
    redness_score: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Normalized dual-color-space (HSV + CIELAB a*) redness score in [0, 1]",
    )


class Stage1Result(BaseModel):
    """Result of Stage 1 image verification and ROI localization."""

    is_valid_meter: bool = Field(..., description="Whether image is confirmed to be a water meter")
    meter_probability: float = Field(..., ge=0.0, le=1.0, description="Confidence of water meter visual match")
    meter_margin: float = Field(
        default=0.0,
        description="Best positive-prompt logit minus best negative-prompt logit; the margin rule's decision variable",
    )
    roi_bbox: Optional[List[int]] = Field(
        default=None,
        description="Localized counter bounding box [x1, y1, x2, y2] in full image coordinates",
    )
    message: str = Field(default="", description="Diagnostic message or rejection reason")


class MeterReadingResult(BaseModel):
    """Structured OCR meter reading output."""

    raw_reading: str = Field(..., description="Formatted meter reading string (e.g. '00142.85')")
    numeric_value: float = Field(..., description="Parsed floating-point meter reading in m^3")
    cubic_meters: Optional[int] = Field(
        default=None,
        description="Whole cubic meter (m^3) integer reading parsed from black dials",
    )
    liters_part: Optional[str] = Field(
        default=None,
        description="Fractional liter digits parsed from red dials (e.g. '881')",
    )
    confidence: float = Field(..., ge=0.0, le=1.0, description="Average confidence score across all digits")
    digits: List[DigitDetection] = Field(default_factory=list, description="Ordered detected digits from left to right")
    latency_ms: float = Field(..., description="Total pipeline latency in milliseconds")
    rotation_angle: float = Field(
        default=0.0,
        description="In-plane correction applied before decoding, in degrees (positive = counter-clockwise)",
    )
    rotation_method: str = Field(
        default="none",
        description="How the correction was estimated: 'detections', 'projection', 'template', or 'none'",
    )


class OCRResponse(BaseModel):
    """Standardized API response contract."""

    success: bool = Field(..., description="Whether OCR inference completed successfully")
    data: Optional[MeterReadingResult] = Field(default=None, description="Result payload if successful")
    error: Optional[str] = Field(default=None, description="Detailed error message if unsuccessful")
    error_code: Optional[str] = Field(default=None, description="Machine-readable error code if unsuccessful")

