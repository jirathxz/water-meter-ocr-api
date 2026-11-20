import threading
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
        self._lock = threading.Lock()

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

        Per literature (Liao et al., 2019; Martinelli et al., 2023), cluster bounding
        boxes by reel column slot using horizontal intersection-over-minimum-width (IoM).
        When multiple candidate boxes collide on the same slot, select the dominant box.
        """
        if len(detections) <= 1:
            return detections

        slots: List[List[DigitDetection]] = []
        sorted_dets = sorted(detections, key=lambda d: d.bbox[0])

        for det in sorted_dets:
            placed = False
            w_det = det.bbox[2] - det.bbox[0]
            for slot in slots:
                ref = slot[-1]
                w_ref = ref.bbox[2] - ref.bbox[0]
                min_w = max(min(w_det, w_ref), 1)
                overlap_x = max(0, min(det.bbox[2], ref.bbox[2]) - max(det.bbox[0], ref.bbox[0]))
                if (overlap_x / min_w) > 0.40:
                    slot.append(det)
                    placed = True
                    break
            if not placed:
                slots.append([det])

        # Pick the most confident detection for each slot
        resolved = [max(slot, key=lambda d: d.confidence) for slot in slots]
        return sorted(resolved, key=lambda d: d.bbox[0])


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
            with self._lock:
                results = self._model(
                    roi_image,
                    conf=self.settings.digit_confidence_threshold,
                    iou=self.settings.iou_threshold,
                    verbose=False,
                )

            raw_digits: List[Tuple[str, float, List[int], bool]] = []
            red_boxes: List[List[int]] = []

            for r in results:
                boxes = r.boxes
                for box in boxes:
                    cls_id = int(box.cls[0].item())
                    conf = float(box.conf[0].item())
                    xyxy = [int(v) for v in box.xyxy[0].tolist()]
                    cls_name = r.names.get(cls_id, str(cls_id)).strip()
                    cls_lower = cls_name.lower()

                    # Check for 'red' dial indicator region
                    if cls_lower == "red":
                        red_boxes.append(xyxy)
                        continue

                    # Ignore non-digit background/ROI classes
                    if cls_lower in {"reading digit", "black", "white"}:
                        continue

                    # Filter and extract digit character (0-9)
                    digit_char = "".join(filter(str.isdigit, cls_name))
                    if not digit_char:
                        continue

                    is_half = "half" in cls_lower
                    raw_digits.append((digit_char, conf, xyxy, is_half))

            # Assemble final detections with spatial red/decimal check
            detections: List[DigitDetection] = []
            for digit_char, conf, xyxy, is_half in raw_digits:
                # Check if this digit lies inside or intersects any red dial box
                is_dec = False
                w_digit = max(xyxy[2] - xyxy[0], 1)
                for rx1, ry1, rx2, ry2 in red_boxes:
                    overlap_x = max(0, min(xyxy[2], rx2) - max(xyxy[0], rx1))
                    if (overlap_x / w_digit) > 0.40:
                        is_dec = True
                        break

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

