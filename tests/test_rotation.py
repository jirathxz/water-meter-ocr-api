"""Tests for in-plane rotation estimation and deskew.

Technique adapted from Alves et al. (2026), who rotate a template through an
angle range and keep the best ``cv2.matchTemplate`` correlation. This pipeline
additionally derives the angle from detected digit boxes, which carry an
intrinsic orientation cue that the paper's circular battery does not.

Angle convention under test: ``angle`` is the CORRECTION to apply. Positive
rotates content counter-clockwise, matching both ``cv2.getRotationMatrix2D``
and ``PIL.Image.rotate``. An image PIL-rotated by +10 therefore estimates -10.
"""

import numpy as np
import pytest
from PIL import Image, ImageDraw

from water_meter_ocr.config import Settings
from water_meter_ocr.rotation import RotationEstimator
from water_meter_ocr.schemas import DigitDetection

BG = 235
DARK = 30


def _glyph(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int) -> None:
    """Draw an asymmetric block glyph so orientation is unambiguous."""
    draw.rectangle([x0, y0, x1, y1], fill=DARK)
    w = x1 - x0
    h = y1 - y0
    draw.rectangle([x0, y0, x0 + w // 2, y0 + h // 3], fill=BG)


def _digit_row_image(angle_deg: float = 0.0, n: int = 7, size: tuple[int, int] = (420, 240)) -> Image.Image:
    """A horizontal row of glyphs on a light background, rotated by ``angle_deg`` (CCW)."""
    img = Image.new("L", size, BG)
    draw = ImageDraw.Draw(img)
    slot = 46
    x0 = (size[0] - n * slot) // 2
    y0, y1 = 92, 148
    for i in range(n):
        x = x0 + i * slot
        _glyph(draw, x + 8, y0, x + 38, y1)
    if angle_deg:
        img = img.rotate(angle_deg, resample=Image.BICUBIC, expand=False, fillcolor=BG)
    return img.convert("RGB")


def _detections_along_line(angle_deg: float, n: int = 7) -> list[DigitDetection]:
    """Digit boxes whose centres descend to the right along ``angle_deg``."""
    dets: list[DigitDetection] = []
    slot = 46
    x_start, y_start = 60, 100
    slope = float(np.tan(np.radians(angle_deg)))
    for i in range(n):
        cx = x_start + i * slot
        cy = y_start + slope * (cx - x_start)
        dets.append(
            DigitDetection(
                digit=str(i % 10),
                confidence=0.9,
                bbox=[int(cx - 20), int(cy - 22), int(cx + 20), int(cy + 22)],
            )
        )
    return dets


# --------------------------------------------------------------------------- #
# Approach B — angle from detected digit boxes (the default)
# --------------------------------------------------------------------------- #


def test_estimate_from_detections_recovers_clockwise_tilt():
    dets = _detections_along_line(angle_deg=7.0)
    est = RotationEstimator().estimate_from_detections(dets)

    assert est is not None
    assert est.method == "detections"
    # Row descends to the right, so the correction is a counter-clockwise (+7) turn.
    assert est.angle == pytest.approx(7.0, abs=0.75)


def test_estimate_from_detections_recovers_counter_clockwise_tilt():
    dets = _detections_along_line(angle_deg=-5.0)
    est = RotationEstimator().estimate_from_detections(dets)

    assert est is not None
    assert est.angle == pytest.approx(-5.0, abs=0.75)


def test_estimate_from_detections_needs_at_least_three_boxes():
    dets = _detections_along_line(angle_deg=6.0, n=2)
    assert RotationEstimator().estimate_from_detections(dets) is None


def test_estimate_from_detections_handles_vertical_layout():
    """A vertical column that leans right going down needs a clockwise correction."""
    dets: list[DigitDetection] = []
    lean = 6.0
    y_start, x_start = 40, 100
    slot = 46
    slope = float(np.tan(np.radians(lean)))
    for i in range(7):
        cy = y_start + i * slot
        cx = x_start + slope * (cy - y_start)
        dets.append(
            DigitDetection(
                digit=str(i % 10),
                confidence=0.9,
                bbox=[int(cx - 20), int(cy - 22), int(cx + 20), int(cy + 22)],
            )
        )

    est = RotationEstimator().estimate_from_detections(dets)

    assert est is not None
    assert est.angle == pytest.approx(-lean, abs=0.75)


def test_estimate_from_detections_returns_zero_for_level_row():
    dets = _detections_along_line(angle_deg=0.0)
    est = RotationEstimator().estimate_from_detections(dets)

    assert est is not None
    assert abs(est.angle) < 0.25


# --------------------------------------------------------------------------- #
# Approach C — projection profile (fallback when too few digits are found)
# --------------------------------------------------------------------------- #


def test_projection_recovers_rotation_magnitude():
    img = _digit_row_image(angle_deg=10.0)
    est = RotationEstimator().estimate_by_projection(img)

    assert est.method == "projection"
    # Image was rotated +10 CCW, so the correction is about -10.
    assert est.angle == pytest.approx(-10.0, abs=2.0)


def test_projection_reports_level_row_as_near_zero():
    img = _digit_row_image(angle_deg=0.0)
    est = RotationEstimator().estimate_by_projection(img)

    assert abs(est.angle) <= 1.0


def test_deskew_then_reestimate_converges_to_level():
    img = _digit_row_image(angle_deg=8.0)
    est = RotationEstimator()
    first = est.estimate_by_projection(img)

    deskewed = est.deskew(img, first.angle)
    second = est.estimate_by_projection(deskewed)

    assert abs(second.angle) < 1.0


def test_deskew_preserves_size_and_mode():
    img = _digit_row_image(angle_deg=6.0)
    out = RotationEstimator().deskew(img, -6.0)

    assert out.size == img.size
    assert out.mode == "RGB"


def test_deskew_is_noop_below_deadzone():
    img = _digit_row_image(angle_deg=0.0)
    est = RotationEstimator()
    out = est.deskew(img, 0.0)

    assert np.array_equal(np.array(out), np.array(img))


# --------------------------------------------------------------------------- #
# Approach A — template matching (optional, mirrors Alves et al.)
# --------------------------------------------------------------------------- #


def test_template_matching_recovers_rotation():
    level = _digit_row_image(angle_deg=0.0)
    # Template cropped from the level image around the centre glyph.
    template = level.crop((190, 84, 250, 156))
    tilted = _digit_row_image(angle_deg=10.0)

    est = RotationEstimator().estimate_by_template(tilted, template)

    assert est is not None
    assert est.method == "template"
    assert est.angle == pytest.approx(-10.0, abs=3.0)


def test_estimate_dispatches_to_template_when_supplied():
    level = _digit_row_image(angle_deg=0.0)
    template = level.crop((190, 84, 250, 156))

    est = RotationEstimator().estimate(level, detections=None, template=template)

    assert est.method == "template"


def test_estimate_prefers_detections_over_projection():
    img = _digit_row_image(angle_deg=0.0)
    dets = _detections_along_line(angle_deg=4.0)

    est = RotationEstimator().estimate(img, detections=dets)

    assert est.method == "detections"
    assert est.angle == pytest.approx(4.0, abs=0.75)


def test_estimate_falls_back_to_projection_without_detections():
    img = _digit_row_image(angle_deg=9.0)

    est = RotationEstimator().estimate(img, detections=[])

    assert est.method == "projection"


# --------------------------------------------------------------------------- #
# Configuration and pipeline integration
# --------------------------------------------------------------------------- #


def test_rotation_disabled_reports_none():
    img = _digit_row_image(angle_deg=10.0)
    est = RotationEstimator(settings=Settings(rotation_enabled=False))

    result = est.estimate(img, detections=[])

    assert result.method == "none"
    assert result.angle == 0.0


def test_pipeline_reports_rotation_fields_in_dummy_mode():
    import io

    from water_meter_ocr.pipeline import WaterMeterPipeline

    pipeline = WaterMeterPipeline(use_dummy=True)
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG")

    response = pipeline.process_image_bytes(buf.getvalue())

    assert response.success
    data = response.data
    assert hasattr(data, "rotation_angle")
    assert hasattr(data, "rotation_method")
    assert isinstance(data.rotation_angle, float)
