import csv
import json
import os
import time
from typing import Dict, List, Tuple
import numpy as np
from PIL import Image, ImageOps
from ultralytics import YOLO

from water_meter_ocr.config import Settings
from water_meter_ocr.schemas import DigitDetection
from water_meter_ocr.stage2_yolo import Stage2DigitDetector


def run_benchmark(
    dataset_csv: str = "dataset/data.csv",
    images_dir: str = "dataset/images",
    model_path: str = "weights/Digit-Analog.pt",
    sample_size: int = 100,
    output_report: str = "validation_report.json",
):
    print("========================================================")
    print("  Water Meter OCR Dataset Validation Benchmark")
    print(f"  Model: {model_path}")
    print(f"  Dataset: {dataset_csv} (Sample Size: {sample_size})")
    print("========================================================\n")

    if not os.path.exists(model_path):
        print(f"[ERROR] Model weights not found at '{model_path}'")
        return

    # Load YOLO detector
    detector = Stage2DigitDetector(settings=Settings(yolo_model_path=model_path), use_dummy=False)

    # Read dataset annotations
    with open(dataset_csv, "r", encoding="utf-8") as f:
        reader = list(csv.DictReader(f))

    if sample_size and sample_size < len(reader):
        items = reader[:sample_size]
    else:
        items = reader

    total_tested = 0
    exact_matches = 0
    close_matches = 0  # within 0.05 m3 (allow rolling last digit rounding)
    total_gt_digits = 0
    correct_digits = 0
    latencies = []
    abs_errors = []
    error_logs = []

    print(f"[*] Starting inference on {len(items)} images...")
    start_total_time = time.perf_counter()

    for idx, item in enumerate(items):
        img_name = item["photo_name"]
        img_path = os.path.join(images_dir, img_name)

        if not os.path.exists(img_path):
            continue

        try:
            gt_val = float(item["value"])
        except ValueError:
            continue

        total_tested += 1

        t0 = time.perf_counter()
        img = ImageOps.exif_transpose(Image.open(img_path)).convert("RGB")
        digits = detector.detect_digits(img)
        reading_str, pred_val = detector.assemble_reading(digits)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(dt_ms)

        # Error metrics
        abs_err = abs(pred_val - gt_val)
        abs_errors.append(abs_err)

        # Format comparison strings (standardized to 3 decimal places)
        gt_formatted = f"{gt_val:.3f}"
        pred_formatted = f"{pred_val:.3f}"

        # Exact match (float or string)
        is_exact = (abs_err < 1e-4) or (gt_formatted == pred_formatted)
        is_close = abs_err <= 0.05  # within 50 liters (last rolling digit)

        if is_exact:
            exact_matches += 1
        if is_close:
            close_matches += 1

        # Character-level recognition rate (CRR)
        gt_clean_digits = "".join(filter(str.isdigit, gt_formatted))
        pred_clean_digits = "".join(filter(str.isdigit, pred_formatted))
        total_gt_digits += len(gt_clean_digits)
        
        # Count matching positions from right to left (aligning decimal points)
        matched_pos = sum(1 for c1, c2 in zip(reversed(gt_clean_digits), reversed(pred_clean_digits)) if c1 == c2)
        correct_digits += matched_pos

        if not is_close:
            error_logs.append({
                "photo_name": img_name,
                "ground_truth": gt_val,
                "predicted": pred_val,
                "pred_reading": reading_str,
                "abs_error": round(abs_err, 4),
                "num_detected_digits": len(digits),
            })

        if (idx + 1) % 20 == 0 or (idx + 1) == len(items):
            print(f"  Processed {idx + 1}/{len(items)} | Exact: {exact_matches}/{total_tested} ({(exact_matches/total_tested)*100:.1f}%) | Close: {close_matches}/{total_tested} ({(close_matches/total_tested)*100:.1f}%)")

    total_time = time.perf_counter() - start_total_time

    # Calculate metrics
    mrr_exact = (exact_matches / total_tested) * 100.0 if total_tested else 0.0
    mrr_close = (close_matches / total_tested) * 100.0 if total_tested else 0.0
    crr = (correct_digits / total_gt_digits) * 100.0 if total_gt_digits else 0.0
    mae = float(np.mean(abs_errors)) if abs_errors else 0.0
    median_ae = float(np.median(abs_errors)) if abs_errors else 0.0
    avg_latency = float(np.mean(latencies)) if latencies else 0.0

    summary = {
        "dataset_size": len(items),
        "total_evaluated": total_tested,
        "exact_match_rate_pct": round(mrr_exact, 2),
        "close_match_rate_pct_tol_0_05": round(mrr_close, 2),
        "character_recognition_rate_crr_pct": round(crr, 2),
        "mean_absolute_error_mae": round(mae, 4),
        "median_absolute_error": round(median_ae, 4),
        "avg_latency_ms": round(avg_latency, 2),
        "total_evaluation_time_sec": round(total_time, 2),
        "sample_errors": error_logs[:15],
    }

    with open(output_report, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print("\n========================================================")
    print("  FINAL VALIDATION BENCHMARK RESULTS")
    print("========================================================")
    print(f"  Evaluated Images:           {total_tested}")
    print(f"  Character Accuracy (CRR):   {crr:.2f}%")
    print(f"  Exact Meter Accuracy:       {mrr_exact:.2f}%")
    print(f"  Tolerance Accuracy (±0.05): {mrr_close:.2f}%")
    print(f"  Mean Absolute Error (MAE):  {mae:.4f} m³")
    print(f"  Median Absolute Error:      {median_ae:.4f} m³")
    print(f"  Average Latency:            {avg_latency:.2f} ms / image")
    print(f"  Report saved to:            {output_report}")
    print("========================================================\n")


if __name__ == "__main__":
    run_benchmark(sample_size=100)
