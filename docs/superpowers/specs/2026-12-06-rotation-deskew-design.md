# Rotation Deskew for Water Meter OCR — Design

**Date:** 2026-12-06
**Status:** approved
**Source technique:** Alves, T. S., Costa, J. B., Dutra, Y. B., Melo, T. E., Printes, A. L., & Torné, I. G. (2026).
*Robust battery rotation estimation for industrial robotics using OpenCV and template matching.*
In Y. Iano et al. (Eds.), Proceedings of the 11th Brazilian Technology Symposium (BTSym'25) (pp. 51–60).
Springer Nature Switzerland. https://doi.org/10.1007/978-3-032-24262-4_6

## Intent and why

The pipeline handles an **upside-down** meter (180°) with a sequence-reversal heuristic in
`stage2_yolo.assemble_reading`, but it has no **in-plane rotation correction**. Even a 3–10° tilt degrades
`resolve_rolling_digits`, because slot clustering (IoM > 0.40) and the median-spacing outlier filter both assume
the digit row is aligned with an image axis. A tilted row therefore produces duplicate or merged slots and the
wrong digit count.

Alves et al. solve the equivalent problem for a robot picking CR2450 batteries: segment the object by HSV mask,
find its blob centre, crop tightly, then rotate a template through an angle range and pick the angle with the
best `cv2.TM_CCORR` correlation. This design adapts that flow to the counter window.

## Goals

- Recover the in-plane tilt of the counter and deskew the ROI before digit decoding.
- Work out of the box with **no reference template asset**.
- Keep the cost bounded: at most one extra detection pass, and a coarse-to-fine angle search.
- Be unit-testable without YOLO weights or GPU.

## Non-goals

- Perspective / homography correction. A tilted-but-planar meter is in scope; a rolled or skewed *plane* is not.
- Re-training or fine-tuning the detector.
- Estimating rotation for the Flask/FastAPI layer — this is pipeline-internal.

## Anti-goals

- Making the common (already level) case slower or changing its result. Below a deadzone the image is passed
  through untouched.
- A naive full-range sweep. The paper's own reported cost is up to **4.5 s per part**; our whole pipeline
  currently runs in ~214 ms/image.

## Constraints and findings from the source paper

1. **Reported accuracy is modest.** 77.1 % of samples within a 2.5° error, ~91 % within 3°, over 0–45° at 0.5°
   steps. Accuracy is worst at low angles (0–10°) because the correlation coefficients of neighbouring angles
   are nearly equal, so the argmax is unstable. We must not claim better than we measure.
2. **The battery is circular**, so it carries no intrinsic orientation cue — hence a template is mandatory
   there. **Our counter is a row of digits**, which *does* carry an orientation cue. This is the key
   difference that lets us drop the template requirement.
3. The paper shrinks the template by 45 % before rotation to limit the black wedges that rotation creates in
   the corners (their Fig. 2).
4. The paper notes high sensitivity to lighting and scale.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | Paper-faithful: HSV mask → contour centre → crop → rotate template → `TM_CCORR` | Faithful, but needs a template asset that this repo does not ship, and only matches meters resembling it |
| B | Fit a line through the **detected digit box centres** (`np.polyfit` / `cv2.fitLine`) | No asset, works on any meter, fast, deterministic; needs ≥ 3 detections |
| C | **Projection profile**: rotate and pick the angle whose row-projection is sharpest | No asset and no detections needed; works when the detector finds nothing |
| D | **B as the default, A optional, C as fallback** | Chosen |

**Decision: D.** B is the default because it uses the strongest available signal at zero extra cost. A is
implemented and honoured when `OCR_ROTATION_TEMPLATE_PATH` is configured. C covers the case where too few
digits were found to fit a line.

## Angle convention

`angle` is always the **correction** to apply: positive rotates the content counter-clockwise, matching
`cv2.getRotationMatrix2D(center, angle, 1.0)` and PIL's `Image.rotate(angle)`. So an image that PIL rotated by
`+10` yields an estimate of `-10`, and `deskew(image, estimate)` levels it.

A single estimate loop must stay self-consistent across all three methods:

| Method | Search | Returns |
|---|---|---|
| detections | slope `m` of `cy` vs `cx` (or `dx` vs `dy` when vertical) | `atan(m)`, negated for vertical layout |
| projection | rotate ink by θ, keep the sharpest row profile | θ |
| template | rotate template by θ, keep best correlation | `-θ` (template matches the *content*, so the correction is the negation) |

## Deliberate deviations from the paper

1. **Normalised cross-correlation.** Raw `TM_CCORR` is not amplitude-normalised, and rotating a template
   changes how much of it stays inside the frame, so the raw score rewards angles that merely retain more
   pixels. Dividing by the rotated template's L2 norm makes the angles comparable. This is a correction, not a
   reproduction.
2. **`BORDER_REPLICATE` on deskew** instead of black fill, which removes the dark wedges the paper reports.
3. **Coarse-to-fine search** over a bounded ±15° range (coarse 2°, fine 0.5°) so a full sweep is ~25
   evaluations, not 61+.
4. **Template shrink ratio is configurable** (default 0.55, i.e. the paper's "reduced by 45 %").

## Components

- `src/water_meter_ocr/rotation.py` — `RotationEstimator`, `RotationEstimate`.
- `config.py` — `rotation_enabled`, `rotation_method`, `rotation_max_angle`, `rotation_coarse_step`,
  `rotation_fine_step`, `rotation_min_angle`, `rotation_template_path`, `rotation_template_scale`.
- `schemas.py` — `rotation_angle`, `rotation_method` on `MeterReadingResult` for observability.
- `pipeline.py` — detect → estimate → deskew → re-detect, keeping the better pass.
- Tests in `tests/test_rotation.py`.

## Two-pass selection rule

Pass 1 detects on the ROI. If a usable angle is found and exceeds the deadzone, the ROI is deskewed and pass 2
detects again. Between the two, prefer **more digits**; on a tie prefer **higher mean confidence**; on a
further tie keep pass 1. This is deterministic and documented so it can be asserted in tests.

## Left to the builder

Exact score normalisation for the projection profile, the coarse-to-fine step schedule, and the deadzone
default. A full perspective correction remains future work.
