from typing import List, Optional, Tuple
from PIL import Image

from water_meter_ocr.config import Settings
from water_meter_ocr.schemas import DigitDetection


class Stage2DigitDetector:
    """Stage 2: YOLO26 digit detection, rolling half-digit resolution,

    and horizontal reading reconstruction for analog water meters.
    """

    def __init__(self, settings: Optional[Settings] = None, use_dummy: bool = False):
        self.settings = settings or Settings()
        self.use_dummy = use_dummy
        self._dummy_detections: Optional[List[DigitDetection]] = None
        self._model = None

        if not self.use_dummy:
            self._load_yolo_model()

    def _load_yolo_model(self) -> None:
        """Attempt to load YOLO26 weights via Ultralytics."""
        try:
            from ultralytics import YOLO
            self._model = YOLO(self.settings.yolo_model_path)
        except Exception:
            # Fall back to dummy/mock mode if model weights are not present
            self.use_dummy = True

    def set_dummy_detections(self, detections: List[DigitDetection]) -> None:
        """Set mock detections for test automation."""
        self._dummy_detections = detections

    def resolve_rolling_digits(self, detections: List[DigitDetection]) -> List[DigitDetection]:
        """Resolve mechanical rolling half-digits (transitions between two numbers).

        Per literature (Liao et al., 2019; Martinelli et al., 2023), when two bounding
        boxes share nearly the same horizontal column (slot), filter out duplicate
        transitions by choosing the dominant/higher confidence bounding box.
        """
        if len(detections) <= 1:
            return detections

        # Sort by x1 coordinate
        sorted_dets = sorted(detections, key=lambda d: d.bbox[0])
        resolved: List[DigitDetection] = []

        i = 0
        while i < len(sorted_dets):
            current = sorted_dets[i]
            if i + 1 < len(sorted_dets):
                next_det = sorted_dets[i + 1]
                # Check horizontal overlap ratio
                curr_w = current.bbox[2] - current.bbox[0]
                overlap_x = max(0, min(current.bbox[2], next_det.bbox[2]) - max(current.bbox[0], next_det.bbox[0]))
                overlap_ratio = overlap_x / max(curr_w, 1)

                if overlap_ratio > 0.50:
                    # Same reel slot collision!
                    # Pick box with higher confidence or clearer entry
                    chosen = current if current.confidence >= next_det.confidence else next_det
                    resolved.append(chosen)
                    i += 2
                    continue

            resolved.append(current)
            i += 1

        return resolved

    def assemble_reading(self, detections: List[DigitDetection]) -> Tuple[str, float]:
        """Sort digits horizontally from left to right, handle decimal dials (red dials),

        and construct both string representation and float value.
        """
        if not detections:
            return "0", 0.0

        # Resolve rolling overlaps first
        clean_dets = self.resolve_rolling_digits(detections)
        # Sort left to right
        sorted_dets = sorted(clean_dets, key=lambda d: d.bbox[0])

        integer_chars: List[str] = []
        decimal_chars: List[str] = []

        for d in sorted_dets:
            if d.is_decimal:
                decimal_chars.append(d.digit)
            else:
                integer_chars.append(d.digit)

        int_part = "".join(integer_chars) if integer_chars else "0"
        if decimal_chars:
            dec_part = "".join(decimal_chars)
            reading_str = f"{int_part}.{dec_part}"
        else:
            reading_str = int_part

        try:
            numeric_val = float(reading_str)
        except ValueError:
            numeric_val = 0.0

        return reading_str, numeric_val

    def detect_digits(self, roi_image: Image.Image) -> List[DigitDetection]:
        """Perform digit inference on the cropped counter image."""
        if self.use_dummy:
            if self._dummy_detections is not None:
                return self._dummy_detections
            # Default dummy: 5 integer digits
            w, h = roi_image.size
            slot_w = w / 5.0
            return [
                DigitDetection(
                    digit=str((i + 1) % 10),
                    confidence=0.92,
                    bbox=[int(i * slot_w + 2), 5, int((i + 1) * slot_w - 2), h - 5],
                    is_decimal=(i >= 3),
                    is_half_digit=False,
                )
                for i in range(5)
            ]

        # Real YOLO26 inference
        try:
            results = self._model(
                roi_image,
                conf=self.settings.digit_confidence_threshold,
                iou=self.settings.iou_threshold,
                verbose=False,
            )
            detections: List[DigitDetection] = []
            for r in results:
                boxes = r.boxes
                for box in boxes:
                    cls_id = int(box.cls[0].item())
                    conf = float(box.conf[0].item())
                    xyxy = [int(v) for v in box.xyxy[0].tolist()]
                    cls_name = r.names.get(cls_id, str(cls_id))

                    is_dec = "red" in cls_name.lower() or "dec" in cls_name.lower()
                    is_half = "half" in cls_name.lower()
                    # Strip non-digit labels if needed
                    digit_char = "".join(filter(str.isdigit, cls_name)) or "0"

                    detections.append(
                        DigitDetection(
                            digit=digit_char,
                            confidence=conf,
                            bbox=xyxy,
                            is_decimal=is_dec,
                            is_half_digit=is_half,
                        )
                    )
            return self.resolve_rolling_digits(detections)
        except Exception:
            return []
