from typing import List, Optional, Tuple
import cv2
import numpy as np
from PIL import Image, ImageOps

from water_meter_ocr.schemas import DigitDetection


class ColorUnitSeparator:
    """Separate cubic meters (m^3, black dials) from liters (decimals, red dials).

    Implements the dual-color-space segmentation methodology grounded in:
    - OIML R 49-1:2024 (black = cubic metres, red = sub-multiples/liters)
    - Rodriguez et al. (2014): dual-range HSV red hue thresholding
    - Alfraheed (2024): CIELAB a* opponent chromaticity invariance under lighting casts
    - Nguyen Van et al. (2025) & Syahfahlevi et al. (2026): color-aware m^3 vs liter separation
    """

    @staticmethod
    def extract_color_features(img_bgr: np.ndarray, bbox: List[int]) -> Tuple[float, float, float]:
        """Extract tight-HSV red ratio and CIELAB a* chromaticity stats for a digit box."""
        h, w = img_bgr.shape[:2]
        x1, y1, x2, y2 = bbox
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)

        patch = img_bgr[y1:y2, x1:x2]
        if patch.size == 0:
            return 0.0, 128.0, 128.0

        hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
        lab = cv2.cvtColor(patch, cv2.COLOR_BGR2LAB)

        # Dual-range red hue with S >= 85 to reject warm brownish casts on black plastic
        mask1 = cv2.inRange(hsv, np.array([0, 85, 45]), np.array([9, 255, 255]))
        mask2 = cv2.inRange(hsv, np.array([168, 85, 45]), np.array([180, 255, 255]))
        red_hsv_ratio = float(np.mean((mask1 | mask2) > 0))

        a_channel = lab[:, :, 1]
        a_mean = float(np.mean(a_channel))
        a_p90 = float(np.percentile(a_channel, 90))
        return red_hsv_ratio, a_mean, a_p90

    @staticmethod
    def _is_vertical_layout(detections: List[DigitDetection]) -> bool:
        if len(detections) <= 1:
            return False
        cxs = [(d.bbox[0] + d.bbox[2]) / 2 for d in detections]
        cys = [(d.bbox[1] + d.bbox[3]) / 2 for d in detections]
        return bool((max(cys) - min(cys)) > (max(cxs) - min(cxs)))

    def classify_and_orient(
        self,
        roi_image: Image.Image,
        ordered_dets: List[DigitDetection],
        red_boxes: Optional[List[List[int]]] = None,
    ) -> List[DigitDetection]:
        """Classify each digit as black ('cubic_meter') or red ('liter'), auto-correct

        upside-down reading direction using color anchor position, and enforce OIML R 49-1
        contiguous black-prefix / red-suffix separation.
        """
        n = len(ordered_dets)
        if n == 0:
            return ordered_dets

        # Ensure primary-axis spatial order before color profiling
        roi_image = ImageOps.exif_transpose(roi_image)
        is_vertical = self._is_vertical_layout(ordered_dets)
        dets = sorted(ordered_dets, key=lambda d: d.bbox[1] if is_vertical else d.bbox[0])

        img_rgb = np.array(roi_image.convert("RGB"))
        img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)

        feats = [self.extract_color_features(img_bgr, d.bbox) for d in dets]
        hsv_vals = np.array([f[0] for f in feats], dtype=float)
        a_means = np.array([f[1] for f in feats], dtype=float)
        a_p90s = np.array([f[2] for f in feats], dtype=float)

        # Continuous chromaticity signal combining CIELAB a* and HSV saturation
        raw_redness = (a_p90s - 128.0) + 0.5 * (a_means - 128.0) + 25.0 * hsv_vals

        # Color-driven inversion check: liters (red) belong at the trailing end (right/bottom)
        has_color_contrast = (
            float(np.max(a_p90s) - np.min(a_p90s)) >= 3.5
            or float(np.max(hsv_vals)) >= 0.08
        )
        is_rev = False
        if has_color_contrast and n >= 4:
            k_end = min(3, n // 2)
            if float(np.mean(raw_redness[:k_end])) > float(np.mean(raw_redness[-k_end:])) + 2.0:
                is_rev = True
        elif not has_color_contrast:
            chars_fwd = [d.digit for d in dets]
            lz = len(chars_fwd) - len("".join(chars_fwd).lstrip("0"))
            tz = len(chars_fwd) - len("".join(chars_fwd).rstrip("0"))
            if lz == 0 and tz >= 2:
                is_rev = True

        if is_rev:
            dets = list(reversed(dets))
            hsv_vals = hsv_vals[::-1]
            a_means = a_means[::-1]
            a_p90s = a_p90s[::-1]

        # Adaptive black-dial baseline (robust to ambient warm/cool white balance)
        prefix_len = max(1, n // 2)
        base_a_p90 = float(np.median(a_p90s[:prefix_len]))
        base_a_mean = float(np.median(a_means[:prefix_len]))
        base_hsv = float(np.median(hsv_vals[:prefix_len]))

        norm_redness = np.clip(
            0.5 * np.clip((a_p90s - base_a_p90) / 8.0, 0.0, 1.0)
            + 0.5 * np.clip((hsv_vals - base_hsv) / 0.25, 0.0, 1.0),
            0.0,
            1.0,
        )

        # Per-digit binary red hit combining CIELAB a*, tight HSV, and optional YOLO red ROI
        red_boxes = red_boxes or []
        is_red_digit: List[bool] = []
        for i in range(n):
            d_ap90 = float(a_p90s[i] - base_a_p90)
            d_amean = float(a_means[i] - base_a_mean)
            d_hsv = float(hsv_vals[i] - base_hsv)

            bx = dets[i].bbox
            bw = max(bx[2] - bx[0], 1)
            bh = max(bx[3] - bx[1], 1)
            yolo_red = False
            for rx1, ry1, rx2, ry2 in red_boxes:
                ov_x = max(0, min(bx[2], rx2) - max(bx[0], rx1))
                ov_y = max(0, min(bx[3], ry2) - max(bx[1], ry1))
                if (ov_x * ov_y) / (bw * bh) > 0.50:
                    yolo_red = True
                    break

            red_hit = (
                (d_hsv >= 0.08 and hsv_vals[i] >= 0.10)
                or (d_ap90 >= 2.5 and d_amean >= 1.2)
                or (yolo_red and d_ap90 >= 2.0)
            )
            is_red_digit.append(bool(red_hit))

        # OIML R 49-1 monotonic partition: contiguous black m^3 prefix + red liter suffix (up to 3 dials)
        trailing_start = max(1, n - 3)
        if not any(is_red_digit[trailing_start:]):
            # All-black 5-digit integer counters stay integer-only; grayscale 7-8 digit meters keep 3 decimals
            split_idx = (n - 3) if n >= 7 else n
        else:
            best_idx = n
            best_score = -1e9
            for k in range(trailing_start, n):
                agree = sum(1 for r in is_red_digit[:k] if not r) + sum(1 for r in is_red_digit[k:] if r)
                gap = float(np.mean(norm_redness[k:]) - np.mean(norm_redness[:k]))
                score = agree * 10.0 + gap
                if score > best_score:
                    best_score = score
                    best_idx = k
            split_idx = best_idx

        for i, d in enumerate(dets):
            is_dec = i >= split_idx
            d.is_decimal = is_dec
            d.dial_color = "red" if is_dec else "black"
            d.redness_score = round(float(norm_redness[i]), 4)

        return dets
