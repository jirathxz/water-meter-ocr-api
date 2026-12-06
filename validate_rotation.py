"""Ablation benchmark: does in-plane rotation correction improve reading accuracy?

Runs the Stage 2 detector over real dataset images at several synthetic tilts, once
without rotation correction and once with it, and reports the difference. This is
the evidence behind the rotation feature; it is deliberately separate from
``validate_dataset.py`` so the headline numbers there stay comparable over time.

Usage:
    uv run python validate_rotation.py [--sample 60] [--angles 0,-8,-5,5,8]
"""

import argparse
import csv
import gc
import json
import time
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageOps

from water_meter_ocr.config import Settings
from water_meter_ocr.pipeline import WaterMeterPipeline
from water_meter_ocr.rotation import RotationEstimator
from water_meter_ocr.stage2_yolo import Stage2DigitDetector

DEFAULT_ANGLES = [0.0, -8.0, -5.0, 5.0, 8.0]


def _crr(gt_digits: str, pred_digits: str) -> Tuple[int, int]:
    """Right-aligned digit agreement (same convention as validate_dataset.py)."""
    matched = sum(1 for a, b in zip(reversed(gt_digits), reversed(pred_digits)) if a == b)
    return matched, len(gt_digits)


def _tolist(values: List[float]) -> Dict[str, float]:
    if not values:
        return {}
    arr = np.asarray(values, dtype=np.float64)
    return {
        "mean": round(float(arr.mean()), 4),
        "median": round(float(np.median(arr)), 4),
        "p90": round(float(np.percentile(arr, 90)), 4),
    }


def run(
    sample_size: int = 60,
    angles: List[float] | None = None,
    dataset_csv: str = "dataset/data.csv",
    images_dir: str = "dataset/images",
    model_path: str = "weights/Digit-Analog.pt",
    output_report: str = "rotation_ablation_report.json",
) -> dict:
    angles = DEFAULT_ANGLES if angles is None else angles

    print("=" * 64)
    print("  Rotation Deskew Ablation")
    print(f"  Model:   {model_path}")
    print(f"  Sample:  {sample_size} images x {len(angles)} tilts")
    print(f"  Tilts:   {angles}")
    print("=" * 64)

    settings = Settings(yolo_model_path=model_path, rotation_enabled=True)
    detector = Stage2DigitDetector(settings=settings, use_dummy=False)
    estimator = RotationEstimator(settings=settings)

    with open(dataset_csv, "r", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    items = []
    for row in rows:
        try:
            items.append((row["photo_name"], float(row["value"])))
        except (KeyError, ValueError):
            continue
        if len(items) >= sample_size:
            break

    per_angle: Dict[str, dict] = {}
    overall = {
        "baseline": {"exact": 0, "close": 0, "matched": 0, "total_digits": 0, "tested": 0, "latencies": []},
        "corrected": {"exact": 0, "close": 0, "matched": 0, "total_digits": 0, "tested": 0, "latencies": []},
    }
    applied_angles: List[float] = []

    for angle in angles:
        bucket = {
            "baseline": {"exact": 0, "close": 0, "matched": 0, "total_digits": 0, "tested": 0},
            "corrected": {"exact": 0, "close": 0, "matched": 0, "total_digits": 0, "tested": 0},
            "applied_angles": [],
        }

        for name, ground_truth in items:
            path = f"{images_dir}/{name}"
            try:
                image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
            except Exception:
                continue

            if abs(angle) > 1e-9:
                image = image.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=(128, 128, 128))

            bucket["baseline"]["tested"] += 1
            overall["baseline"]["tested"] += 1

            started = time.perf_counter()
            base_digits = detector.detect_digits(image)
            base_reading, base_value = detector.assemble_reading(base_digits)
            base_ms = (time.perf_counter() - started) * 1000.0
            overall["baseline"]["latencies"].append(base_ms)

            correct_digits, correct_value = base_digits, base_value
            applied = 0.0

            # Time only the rotation overhead; the corrected arm's total cost is
            # the baseline detection plus this.
            rotation_started = time.perf_counter()
            estimate = estimator.estimate(image, detections=base_digits)
            if estimate is not None and abs(estimate.angle) >= settings.rotation_min_angle:
                deskewed = estimator.deskew(image, estimate.angle)
                retry_digits = detector.detect_digits(deskewed)
                if WaterMeterPipeline._is_better_detection(retry_digits, base_digits):
                    correct_digits = retry_digits
                    applied = estimate.angle
                    correct_reading, correct_value = detector.assemble_reading(correct_digits)
            rotation_ms = (time.perf_counter() - rotation_started) * 1000.0
            overall["corrected"]["latencies"].append(base_ms + rotation_ms)

            if correct_digits is base_digits:
                correct_reading = base_reading

            bucket["corrected"]["tested"] += 1
            overall["corrected"]["tested"] += 1
            if applied:
                bucket["applied_angles"].append(applied)
                applied_angles.append(applied)

            for label, value, reading in (
                ("baseline", base_value, base_reading),
                ("corrected", correct_value, correct_reading),
            ):
                error = abs(value - ground_truth)
                exact = error < 1e-4 or f"{value:.3f}" == f"{ground_truth:.3f}"
                close = error <= 0.05
                if exact:
                    bucket[label]["exact"] += 1
                    overall[label]["exact"] += 1
                if close:
                    bucket[label]["close"] += 1
                    overall[label]["close"] += 1
                matched, total = _crr(
                    "".join(filter(str.isdigit, f"{ground_truth:.3f}")),
                    "".join(filter(str.isdigit, f"{value:.3f}")),
                )
                bucket[label]["matched"] += matched
                bucket[label]["total_digits"] += total
                overall[label]["matched"] += matched
                overall[label]["total_digits"] += total

            # Dataset photos are ~1000x1700; release them promptly so a long run
            # does not exhaust memory on a modest machine.
            del image, base_digits, correct_digits
            gc.collect()

        tested = max(bucket["baseline"]["tested"], 1)
        for label in ("baseline", "corrected"):
            bucket[label]["exact_pct"] = round(100.0 * bucket[label]["exact"] / tested, 2)
            bucket[label]["close_pct"] = round(100.0 * bucket[label]["close"] / tested, 2)
            digits = bucket[label]["total_digits"] or 1
            bucket[label]["crr_pct"] = round(100.0 * bucket[label]["matched"] / digits, 2)

        bucket["mean_applied_angle"] = (
            round(float(np.mean(bucket["applied_angles"])), 2) if bucket["applied_angles"] else 0.0
        )
        bucket.pop("applied_angles")
        per_angle[f"{angle:+.1f}"] = bucket

        print(
            f"  tilt {angle:+5.1f}deg | exact {bucket['baseline']['exact_pct']:5.1f}% -> "
            f"{bucket['corrected']['exact_pct']:5.1f}% | close {bucket['baseline']['close_pct']:5.1f}% -> "
            f"{bucket['corrected']['close_pct']:5.1f}% | CRR {bucket['baseline']['crr_pct']:5.2f}% -> "
            f"{bucket['corrected']['crr_pct']:5.2f}%"
        )

    summary = {"per_tilt": per_angle, "overall": {}}
    for label in ("baseline", "corrected"):
        tested = max(overall[label]["tested"], 1)
        digits = overall[label]["total_digits"] or 1
        summary["overall"][label] = {
            "tested": overall[label]["tested"],
            "exact_pct": round(100.0 * overall[label]["exact"] / tested, 2),
            "close_pct": round(100.0 * overall[label]["close"] / tested, 2),
            "crr_pct": round(100.0 * overall[label]["matched"] / digits, 2),
            "latency_ms": _tolist(overall[label]["latencies"]),
        }

    summary["corrections_applied"] = len(applied_angles)
    summary["mean_applied_angle"] = (
        round(float(np.mean(applied_angles)), 2) if applied_angles else 0.0
    )

    print("-" * 64)
    for label in ("baseline", "corrected"):
        row = summary["overall"][label]
        print(
            f"  OVERALL {label:10s} | exact {row['exact_pct']:5.2f}% | close {row['close_pct']:5.2f}% "
            f"| CRR {row['crr_pct']:5.2f}%"
        )
    print(f"  corrections applied: {summary['corrections_applied']} (mean {summary['mean_applied_angle']} deg)")
    print("=" * 64)

    with open(output_report, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, ensure_ascii=False)
    print(f"  report -> {output_report}")

    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=int, default=60)
    parser.add_argument("--angles", type=str, default=",".join(str(a) for a in DEFAULT_ANGLES))
    parser.add_argument("--output", type=str, default="rotation_ablation_report.json")
    args = parser.parse_args()

    run(
        sample_size=args.sample,
        angles=[float(a) for a in args.angles.split(",") if a.strip()],
        output_report=args.output,
    )
