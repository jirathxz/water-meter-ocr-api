import io
import time
from typing import List, Optional
from PIL import Image, ImageOps

from water_meter_ocr import telemetry
from water_meter_ocr.config import Settings
from water_meter_ocr.rotation import RotationEstimate, RotationEstimator
from water_meter_ocr.schemas import MeterReadingResult, OCRResponse
from water_meter_ocr.stage1_filter import Stage1Filter
from water_meter_ocr.stage2_yolo import Stage2DigitDetector


class WaterMeterPipeline:
    """Unified two-stage pipeline for automated water meter reading:

    Stage 1: SigLIP 2 visual verification and ROI counter localization
    Stage 2: YOLO26 digit detection, rolling half-digit resolution, and reading extraction
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        use_dummy: bool = False,
    ):
        self.settings = settings or Settings()
        self.use_dummy = use_dummy
        self.stage1 = Stage1Filter(settings=self.settings, use_dummy=self.use_dummy)
        self.stage2 = Stage2DigitDetector(settings=self.settings, use_dummy=self.use_dummy)
        self.rotation = RotationEstimator(settings=self.settings)
        self._rotation_template = self._load_rotation_template()

    def _load_rotation_template(self) -> Optional[Image.Image]:
        """Load the optional reference template for template-matching rotation."""
        path = self.settings.rotation_template_path
        if not path:
            return None
        try:
            return Image.open(path).convert("RGB")
        except Exception:
            # A missing or unreadable template must not break the pipeline.
            return None

    @staticmethod
    def _is_better_detection(
        candidate: List, incumbent: List
    ) -> bool:
        """Choose between the two detection passes.

        Prefer the pass that found more digits; on a tie prefer the higher mean
        confidence; on a further tie keep the incumbent (pass 1). Deterministic by
        design so the selection can be asserted in tests.
        """
        if not candidate:
            return False
        if not incumbent:
            return True
        if len(candidate) != len(incumbent):
            return len(candidate) > len(incumbent)
        candidate_conf = sum(d.confidence for d in candidate) / len(candidate)
        incumbent_conf = sum(d.confidence for d in incumbent) / len(incumbent)
        return candidate_conf > incumbent_conf

    def _apply_rotation(
        self, roi_image: Image.Image, digits: List
    ) -> tuple[Image.Image, List, float, str, float]:
        """Deskew the ROI when a significant tilt is found and the retry improves.

        Returns the (possibly rotated) ROI, its detections, the applied correction
        angle, the method that produced it, and the milliseconds spent on rotation.
        """
        started = time.perf_counter()
        if not self.settings.rotation_enabled:
            return roi_image, digits, 0.0, "none", 0.0

        estimate: Optional[RotationEstimate] = self.rotation.estimate(
            roi_image, detections=digits, template=self._rotation_template
        )
        if estimate is None or abs(estimate.angle) < self.settings.rotation_min_angle:
            elapsed = (time.perf_counter() - started) * 1000.0
            return roi_image, digits, 0.0, "none", round(elapsed, 2)

        deskewed = self.rotation.deskew(roi_image, estimate.angle)
        refined = self.stage2.detect_digits(deskewed)
        elapsed = (time.perf_counter() - started) * 1000.0
        if not self._is_better_detection(refined, digits):
            return roi_image, digits, 0.0, "none", round(elapsed, 2)

        return deskewed, refined, estimate.angle, estimate.method, round(elapsed, 2)

    def _decode_image_bytes(self, image_bytes: bytes) -> Optional[Image.Image]:
        """Safely decode and auto-orient image from raw byte buffer."""
        try:
            image = Image.open(io.BytesIO(image_bytes))
            # Handle EXIF orientation if present
            image = ImageOps.exif_transpose(image)
            return image.convert("RGB")
        except Exception:
            return None

    def process_image(self, image: Image.Image) -> OCRResponse:
        """Run the end-to-end two-stage OCR pipeline on a PIL Image."""
        start_time = time.perf_counter()

        # Stage 1: Verification & ROI
        s1_result = self.stage1.verify_and_locate(image)
        stage1_ms = (time.perf_counter() - start_time) * 1000.0
        telemetry.note(stage1_ms=round(stage1_ms, 2))

        if not s1_result.is_valid_meter:
            telemetry.note(success=False, error_code="STAGE1_VERIFICATION_FAILED")
            return OCRResponse(
                success=False,
                data=None,
                error=f"Stage 1 Verification Failed: {s1_result.message} (score: {s1_result.meter_probability:.2f})",
                error_code="STAGE1_VERIFICATION_FAILED",
            )

        # Crop ROI
        roi_bbox = s1_result.roi_bbox
        if roi_bbox:
            x1, y1, x2, y2 = roi_bbox
            # Bound check
            w, h = image.size
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            roi_image = image.crop((x1, y1, x2, y2))
        else:
            roi_image = image

        # Stage 2: YOLO26 Digit Detection, preceded by an in-plane rotation
        # correction when the counter is tilted (adapted from Alves et al., 2026).
        stage2_start = time.perf_counter()
        digits = self.stage2.detect_digits(roi_image)
        roi_image, digits, rotation_angle, rotation_method, rotation_ms = self._apply_rotation(
            roi_image, digits
        )
        stage2_ms = (time.perf_counter() - stage2_start) * 1000.0
        telemetry.note(
            stage2_ms=round(stage2_ms, 2),
            rotation_ms=rotation_ms,
            rotation_angle=round(rotation_angle, 2),
            rotation_method=rotation_method,
        )

        if not digits:
            latency_ms = (time.perf_counter() - start_time) * 1000.0
            telemetry.note(success=False, error_code="NO_DIGITS_DETECTED")
            return OCRResponse(
                success=False,
                data=None,
                error="No digits detected on meter counter (unreadable, occluded, or missing display)",
                error_code="NO_DIGITS_DETECTED",
            )

        raw_reading, numeric_val = self.stage2.assemble_reading(digits)

        int_str, _, dec_str = raw_reading.partition(".")
        cubic_meters = int(int_str) if int_str.isdigit() else 0
        liters_part = dec_str if dec_str else None

        # Average confidence
        avg_conf = (
            sum(d.confidence for d in digits) / len(digits) if digits else s1_result.meter_probability
        )

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        result = MeterReadingResult(
            raw_reading=raw_reading,
            numeric_value=numeric_val,
            cubic_meters=cubic_meters,
            liters_part=liters_part,
            confidence=round(avg_conf, 4),
            digits=digits,
            latency_ms=round(latency_ms, 2),
            rotation_angle=round(rotation_angle, 2),
            rotation_method=rotation_method,
        )

        telemetry.note(success=True, error_code=None)
        return OCRResponse(success=True, data=result, error=None, error_code=None)

    def process_image_bytes(self, image_bytes: bytes) -> OCRResponse:
        """Convenience method to process raw image bytes directly."""
        if not image_bytes:
            telemetry.note(success=False, error_code="EMPTY_PAYLOAD")
            return OCRResponse(
                success=False,
                data=None,
                error="Empty image payload received",
                error_code="EMPTY_PAYLOAD",
            )

        image = self._decode_image_bytes(image_bytes)
        if image is None:
            telemetry.note(success=False, error_code="INVALID_IMAGE_FORMAT")
            return OCRResponse(
                success=False,
                data=None,
                error="Invalid or corrupted image format. Supported formats: JPEG, PNG, WebP.",
                error_code="INVALID_IMAGE_FORMAT",
            )

        return self.process_image(image)
