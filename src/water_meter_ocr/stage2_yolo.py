import threading
from typing import List, Optional, Tuple
import numpy as np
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

    def _is_vertical_layout(self, detections: List[DigitDetection]) -> bool:
        """Determine whether digits are predominantly arranged vertically or horizontally."""
        if len(detections) <= 1:
            return False
        cxs = [(d.bbox[0] + d.bbox[2]) / 2 for d in detections]
        cys = [(d.bbox[1] + d.bbox[3]) / 2 for d in detections]
        return bool((max(cys) - min(cys)) > (max(cxs) - min(cxs)))

    def resolve_rolling_digits(self, detections: List[DigitDetection]) -> List[DigitDetection]:
        """Resolve mechanical rolling half-digits (transitions between two numbers).

        Per literature (Liao et al., 2019; Martinelli et al., 2023), cluster bounding
        boxes by reel column slot using intersection-over-minimum (IoM) along the primary axis.
        When multiple candidate boxes collide on the same slot, select the dominant box.
        Also discards detached outlier clusters (e.g. casing serial numbers).
        """
        if len(detections) <= 1:
            return detections

        is_vertical = self._is_vertical_layout(detections)

        if is_vertical:
            slots: List[List[DigitDetection]] = []
            sorted_dets = sorted(detections, key=lambda d: d.bbox[1])
            for det in sorted_dets:
                placed = False
                h_det = det.bbox[3] - det.bbox[1]
                for slot in slots:
                    ref = slot[-1]
                    h_ref = ref.bbox[3] - ref.bbox[1]
                    min_h = max(min(h_det, h_ref), 1)
                    overlap_y = max(0, min(det.bbox[3], ref.bbox[3]) - max(det.bbox[1], ref.bbox[1]))
                    if (overlap_y / min_h) > 0.40:
                        slot.append(det)
                        placed = True
                        break
                if not placed:
                    slots.append([det])
            resolved = [max(slot, key=lambda d: d.confidence) for slot in slots]
            clean = sorted(resolved, key=lambda d: d.bbox[1])
        else:
            slots = []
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
            resolved = [max(slot, key=lambda d: d.confidence) for slot in slots]
            clean = sorted(resolved, key=lambda d: d.bbox[0])

        # Filter spatial outliers (e.g. meter casing serial numbers)
        if len(clean) > 8:
            coords = [(d.bbox[1] + d.bbox[3]) / 2 if is_vertical else (d.bbox[0] + d.bbox[2]) / 2 for d in clean]
            deltas = [coords[i + 1] - coords[i] for i in range(len(coords) - 1)]
            med_delta = float(np.median(deltas)) if deltas else 0.0
            if med_delta > 0:
                sub_groups: List[List[DigitDetection]] = []
                curr_sub: List[DigitDetection] = [clean[0]]
                for i in range(len(deltas)):
                    if deltas[i] > 2.5 * med_delta:
                        sub_groups.append(curr_sub)
                        curr_sub = [clean[i + 1]]
                    else:
                        curr_sub.append(clean[i + 1])
                sub_groups.append(curr_sub)
                clean = max(sub_groups, key=lambda g: (min(len(g), 8), sum(d.confidence for d in g)))

        return clean

    def assemble_reading(self, detections: List[DigitDetection]) -> Tuple[str, float]:
        """Sort digits along the primary axis, check reading direction (handling inverted/rotated meters),

        assign decimal dials according to utility meter conventions, and construct reading representation.
        """
        if not detections:
            return "0", 0.0

        clean_dets = self.resolve_rolling_digits(detections)
        is_vertical = self._is_vertical_layout(clean_dets)

        if is_vertical:
            sorted_dets = sorted(clean_dets, key=lambda d: d.bbox[1])
        else:
            sorted_dets = sorted(clean_dets, key=lambda d: d.bbox[0])

        chars_fwd = [d.digit for d in sorted_dets]
        dec_indices = [i for i, d in enumerate(sorted_dets) if d.is_decimal]

        is_rev = False
        if dec_indices:
            avg_dec_pos = sum(dec_indices) / len(dec_indices)
            if avg_dec_pos < len(sorted_dets) / 2.0:
                is_rev = True
        else:
            def _count_lz(chars: List[str]) -> int:
                c = 0
                for ch in chars:
                    if ch == "0":
                        c += 1
                    else:
                        break
                return c

            lz_fwd = _count_lz(chars_fwd)
            tz_fwd = _count_lz(list(reversed(chars_fwd)))
            if lz_fwd == 0 and tz_fwd >= 2:
                chars_rev = list(reversed(chars_fwd))
                lz_rev = _count_lz(chars_rev)
                if lz_rev >= 2:
                    is_rev = True

        if is_rev:
            sorted_dets = list(reversed(sorted_dets))

        # Standard residential meters have at most 3 decimal dials (liters)
        dec_count = sum(1 for d in sorted_dets if d.is_decimal)
        if dec_count > 3:
            for idx, d in enumerate(sorted_dets):
                d.is_decimal = idx >= (len(sorted_dets) - 3)

        # Fallback decimal assignment when red boxes were not detected
        if not any(d.is_decimal for d in sorted_dets) and len(sorted_dets) >= 5:
            num_int = len(sorted_dets) - 3
            for idx, d in enumerate(sorted_dets):
                d.is_decimal = idx >= num_int

        integer_chars: List[str] = []
        decimal_chars: List[str] = []

        for d in sorted_dets:
            if d.is_decimal:
                decimal_chars.append(d.digit)
            else:
                integer_chars.append(d.digit)

        int_part = "".join(integer_chars) if integer_chars else "0"
        dec_part = "".join(decimal_chars)
        reading_str = f"{int_part}.{dec_part}" if dec_part else int_part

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

