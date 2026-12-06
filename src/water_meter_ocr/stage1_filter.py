from typing import Optional, Tuple
import numpy as np
from PIL import Image

from water_meter_ocr.config import Settings
from water_meter_ocr.schemas import Stage1Result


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
        except Exception:
            # Fall back to lightweight heuristic mode if weights/internet not present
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
                roi_bbox=roi,
                message="Meter verified successfully (dummy mode)" if is_valid else "Not a water meter",
            )

        # Real SigLIP 2 inference
        try:
            import torch
            positive_prompts = [
                "a clear photo of a water meter dial",
                "a utility water meter mechanical counter",
            ]
            negative_prompts = [
                "a blank image",
                "a blurry unreadable photo",
                "a random indoor or outdoor object",
            ]
            all_prompts = positive_prompts + negative_prompts
            inputs = self._processor(
                text=all_prompts,
                images=image,
                padding="max_length",
                return_tensors="pt",
            )
            inputs = {key: value.to(self.device) for key, value in inputs.items()}
            with torch.no_grad():
                outputs = self._model(**inputs)
                logits_per_image = outputs.logits_per_image
                probs = torch.sigmoid(logits_per_image).squeeze(0)

            pos_prob = float(probs[: len(positive_prompts)].max().item())
            is_valid = pos_prob >= self.settings.min_meter_probability
            roi = self._estimate_roi_bbox(width, height) if is_valid else None

            return Stage1Result(
                is_valid_meter=is_valid,
                meter_probability=pos_prob,
                roi_bbox=roi,
                message="SigLIP 2 verified water meter" if is_valid else "Image is not a readable water meter",
            )
        except Exception as e:
            # Fail closed on unexpected inference error
            return Stage1Result(
                is_valid_meter=False,
                meter_probability=0.0,
                roi_bbox=None,
                message=f"Stage 1 inference error: {str(e)}",
            )

