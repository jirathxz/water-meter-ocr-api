"""Benchmark the water meter OCR pipeline on a Modal GPU.

Measures two things the local CPU numbers cannot answer:

  * accuracy  - Stage 2 detection against dataset ground truth, with and without
                the rotation stage, using the same protocol as validate_dataset.py
                so the figures stay comparable to validation_report.json;
  * speed     - per-image latency on GPU for Stage 2 alone and for the full
                two-stage pipeline (SigLIP 2 + YOLO26), which is what the API runs.

Run:
    uv run --with modal python -m modal run modal_app.py --sample 100
    $env:BENCH_GPU="A10G"; uv run --with modal python -m modal run modal_app.py

The GPU is chosen by the BENCH_GPU environment variable (default "T4").
"""

import json
import os
import statistics
import time

import modal

BENCH_GPU = os.environ.get("BENCH_GPU", "T4")

app = modal.App("water-meter-ocr-benchmark")

# Persist the Hugging Face cache so the SigLIP 2 weights download once, not per run.
hf_cache = modal.Volume.from_name("water-meter-ocr-hf-cache", create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("libglib2.0-0", "libgl1")
    .pip_install(
        "torch",
        "torchvision",
        "ultralytics",
        "opencv-python-headless",
        "numpy",
        "pillow",
        "pydantic",
        "pydantic-settings",
        "transformers",
    )
    # Build steps must precede add_local_*, otherwise Modal refuses to run them.
    .env(
        {
            "PYTHONPATH": "/root/project/src",
            "YOLO_CONFIG_DIR": "/tmp/ultralytics",
            "HF_HOME": "/root/.cache/huggingface",
            "MPLCONFIGDIR": "/tmp/mpl",
            "OPENBLAS_NUM_THREADS": "1",
        }
    )
    .add_local_dir("src/water_meter_ocr", remote_path="/root/project/src/water_meter_ocr")
    .add_local_dir("dataset/modal_bundle", remote_path="/root/bundle")
    .add_local_file("weights/Digit-Analog.pt", remote_path="/root/weights/Digit-Analog.pt")
)

BUNDLE = "/root/bundle"
MODEL = "/root/weights/Digit-Analog.pt"

# Candidate prompt bank for the Stage 1 gate. Every prompt is scored in a single
# forward pass per image, so subsets and decision rules can be evaluated offline
# afterwards rather than guessed at.
PROMPT_BANK = {
    "pos_current": [
        "a clear photo of a water meter dial",
        "a utility water meter mechanical counter",
    ],
    "pos_extended": [
        "a close-up photograph of a water meter with a numeric counter",
        "a residential water meter installed on a pipe",
        "a mechanical water meter dial with digits",
        "a water meter with a rolling digit display",
    ],
    "neg_current": [
        "a blank image",
        "a blurry unreadable photo",
        "a random indoor or outdoor object",
    ],
    "neg_extended": [
        "a photograph of a person",
        "a photograph of a document or receipt",
        "a photograph of food",
        "a landscape photograph",
        "a screenshot of a computer screen",
        "a photograph of a vehicle",
    ],
}


def _load_rows(limit: int):
    import csv

    with open(f"{BUNDLE}/data.csv", "r", encoding="utf-8") as handle:
        rows = [(r["photo_name"], float(r["value"])) for r in csv.DictReader(handle)]
    return rows[:limit]


def _digital(value: float) -> str:
    return "".join(filter(str.isdigit, f"{value:.3f}"))


def _score(pairs, latencies):
    """Same exact / close / CRR definitions as validate_dataset.py."""
    exact = close = matched = total_digits = 0
    for ground_truth, predicted in pairs:
        error = abs(predicted - ground_truth)
        if error < 1e-4 or f"{predicted:.3f}" == f"{ground_truth:.3f}":
            exact += 1
        if error <= 0.05:
            close += 1
        gt_digits = _digital(ground_truth)
        pred_digits = _digital(predicted)
        matched += sum(1 for a, b in zip(reversed(gt_digits), reversed(pred_digits)) if a == b)
        total_digits += len(gt_digits)

    tested = max(len(pairs), 1)
    return {
        "tested": len(pairs),
        "exact_pct": round(100.0 * exact / tested, 2),
        "close_pct": round(100.0 * close / tested, 2),
        "crr_pct": round(100.0 * matched / max(total_digits, 1), 2),
        "latency_ms": {
            "mean": round(statistics.fmean(latencies), 2) if latencies else 0.0,
            "median": round(statistics.median(latencies), 2) if latencies else 0.0,
            "p95": round(
                sorted(latencies)[min(len(latencies) - 1, int(0.95 * len(latencies)))], 2
            )
            if latencies
            else 0.0,
            "min": round(min(latencies), 2) if latencies else 0.0,
        },
    }


@app.function(image=image, gpu=BENCH_GPU, timeout=3600, volumes={"/root/.cache/huggingface": hf_cache})
def bench_stage2(sample_size: int = 100, warmup: int = 8) -> str:
    import torch
    from PIL import Image, ImageOps

    from water_meter_ocr.config import Settings
    from water_meter_ocr.pipeline import WaterMeterPipeline
    from water_meter_ocr.rotation import RotationEstimator
    from water_meter_ocr.stage2_yolo import Stage2DigitDetector

    print(f"[gpu] {torch.cuda.get_device_name(0)}", flush=True)
    print(f"[torch] {torch.__version__}  cuda={torch.version.cuda}", flush=True)

    rows = _load_rows(sample_size)
    settings = Settings(yolo_model_path=MODEL, rotation_enabled=True)
    detector = Stage2DigitDetector(settings=settings, use_dummy=False)
    estimator = RotationEstimator(settings=settings)

    first = ImageOps.exif_transpose(Image.open(f"{BUNDLE}/images/{rows[0][0]}")).convert("RGB")
    for _ in range(warmup):
        detector.detect_digits(first)
    torch.cuda.synchronize()

    baseline_pairs, baseline_ms = [], []
    rotation_pairs, rotation_ms = [], []
    corrections = []

    for index, (name, ground_truth) in enumerate(rows, start=1):
        img = ImageOps.exif_transpose(Image.open(f"{BUNDLE}/images/{name}")).convert("RGB")

        torch.cuda.synchronize()
        started = time.perf_counter()
        digits = detector.detect_digits(img)
        _, value = detector.assemble_reading(digits)
        torch.cuda.synchronize()
        baseline_ms.append((time.perf_counter() - started) * 1000.0)
        baseline_pairs.append((ground_truth, value))

        torch.cuda.synchronize()
        started = time.perf_counter()
        correct_digits, correct_value = digits, value
        estimate = estimator.estimate(img, detections=digits)
        if estimate is not None and abs(estimate.angle) >= settings.rotation_min_angle:
            deskewed = estimator.deskew(img, estimate.angle)
            retry = detector.detect_digits(deskewed)
            if WaterMeterPipeline._is_better_detection(retry, digits):
                correct_digits = retry
                _, correct_value = detector.assemble_reading(correct_digits)
                corrections.append(estimate.angle)
        torch.cuda.synchronize()
        rotation_ms.append((time.perf_counter() - started) * 1000.0)
        rotation_pairs.append((ground_truth, correct_value))

        if index % 25 == 0:
            print(f"  stage2 {index}/{len(rows)}", flush=True)

    return json.dumps(
        {
            "device": torch.cuda.get_device_name(0),
            "torch": torch.__version__,
            "cuda": str(torch.version.cuda),
            "images": len(rows),
            "stage2_baseline": _score(baseline_pairs, baseline_ms),
            "stage2_rotation": {
                **_score(rotation_pairs, rotation_ms),
                "corrections_applied": len(corrections),
                "mean_applied_angle": round(statistics.fmean(corrections), 2) if corrections else 0.0,
            },
        }
    )


@app.function(image=image, gpu=BENCH_GPU, timeout=3600, volumes={"/root/.cache/huggingface": hf_cache})
def bench_full_pipeline(sample_size: int = 30, warmup: int = 3, siglip_device: str = "auto") -> str:
    """Time the real API path: SigLIP 2 gate + YOLO26 digits + rotation.

    ``siglip_device`` is threaded through so the CPU and GPU encoder placements can
    be compared on the same hardware in one run.
    """
    import torch
    from PIL import Image, ImageOps

    from water_meter_ocr.config import Settings
    from water_meter_ocr.pipeline import WaterMeterPipeline

    rows = _load_rows(sample_size)
    settings = Settings(yolo_model_path=MODEL, rotation_enabled=True, siglip_device=siglip_device)
    pipeline = WaterMeterPipeline(settings=settings, use_dummy=False)

    if pipeline.stage1.use_dummy:
        return json.dumps({"error": "SigLIP 2 unavailable in container; full pipeline skipped"})

    images = [ImageOps.exif_transpose(Image.open(f"{BUNDLE}/images/{n}")).convert("RGB") for n, _ in rows]
    for img in images[:warmup]:
        pipeline.process_image(img)
    torch.cuda.synchronize()

    latencies, successes = [], 0
    failures: dict[str, int] = {}
    for index, img in enumerate(images, start=1):
        torch.cuda.synchronize()
        started = time.perf_counter()
        response = pipeline.process_image(img)
        torch.cuda.synchronize()
        latencies.append((time.perf_counter() - started) * 1000.0)
        if response.success:
            successes += 1
        else:
            code = response.error_code or "UNKNOWN"
            failures[code] = failures.get(code, 0) + 1
        if index % 10 == 0:
            print(f"  full[{siglip_device}] {index}/{len(images)}", flush=True)

    return json.dumps(
        {
            "device": torch.cuda.get_device_name(0),
            "requested_siglip_device": siglip_device,
            "resolved_siglip_device": getattr(pipeline.stage1, "device", "unknown"),
            "images": len(images),
            "success_pct": round(100.0 * successes / max(len(images), 1), 2),
            "failures": failures,
            "latency_ms": {
                "mean": round(statistics.fmean(latencies), 2),
                "median": round(statistics.median(latencies), 2),
                "p95": round(sorted(latencies)[min(len(latencies) - 1, int(0.95 * len(latencies)))], 2),
                "min": round(min(latencies), 2),
            },
        }
    )


@app.function(image=image, gpu=BENCH_GPU, timeout=3600, volumes={"/root/.cache/huggingface": hf_cache})
def collect_stage1_logits(limit_pos: int = 100) -> str:
    """Score every image against the whole prompt bank and return raw logits.

    Returning raw logits (not a decision) lets the accept/reject rule be chosen from
    data afterwards, on positives and negatives, instead of by intuition.
    """
    import torch
    from PIL import Image, ImageOps

    from water_meter_ocr.config import Settings
    from water_meter_ocr.stage1_filter import Stage1Filter

    stage = Stage1Filter(settings=Settings(yolo_model_path=MODEL), use_dummy=False)
    if stage.use_dummy:
        return json.dumps({"error": "SigLIP 2 unavailable in container"})

    prompts = [text for group in PROMPT_BANK.values() for text in group]
    labels = [group for group, items in PROMPT_BANK.items() for _ in items]

    records = []

    def score(path: str, name: str, kind: str, subkind: str) -> None:
        img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        inputs = stage._processor(
            text=prompts, images=img, padding="max_length", return_tensors="pt"
        )
        inputs = {key: value.to(stage.device) for key, value in inputs.items()}
        with torch.no_grad():
            logits = stage._model(**inputs).logits_per_image.squeeze(0)
        records.append(
            {
                "name": name,
                "kind": kind,
                "subkind": subkind,
                "width": img.size[0],
                "height": img.size[1],
                "variance": round(stage._calculate_image_variance(img), 3),
                "lap_var": round(stage._calculate_laplacian_variance(img), 4),
                "logits": [round(float(v), 5) for v in logits.tolist()],
            }
        )

    for name, _ in _load_rows(limit_pos):
        score(f"{BUNDLE}/images/{name}", name, "positive", "photo")

    with open(f"{BUNDLE}/negatives_manifest.json", "r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    for row in manifest:
        score(f"{BUNDLE}/{row['path']}", os.path.basename(row["path"]), "negative", row["kind"])
        if len(records) % 50 == 0:
            print(f"  scored {len(records)}", flush=True)

    return json.dumps(
        {"prompts": prompts, "labels": labels, "device": stage.device, "records": records}
    )


@app.local_entrypoint()
def collect(limit_pos: int = 100, out: str = "stage1_gate_logits.json"):
    payload = json.loads(collect_stage1_logits.remote(limit_pos=limit_pos))
    if "error" in payload:
        raise SystemExit(payload["error"])
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    pos = sum(1 for r in payload["records"] if r["kind"] == "positive")
    neg = sum(1 for r in payload["records"] if r["kind"] == "negative")
    print(f"wrote {out}: {pos} positives, {neg} negatives, {len(payload['prompts'])} prompts")


@app.local_entrypoint()
def main(sample: int = 100, pipeline_sample: int = 30):
    started = time.time()
    print(f"Modal benchmark on {BENCH_GPU}", flush=True)

    # Results cross the wire as JSON strings: unpickling a rich object locally would
    # import torch on this machine, which cannot load its DLLs under memory pressure.
    accuracy = json.loads(bench_stage2.remote(sample_size=sample))
    print(json.dumps(accuracy, indent=2), flush=True)

    # Controlled A/B of the Stage 1 encoder placement on the same GPU.
    cpu_arm = json.loads(bench_full_pipeline.remote(sample_size=pipeline_sample, siglip_device="cpu"))
    print(json.dumps(cpu_arm, indent=2), flush=True)
    gpu_arm = json.loads(bench_full_pipeline.remote(sample_size=pipeline_sample, siglip_device="auto"))
    print(json.dumps(gpu_arm, indent=2), flush=True)

    report = {
        "gpu": BENCH_GPU,
        "device": accuracy.get("device"),
        "wall_time_sec": round(time.time() - started, 1),
        "stage2": accuracy,
        "full_pipeline_siglip_cpu": cpu_arm,
        "full_pipeline_siglip_gpu": gpu_arm,
    }
    with open("modal_benchmark_report.json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
    print("report -> modal_benchmark_report.json", flush=True)