import math
import warnings
from typing import Optional, Sequence, Tuple
import numpy as np
from PIL import Image

from water_meter_ocr.config import Settings
from water_meter_ocr.schemas import Stage1Result

# Prompt bank for the zero-shot gate. Positives come first: the decision helpers
# below split the logit vector at len(POSITIVE_PROMPTS).
POSITIVE_PROMPTS: Tuple[str, ...] = (
    "a clear photo of a water meter dial",
    "a utility water meter mechanical counter",
)

NEGATIVE_PROMPTS: Tuple[str, ...] = (
    "a blank image",
    "a blurry unreadable photo",
    "a random indoor or outdoor object",
)

DEFAULT_MARGIN_THRESHOLD = 6.0


def _sigmoid(value: float) -> float:
    """Numerically stable logistic function."""
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exp_value = math.exp(value)
    return exp_value / (1.0 + exp_value)


def stage1_probability(logits: Sequence[float], n_positive: int = len(POSITIVE_PROMPTS)) -> float:
    """Best calibrated probability across the positive prompts.

    Reported for observability. It is no longer the decision variable by default.
    """
    return max(_sigmoid(float(value)) for value in logits[:n_positive])


def stage1_margin(logits: Sequence[float], n_positive: int = len(POSITIVE_PROMPTS)) -> float:
    """Best positive-prompt logit minus best negative-prompt logit.

    SigLIP's ``logits_per_image`` carry a learned scale and bias, so an absolute
    sigmoid threshold is poorly calibrated. The difference between the two prompt
    groups answers the actually relevant question -- does this look *more* like a
    meter than like junk -- and is stable across held-out splits.
    """
    positive = max(float(value) for value in logits[:n_positive])
    tail = list(logits[n_positive:])
    negative = max(float(value) for value in tail) if tail else 0.0
    return positive - negative


def is_meter(
    logits: Sequence[float],
    n_positive: int = len(POSITIVE_PROMPTS),
    *,
    mode: str = "margin",
    min_probability: float = 0.50,
    margin_threshold: float = DEFAULT_MARGIN_THRESHOLD,
) -> bool:
    """Apply the Stage 1 accept/reject rule.

    ``mode="margin"`` (default) is the validated rule. ``mode="absolute"`` keeps the
    original behaviour of thresholding a single prompt's sigmoid, for comparison.
    """
    if str(mode).strip().lower() == "absolute":
        return stage1_probability(logits, n_positive) >= min_probability
    return stage1_margin(logits, n_positive) >= margin_threshold


def resolve_torch_device(preference: str = "auto") -> str:
    """Resolve a torch device string, degrading to CPU when no GPU is present.

    A "cuda" request without an available GPU must not crash inference, so it
    falls back to CPU rather than raising.
    """
    preference = (preference or "auto").strip().lower()
    try:
        import torch
    except Exception:
        return "cpu"

    if preference == "cpu":
        return "cpu"
    if preference.startswith("cuda"):
        return preference if torch.cuda.is_available() else "cpu"
    return "cuda" if torch.cuda.is_available() else "cpu"


class Stage1Filter:
    """Stage 1: Validates that the input image is a readable water meter

    and locates the region-of-interest (ROI) using SigLIP 2 zero-shot grounding.
    """

    def __init__(self, settings: Optional[Settings] = None, use_dummy: bool = False):
        self.settings = settings or Settings()
        self.use_dummy = use_dummy
        self._dummy_probability: Optional[float] = None
        self._model = None
        self._processor = None
        self.device = "cpu"

        if not self.use_dummy:
            self._load_siglip2()

    def _load_siglip2(self) -> None:
        """Lazy load SigLIP 2 processor and model from Hugging Face if available."""
        try:
            from transformers import AutoModel, AutoProcessor
            self._processor = AutoProcessor.from_pretrained(self.settings.siglip_model_id)
            self._model = AutoModel.from_pretrained(self.settings.siglip_model_id)
            # Place the encoder on the GPU when one is available. Without this the
            # model stays on CPU even on a GPU host, which made Stage 1 dominate the
            # cost of the whole pipeline.
            resolved = resolve_torch_device(self.settings.siglip_device)
            try:
                self._model = self._model.to(resolved)
                self.device = resolved
            except Exception:
                # A failed transfer leaves the CPU model in place.
                self.device = "cpu"
            self._model.eval()
        except Exception as exc:
            # Fall back to lightweight heuristic mode if weights/internet not present.
            # Warn loudly: this used to happen silently whenever `transformers` was
            # missing from the environment, leaving the gate accepting everything.
            warnings.warn(
                f"SigLIP 2 could not be loaded ({exc.__class__.__name__}: {exc}). "
                "Stage 1 is running in dummy mode and will not reject non-meter images.",
                RuntimeWarning,
                stacklevel=2,
            )
            self.use_dummy = True

    def set_dummy_probability(self, prob: float) -> None:
        """Override verification probability for deterministic testing."""
        self._dummy_probability = max(0.0, min(1.0, prob))

    def _calculate_image_variance(self, image: Image.Image) -> float:
        """Calculate grayscale contrast variance."""
        gray = image.convert("L")
        arr = np.asarray(gray, dtype=np.float32)
        return float(np.var(arr))

    def _calculate_laplacian_variance(self, image: Image.Image) -> float:
        """Calculate Laplacian edge variance to detect severely blurred unreadable images."""
        from PIL import ImageFilter
        # 3x3 discrete Laplacian kernel
        lap = image.convert("L").filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1))
        arr = np.asarray(lap, dtype=np.float32)
        return float(np.var(arr))


    def _estimate_roi_bbox(self, width: int, height: int) -> list[int]:
        """Estimate the mechanical counter region box [x1, y1, x2, y2].

        In standard utility water meters, the mechanical drum sits in the central horizontal third.
        """
        x1 = int(width * 0.15)
        y1 = int(height * 0.30)
        x2 = int(width * 0.85)
        y2 = int(height * 0.65)
        return [x1, y1, x2, y2]

    def verify_and_locate(self, image: Image.Image) -> Stage1Result:
        """Verify image quality and detect water meter ROI."""
        width, height = image.size
        if width < 32 or height < 32:
            return Stage1Result(
                is_valid_meter=False,
                meter_probability=0.0,
                roi_bbox=None,
                message="Image resolution is too low to extract meter reading",
            )

        variance = self._calculate_image_variance(image)
        lap_var = self._calculate_laplacian_variance(image)
        # Flat image or severe blur with near-zero edge response
        if variance < 10.0 or lap_var < 0.5:
            return Stage1Result(
                is_valid_meter=False,
                meter_probability=0.01,
                roi_bbox=None,
                message="Invalid, blank, or severely blurred image detected (insufficient edge/contrast)",
            )

        if self.use_dummy:
            prob = self._dummy_probability if self._dummy_probability is not None else 0.85
            is_valid = prob >= self.settings.min_meter_probability
            roi = self._estimate_roi_bbox(width, height) if is_valid else None
            return Stage1Result(
                is_valid_meter=is_valid,
                meter_probability=prob,
                meter_margin=self.settings.siglip_margin_threshold if is_valid else 0.0,
                roi_bbox=roi,
                message="Meter verified successfully (dummy mode)" if is_valid else "Not a water meter",
            )

        # Real SigLIP 2 inference
        try:
            import torch
            all_prompts = list(POSITIVE_PROMPTS) + list(NEGATIVE_PROMPTS)
            inputs = self._processor(
                text=all_prompts,
                images=image,
                padding="max_length",
                return_tensors="pt",
            )
            inputs = {key: value.to(self.device) for key, value in inputs.items()}
            with torch.no_grad():
                logits = self._model(**inputs).logits_per_image.squeeze(0).tolist()

            probability = stage1_probability(logits)
            margin = stage1_margin(logits)
            is_valid = is_meter(
                logits,
                mode=self.settings.siglip_decision,
                min_probability=self.settings.min_meter_probability,
                margin_threshold=self.settings.siglip_margin_threshold,
            )
            roi = self._estimate_roi_bbox(width, height) if is_valid else None

            return Stage1Result(
                is_valid_meter=is_valid,
                meter_probability=probability,
                meter_margin=margin,
                roi_bbox=roi,
                message=(
                    "SigLIP 2 verified water meter"
                    if is_valid
                    else f"Image is not a readable water meter (margin {margin:.2f})"
                ),
            )
        except Exception as e:
            # Fail closed on unexpected inference error
            return Stage1Result(
                is_valid_meter=False,
                meter_probability=0.0,
                roi_bbox=None,
                message=f"Stage 1 inference error: {str(e)}",
            )

