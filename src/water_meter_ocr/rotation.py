"""In-plane rotation estimation and deskew for the meter counter window.

Technique adapted from Alves et al. (2026), who segment an object, crop it to its
blob centre, then rotate a template through an angle range and keep the angle with
the best ``cv2.matchTemplate`` correlation. Their object is a CR2450 battery — a
circle, which carries no intrinsic orientation cue, so a template is mandatory.

Our counter window is a *row of digits*, which does carry an orientation cue. So
the default estimator here fits a line through the detected digit boxes and needs
no reference asset, while the paper's template search is preserved as an optional
method (``OCR_ROTATION_TEMPLATE_PATH``) and a projection-profile search covers the
case where too few digits were found to fit a line.

Angle convention: ``angle`` is the CORRECTION to apply. Positive rotates content
counter-clockwise, matching ``cv2.getRotationMatrix2D`` and ``PIL.Image.rotate``.
An image rotated by +10 therefore estimates -10, and ``deskew(image, estimate)``
levels it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image

from water_meter_ocr.config import Settings
from water_meter_ocr.schemas import DigitDetection

_EPS = 1e-9

# Minimum number of digit boxes needed to fit a line with any confidence.
_MIN_DETECTIONS_FOR_FIT = 3


@dataclass(frozen=True)
class RotationEstimate:
    """Estimated in-plane correction.

    ``score`` is a relative goodness-of-fit, meaningful only for comparing angles
    inside a single estimate call — it is not a probability.
    """

    angle: float = 0.0
    score: float = 0.0
    method: str = "none"


class RotationEstimator:
    """Estimate and remove in-plane rotation of a meter counter window."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or Settings()

    # ------------------------------------------------------------------ #
    # Image helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _to_gray_array(image) -> np.ndarray:
        """Convert a PIL image or ndarray to a single-channel uint8 array."""
        if isinstance(image, Image.Image):
            return np.array(image.convert("L"))
        arr = np.asarray(image)
        if arr.ndim == 3:
            return cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        return arr

    @staticmethod
    def _rotate_about_centre(
        arr: np.ndarray,
        angle: float,
        border_mode: int = cv2.BORDER_REPLICATE,
        border_value: int = 0,
    ) -> np.ndarray:
        """Rotate about the image centre, keeping the original frame size."""
        h, w = arr.shape[:2]
        matrix = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
        return cv2.warpAffine(
            arr,
            matrix,
            (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=border_mode,
            borderValue=border_value,
        )

    @staticmethod
    def _rotate_expanding(arr: np.ndarray, angle: float) -> np.ndarray:
        """Rotate with an expanded canvas so the template is never clipped."""
        h, w = arr.shape[:2]
        matrix = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
        cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
        new_w = int(h * sin + w * cos)
        new_h = int(h * cos + w * sin)
        matrix[0, 2] += new_w / 2.0 - w / 2.0
        matrix[1, 2] += new_h / 2.0 - h / 2.0
        return cv2.warpAffine(
            arr,
            matrix,
            (new_w, new_h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=0,
        )

    @staticmethod
    def _downscale(arr: np.ndarray, max_side: int) -> np.ndarray:
        """Shrink so the longest side is at most ``max_side`` (keeps searching cheap)."""
        if not max_side or max_side <= 0:
            return arr
        h, w = arr.shape[:2]
        longest = max(h, w)
        if longest <= max_side:
            return arr
        factor = max_side / float(longest)
        return cv2.resize(
            arr,
            (max(1, int(round(w * factor))), max(1, int(round(h * factor)))),
            interpolation=cv2.INTER_AREA,
        )

    # ------------------------------------------------------------------ #
    # Angle search
    # ------------------------------------------------------------------ #

    def _search(self, score_fn: Callable[[float], float]) -> Tuple[float, float]:
        """Coarse-to-fine search for the angle maximising ``score_fn``.

        A full 0.5-degree sweep across the default +/-15 degree range would cost 61
        evaluations. Coarse (default 2 degrees) followed by a fine refinement of
        +/-coarse_step (default 0.5 degrees) costs about 25.
        """
        max_angle = float(self.settings.rotation_max_angle)
        coarse_step = max(float(self.settings.rotation_coarse_step), _EPS)
        fine_step = max(float(self.settings.rotation_fine_step), _EPS)

        best_angle, best_score = 0.0, -np.inf

        coarse = np.arange(-max_angle, max_angle + _EPS, coarse_step)
        for angle in coarse:
            score = score_fn(float(angle))
            if score > best_score:
                best_score, best_angle = score, float(angle)

        if not np.isfinite(best_score):
            return 0.0, 0.0

        low = max(-max_angle, best_angle - coarse_step)
        high = min(max_angle, best_angle + coarse_step)
        fine = np.arange(low, high + _EPS, fine_step)
        for angle in fine:
            score = score_fn(float(angle))
            if score > best_score:
                best_score, best_angle = score, float(angle)

        return best_angle, float(best_score)

    # ------------------------------------------------------------------ #
    # Approach B — from detected digit boxes (default, no asset required)
    # ------------------------------------------------------------------ #

    def estimate_from_detections(
        self, detections: Optional[Sequence[DigitDetection]]
    ) -> Optional[RotationEstimate]:
        """Fit a line through digit box centres and return the levelling angle."""
        boxes = [d for d in (detections or []) if d.bbox and len(d.bbox) == 4]
        if len(boxes) < _MIN_DETECTIONS_FOR_FIT:
            return None

        cxs = np.array([(d.bbox[0] + d.bbox[2]) / 2.0 for d in boxes], dtype=np.float64)
        cys = np.array([(d.bbox[1] + d.bbox[3]) / 2.0 for d in boxes], dtype=np.float64)

        spread_x = float(cxs.max() - cxs.min())
        spread_y = float(cys.max() - cys.min())
        if spread_x <= _EPS and spread_y <= _EPS:
            return None

        if spread_x >= spread_y:
            # Horizontal row: model cy = m * cx + b.
            slope, intercept = np.polyfit(cxs, cys, 1)
            residual = cys - (slope * cxs + intercept)
            angle = float(np.degrees(np.arctan(slope)))
        else:
            # Vertical column: model cx = m * cy + b; the correction is the negation.
            slope, intercept = np.polyfit(cys, cxs, 1)
            residual = cxs - (slope * cys + intercept)
            angle = -float(np.degrees(np.arctan(slope)))

        rmse = float(np.sqrt(np.mean(residual**2)))
        score = float(1.0 / (1.0 + rmse))
        return RotationEstimate(angle=angle, score=score, method="detections")

    # ------------------------------------------------------------------ #
    # Approach C — projection profile (fallback when digits are too few)
    # ------------------------------------------------------------------ #

    def estimate_by_projection(self, image) -> RotationEstimate:
        """Pick the angle whose binarised row-projection is sharpest.

        The profile is normalised by total ink so that rotating ink out of frame
        does not by itself change the score.
        """
        gray = self._to_gray_array(image)
        _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        ink = self._downscale(ink.astype(np.float32), int(self.settings.rotation_max_side))

        if float(ink.sum()) <= 0.0:
            return RotationEstimate(0.0, 0.0, "projection")

        def score(angle: float) -> float:
            # Constant border: rotated-in pixels contribute no ink.
            rotated = self._rotate_about_centre(
                ink, angle, border_mode=cv2.BORDER_CONSTANT, border_value=0
            )
            profile = rotated.sum(axis=1).astype(np.float64)
            total = profile.sum()
            if total <= 0.0:
                return -np.inf
            profile /= total
            # Concentrated ink => large differences between adjacent rows.
            return float(np.sum(np.diff(profile) ** 2))

        angle, value = self._search(score)
        return RotationEstimate(angle=angle, score=value, method="projection")

    # ------------------------------------------------------------------ #
    # Approach A — template matching (Alves et al., optional)
    # ------------------------------------------------------------------ #

    def estimate_by_template(self, image, template) -> Optional[RotationEstimate]:
        """Search the template's rotation by cross-correlation.

        The paper uses raw ``TM_CCORR``. Raw cross-correlation is not amplitude
        normalised, and rotating a template changes how much of it stays inside the
        frame, so an un-normalised score rewards angles that merely retain more
        pixels. Dividing by the rotated template's L2 norm makes angles comparable.
        """
        if template is None:
            return None

        gray = self._to_gray_array(image).astype(np.float32)
        tpl = self._to_gray_array(template).astype(np.float32)
        if tpl.size == 0 or gray.size == 0:
            return None

        scale = float(self.settings.rotation_template_scale)
        if 0.0 < scale < 1.0:
            tpl = cv2.resize(tpl, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

        height, width = gray.shape[:2]

        def score(angle: float) -> float:
            rotated = self._rotate_expanding(tpl, angle)
            rot_h, rot_w = rotated.shape[:2]
            if rot_h < 1 or rot_w < 1 or rot_h > height or rot_w > width:
                return -np.inf
            norm = float(np.sqrt(np.sum(rotated.astype(np.float64) ** 2)))
            if norm <= _EPS:
                return -np.inf
            result = cv2.matchTemplate(gray, rotated, cv2.TM_CCORR)
            return float(result.max()) / norm

        best_angle, value = self._search(score)
        if not np.isfinite(value):
            return None
        # The template matches the *content*, so the correction is its negation.
        return RotationEstimate(angle=-best_angle, score=value, method="template")

    # ------------------------------------------------------------------ #
    # Dispatch and application
    # ------------------------------------------------------------------ #

    def estimate(
        self,
        image,
        detections: Optional[Sequence[DigitDetection]] = None,
        template=None,
    ) -> RotationEstimate:
        """Estimate the levelling correction using the best available signal."""
        if not self.settings.rotation_enabled:
            return RotationEstimate(0.0, 0.0, "none")

        mode = str(self.settings.rotation_method or "auto").lower()

        if template is not None and mode in ("auto", "template"):
            estimate = self.estimate_by_template(image, template)
            if estimate is not None:
                return estimate

        if mode in ("auto", "detections") and detections:
            estimate = self.estimate_from_detections(detections)
            if estimate is not None:
                return estimate

        if mode in ("auto", "detections", "projection"):
            return self.estimate_by_projection(image)

        return RotationEstimate(0.0, 0.0, "none")

    def deskew(self, image: Image.Image, angle: float) -> Image.Image:
        """Rotate the image by ``angle`` to level it.

        ``BORDER_REPLICATE`` avoids the dark wedges that black fill produces in the
        corners, which the source paper reports as a problem in its own figures.
        """
        if abs(angle) < _EPS:
            return image
        arr = np.array(image.convert("RGB"))
        rotated = self._rotate_about_centre(
            arr, angle, border_mode=cv2.BORDER_REPLICATE
        )
        return Image.fromarray(rotated)
