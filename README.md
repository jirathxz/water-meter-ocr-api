# Water Meter OCR Service

**Two-stage computer vision OCR for mechanical water meters — SigLIP 2 quality gate + YOLO26 digit detection.**

[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![uv](https://img.shields.io/badge/managed%20by-uv-261230.svg)](https://github.com/astral-sh/uv)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![Flask](https://img.shields.io/badge/UI-Flask-000000.svg)](https://flask.palletsprojects.com/)
[![Ultralytics](https://img.shields.io/badge/model-YOLO26-FF6F00.svg)](https://docs.ultralytics.com/)
[![SigLIP 2](https://img.shields.io/badge/model-SigLIP%202-4285F4.svg)](https://huggingface.co/google/siglip2-base-patch16-224)

A production-oriented OCR service that reads residential water meters from a photograph. It rejects unreadable
input before spending compute on it, resolves the mechanical *rolling half-digit* problem on analog counter
drums, and separates cubic metres from litres using the colour coding mandated by **OIML R 49-1**.

For the full academic bibliography and journal-quality assessment behind the design decisions, see
[apa7.md](apa7.md).

---

## Table of Contents

- [Overview](#overview)
- [Two-Stage Architecture](#two-stage-architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Quickstart](#quickstart)
- [Running the Services](#running-the-services)
- [API Reference](#api-reference)
- [Configuration](#configuration)
- [Benchmark Results](#benchmark-results)
- [Testing](#testing)
- [Algorithm Notes](#algorithm-notes)
- [Limitations](#limitations)
- [Roadmap](#roadmap)
- [References](#references)
- [License](#license)

---

## Overview

Reading a water meter looks trivial to a human and is stubbornly hard for a computer, for three reasons:

1. **Junk input.** A large fraction of real submissions are blurry, blank, badly cropped, or not meters at all.
2. **Rolling drums.** Mechanical counters are not seven-segment displays. Each digit wheel rotates
   continuously, so a photographed wheel is frequently caught *between* two numbers, showing a sliver of each.
3. **Two units, one dial.** Per OIML R 49-1, whole cubic metres are printed on black drums and litres on red
   drums. Reading the colour boundary correctly is what makes the difference between `142.85` and `14285`.

This service addresses each explicitly: a zero-shot gatekeeper (Stage 1), then slot-clustered detection plus
dual-colour-space segmentation (Stage 2).

**What you get:** a FastAPI service with OpenAPI docs, a Flask web test bench, and a single `run.bat` that
launches either or both on Windows.

---

## Two-Stage Architecture

```
                        ┌─────────────────────────────────────────────┐
   image bytes  ──────► │  Stage 1 — Quality Gatekeeper               │
   (JPEG/PNG/WebP)      │  SigLIP 2 zero-shot verification            │
                        │                                             │
                        │  1. resolution check      (>= 32 x 32 px)   │
                        │  2. contrast variance     (>= 10.0)         │
                        │  3. Laplacian variance    (>= 0.5)          │
                        │  4. SigLIP 2 prompt match (>= 0.50)         │
                        │                                             │
                        │  reject → STAGE1_VERIFICATION_FAILED        │
                        └────────────────────┬────────────────────────┘
                                             │ ROI crop
                                             ▼
                        ┌─────────────────────────────────────────────┐
                        │  Stage 2 — Digit Detection & Sequence Solver│
                        │  YOLO26 (NMS-free)                          │
                        │                                             │
                        │  1. detect digit / half / red boxes         │
                        │  2. cluster boxes into reel slots (IoM)     │
                        │  3. resolve rolling half-digits             │
                        │  4. dual-colour-space m³ / litre split      │
                        │  5. orientation + reading assembly          │
                        │                                             │
                        │  reject → NO_DIGITS_DETECTED                │
                        └────────────────────┬────────────────────────┘
                                             ▼
                             { raw_reading, numeric_value,
                               cubic_meters, liters_part,
                               confidence, digits[], latency_ms }
```

### Stage 1 — Quality Gatekeeper (SigLIP 2)

Uses Google **SigLIP 2** (`google/siglip2-base-patch16-224`) as a zero-shot vision-language classifier. The
image is scored against positive prompts (*"a clear photo of a water meter dial"*, *"a utility water meter
mechanical counter"*) and negative prompts (*"a blank image"*, *"a blurry unreadable photo"*, *"a random indoor
or outdoor object"*). A sigmoid over `logits_per_image` yields the meter probability, which must clear
`OCR_MIN_METER_PROBABILITY`.

Three cheap checks run **before** the transformer, so obviously unusable images never reach the model:

| Check | Threshold | Catches |
|---|---|---|
| Minimum resolution | `32 x 32 px` | Thumbnails, corrupt crops |
| Grayscale variance | `>= 10.0` | Blank / flat images |
| Laplacian variance | `>= 0.5` | Severe motion blur, defocus |

The stage **fails closed**: any unexpected inference error returns `is_valid_meter=False` rather than letting an
unverified image through to the detector.

> **Note on ROI:** the counter region is currently located by a heuristic central-band estimate (15–85 % width,
> 30–65 % height), which matches the layout of standard residential meters. It is *not* a learned grounding
> output. See [Roadmap](#roadmap).

### Stage 2 — Digit Detection & Sequence Solver (YOLO26)

**Ultralytics YOLO26** runs NMS-free object detection on the cropped counter window. The model's class set is
interpreted as follows:

| Class name pattern | Handling |
|---|---|
| `0`–`9` | Digit candidate |
| `half*` (e.g. `half 4`) | Digit candidate flagged `is_half_digit` |
| `red` | Red-dial region → passed to the colour separator as an anchor |
| `reading digit`, `black`, `white` | Ignored (non-terminal classes in the source ontology) |

Detections then pass through three resolution stages:

1. **Slot clustering** (`resolve_rolling_digits`) — boxes are clustered into reel columns along the dominant
   axis using intersection-over-minimum (`IoM > 0.40`). When a rolling wheel produces two overlapping candidate
   boxes for one slot, the higher-confidence box wins. Layout is auto-detected as horizontal or vertical.
2. **Outlier rejection** — for counters with more than 8 candidates, gaps larger than `2.5 x` the median
   spacing split the sequence into sub-groups and only the strongest contiguous group is kept. This discards
   detached artifacts such as casing serial numbers.
3. **Orientation recovery** (`assemble_reading`) — if decimal dials sit in the leading half, or if a
   leading-zero/trailing-zero heuristic indicates it, the sequence is reversed to handle upside-down or
   rotated photographs.

Finally, decimal dials are capped at 3 (residential meters) and `raw_reading`, `numeric_value`,
`cubic_meters`, and `liters_part` are assembled.

---

## Tech Stack

| Layer | Technology | Role |
|---|---|---|
| Stage 1 model | SigLIP 2 (`transformers`, `torch`) | Zero-shot meter verification |
| Stage 2 model | YOLO26 (`ultralytics`) | NMS-free digit detection |
| Colour analysis | OpenCV, NumPy | HSV + CIELAB segmentation |
| Image I/O | Pillow | Decode, EXIF auto-orient |
| Async API | FastAPI + Uvicorn | Inference offloaded via `asyncio.to_thread` |
| Web UI / adapter | Flask + Jinja2 | Test bench at `/` |
| Contracts | Pydantic v2 | Request/response schemas |
| Packaging | `uv`, Hatchling | Locked, reproducible installs |
| Tests | pytest, pytest-asyncio | 20 unit + integration tests |

---

## Project Structure

```
.
├── src/water_meter_ocr/
│   ├── __init__.py            # Package version
│   ├── config.py              # Settings (pydantic-settings, OCR_ env prefix)
│   ├── schemas.py             # DigitDetection, Stage1Result, MeterReadingResult, OCRResponse
│   ├── stage1_filter.py       # SigLIP 2 gatekeeper + quality heuristics
│   ├── stage2_yolo.py         # YOLO26 detection, slot clustering, reading assembly
│   ├── color_separator.py     # OIML R 49-1 black/red dial separation
│   ├── pipeline.py            # WaterMeterPipeline — orchestration + error mapping
│   ├── api_fastapi.py         # FastAPI app factory (multipart + base64 endpoints)
│   ├── api_flask.py           # Flask app factory (web UI + API)
│   └── templates/index.html   # White-theme web test bench
├── tests/                     # 9 test modules, 20 tests
├── docs/superpowers/plans/    # Design & implementation plan
├── weights/                   # Model weights (gitignored)
├── dataset/                   # Benchmark images + labels (gitignored)
├── validate_dataset.py        # Benchmark harness → validation_report.json
├── validation_report.json     # Last recorded benchmark results
├── run.bat                    # Windows all-in-one launcher
├── pyproject.toml             # Dependencies and pytest config
├── uv.lock                    # Locked dependency graph
├── apa7.md                    # Academic bibliography
└── README.md
```

---

## Quickstart

### Prerequisites

- **Python 3.11+**
- **[uv](https://docs.astral.sh/uv/)** — `winget install astral-sh.uv`, `brew install uv`, or
  `curl -LsSf https://astral.sh/uv/install.sh | sh`
- *(Optional)* CUDA-capable GPU for acceleration; PyTorch falls back to CPU automatically

### 1. Install dependencies

```bash
git clone https://github.com/jirathxz/water-meter-ocr-api.git
cd water-meter-ocr-api
uv sync
```

### 2. Provide model weights

`weights/` and `dataset/` are **gitignored** to keep the repository small, so these files are not cloned. Place
the digit detector at the path the config expects:

```
weights/Digit-Analog.pt
```

`config.py` prefers `weights/Digit-Analog.pt` and falls back to `models/yolo26_water_meter_digits.pt` if the
former is absent. Override either with `OCR_YOLO_MODEL_PATH`.

SigLIP 2 downloads automatically from Hugging Face on first run and is cached in `~/.cache/huggingface`.

> **No weights yet?** Both stages degrade gracefully to a deterministic dummy mode, which keeps the API,
> pipeline, and test suite fully exercisable without any model files.

### 3. Run

#### Windows — all-in-one launcher

Double-click `run.bat` (or run it from a terminal). It syncs the environment with `uv` and presents a menu:

| Option | Action |
|---|---|
| **[1]** | Flask Web UI + API on port **5000** — `http://localhost:5000` *(default)* |
| **[2]** | FastAPI service + Swagger on port **8000** — `http://localhost:8000/docs` |
| **[3]** | Run both services concurrently (5000 and 8000) |
| **[4]** | Run the pytest suite |

#### Manual commands

```bash
# FastAPI (async, OpenAPI docs)
uv run uvicorn src.water_meter_ocr.api_fastapi:app --host 0.0.0.0 --port 8000 --reload

# Flask (web test bench)
uv run python -m src.water_meter_ocr.api_flask

# Tests
uv run pytest tests/ -v
```

### ขั้นตอนเริ่มต้นแบบย่อ (ภาษาไทย)

1. ติดตั้ง **Python 3.11+** และ **uv**
2. รัน `uv sync` เพื่อติดตั้ง dependencies ทั้งหมด
3. วางไฟล์โมเดลไว้ที่ `weights/Digit-Analog.pt` (โฟลเดอร์นี้ถูก gitignore ไว้)
4. ดับเบิลคลิก **`run.bat`** แล้วเลือกเมนู:
   - `[1]` หน้าเว็บทดสอบ Flask → `http://localhost:5000`
   - `[2]` FastAPI + Swagger → `http://localhost:8000/docs`
   - `[3]` รันทั้งสองบริการพร้อมกัน
   - `[4]` รันชุดทดสอบ pytest

---

## API Reference

### Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness probe; reports `dummy_mode` |
| `POST` | `/api/v1/ocr/water-meter` | Multipart image upload (`file` field) |
| `POST` | `/api/v1/ocr/water-meter/base64` | JSON body with `image_base64` (data-URL prefixes accepted) |
| `GET` | `/` | Flask only — interactive web test bench |
| `GET` | `/docs`, `/redoc` | FastAPI only — OpenAPI documentation |

**Upload constraints:** JPEG, PNG, or WebP. Requests over `OCR_MAX_UPLOAD_SIZE_MB` return **413**; unsupported
media types return **415**.

### Health check

```bash
curl -X GET http://localhost:8000/health
```

```json
{
  "status": "ok",
  "app": "Water Meter OCR Service",
  "dummy_mode": false
}
```

### Multipart upload

```bash
curl -X POST "http://localhost:8000/api/v1/ocr/water-meter" \
     -H "accept: application/json" \
     -F "file=@/path/to/water_meter.jpg;type=image/jpeg"
```

### Base64 upload

```bash
curl -X POST "http://localhost:8000/api/v1/ocr/water-meter/base64" \
     -H "Content-Type: application/json" \
     -d '{"image_base64": "data:image/jpeg;base64,/9j/4AAQSkZJRg..."}'
```

### Successful response

```json
{
  "success": true,
  "data": {
    "raw_reading": "00142.85",
    "numeric_value": 142.85,
    "cubic_meters": 142,
    "liters_part": "85",
    "confidence": 0.945,
    "digits": [
      { "digit": "0", "confidence": 0.97, "bbox": [85, 125, 110, 175], "is_decimal": false, "is_half_digit": false, "dial_color": "black", "redness_score": 0.0 },
      { "digit": "1", "confidence": 0.98, "bbox": [145, 125, 170, 175], "is_decimal": false, "is_half_digit": false, "dial_color": "black", "redness_score": 0.0 },
      { "digit": "4", "confidence": 0.95, "bbox": [175, 125, 200, 175], "is_decimal": false, "is_half_digit": false, "dial_color": "black", "redness_score": 0.01 },
      { "digit": "2", "confidence": 0.92, "bbox": [205, 125, 230, 175], "is_decimal": false, "is_half_digit": false, "dial_color": "black", "redness_score": 0.0 },
      { "digit": "8", "confidence": 0.91, "bbox": [245, 125, 270, 175], "is_decimal": true,  "is_half_digit": false, "dial_color": "red",   "redness_score": 0.88 },
      { "digit": "5", "confidence": 0.89, "bbox": [275, 125, 300, 175], "is_decimal": true,  "is_half_digit": false, "dial_color": "red",   "redness_score": 0.91 }
    ],
    "latency_ms": 38.4
  },
  "error": null,
  "error_code": null
}
```

### Error responses

Every failure keeps HTTP 200 for pipeline-level rejections (the request was valid; the *image* was not) and
returns a machine-readable `error_code`:

```json
{
  "success": false,
  "data": null,
  "error": "Stage 1 Verification Failed: Invalid, blank, or severely blurred image detected (insufficient edge/contrast) (score: 0.01)",
  "error_code": "STAGE1_VERIFICATION_FAILED"
}
```

| `error_code` | Meaning |
|---|---|
| `STAGE1_VERIFICATION_FAILED` | Not a meter, or too blurry / flat / small to read |
| `NO_DIGITS_DETECTED` | Meter passed Stage 1, but no counter digits were found |
| `EMPTY_PAYLOAD` | Zero-byte upload |
| `INVALID_IMAGE_FORMAT` | Bytes could not be decoded as an image |

---

## Configuration

All settings use the `OCR_` environment prefix and can be supplied via environment variables or a `.env` file
(see `src/water_meter_ocr/config.py`).

| Variable | Default | Description |
|---|---|---|
| `OCR_SIGLIP_MODEL_ID` | `google/siglip2-base-patch16-224` | Hugging Face repository for the Stage 1 model |
| `OCR_MIN_METER_PROBABILITY` | `0.50` | Minimum probability required to pass Stage 1 |
| `OCR_YOLO_MODEL_PATH` | `weights/Digit-Analog.pt` *(if present, else `models/yolo26_water_meter_digits.pt`)* | Stage 2 weights |
| `OCR_DIGIT_CONFIDENCE_THRESHOLD` | `0.40` | Detection confidence threshold for digits |
| `OCR_IOU_THRESHOLD` | `0.50` | IoU threshold for overlapping boxes |
| `OCR_MAX_UPLOAD_SIZE_MB` | `15` | Maximum upload size in megabytes |
| `OCR_HOST` | `0.0.0.0` | Bind address |
| `OCR_PORT` | `8000` | Default FastAPI port |
| `OCR_DEBUG` | `false` | Debug mode |

Example `.env`:

```env
OCR_MIN_METER_PROBABILITY=0.60
OCR_DIGIT_CONFIDENCE_THRESHOLD=0.45
OCR_MAX_UPLOAD_SIZE_MB=20
```

---

## Benchmark Results

Produced by `validate_dataset.py` over a 100-image sample of the held-out set, committed as
[validation_report.json](validation_report.json):

| Metric | Value |
|---|---|
| Images evaluated | 100 |
| Character Recognition Rate (CRR) | **94.94 %** |
| Exact reading match | **82.0 %** |
| Match within ±0.05 m³ | **91.0 %** |
| Median absolute error | **0.0 m³** |
| Mean absolute error | 714.94 m³ |
| Average latency | **213.9 ms / image** |

> **Reading the MAE honestly.** The mean is dominated by a single catastrophic outlier (a 5-digit counter read
> as `72210` instead of `1227`, contributing ~71 000 m³ on its own) — and it is computed over *all* digits
> including gram-level fractions, so it is inflated relative to the actual reading quality. The **median
> absolute error of 0.0 m³** is the more representative figure, and it is corroborated by the 91 % ±0.05 m³
> agreement rate. This metric is reported as-is rather than quietly dropped, because it points directly at the
> failure mode in [Limitations](#limitations).

Reproduce with:

```bash
uv run python validate_dataset.py
```

---

## Testing

```bash
uv run pytest tests/ -v
```

The suite covers 20 tests across 9 modules — unit tests for the colour separator, Stage 1 filter, Stage 2
detector, schemas, and config, plus API contract tests for both frameworks and an end-to-end integration test.
Model-backed paths are exercised through the injectable dummy mode, so the suite runs in CI without weights or
a GPU.

---

## Algorithm Notes

### Resolving rolling half-digits

A mechanical digit wheel caught mid-rotation produces two overlapping detections for a single physical slot.
Naïvely sorting by x-coordinate yields an extra digit and a wrong reading. Instead, boxes are clustered into
*reel slots* by intersection-over-minimum along the dominant axis:

```
IoM(box_a, box_b) = overlap_along_primary_axis / min(extent_a, extent_b)
```

Pairs exceeding `0.40` share a slot; the highest-confidence member represents it. IoM (rather than IoU) is used
deliberately because a mid-roll sliver has a *small* area but a *large* overlap with its sibling box — IoU would
reject exactly the pairing we need.

### Colour separation per OIML R 49-1

Whole cubic metres must be read from black drums and litres from red drums. A single HSV hue threshold is
fragile under warm indoor lighting and on aged plastic, so two independent signals are fused:

- **HSV dual-range red mask** — hue `0–9` or `168–180`, saturation `>= 85`, value `>= 45`; the saturation floor
  rejects warm brownish casts that would otherwise read as red.
- **CIELAB `a*` opponent chromaticity** — mean and 90th percentile. The `a*` axis is largely invariant to
  illumination colour casts, which is what makes it reliable on faded dials.

A **per-image adaptive baseline** is then subtracted, taken from the median of the leading (black) dials, so
white-balance drift does not shift the decision boundary. Finally, a monotonic partition enforces the OIML
constraint that the reading is a **contiguous black prefix followed by a red suffix** of at most three litre
dials, scoring each candidate split by label agreement plus the redness gap.

Each digit also receives a normalised `redness_score` in `[0, 1]` for downstream inspection.

---

## Limitations

Known and deliberate, stated plainly:

- **Short or truncated counters.** The hardest benchmark failures are counters where the leading digits were
  not detected at all (e.g. ground truth `1227.0` read as `72210`, or `60.509` read as `0.509`). A single
  missed wheel changes the magnitude of the reading, not just a digit.
- **ROI is heuristic.** Stage 1 does not yet *learn* the counter location; the fixed central band assumes a
  conventional framing and will not survive unusual crops or extreme angles.
- **Fixed 3-dial litre assumption.** Meters with a different number of decimal dials need
  `OCR_*` tuning or a code change.
- **No perspective correction.** Severely tilted photographs rely on the orientation-reversal heuristic rather
  than a homography.
- **Serial numbers and other printed digits** are only filtered by the outlier heuristic, not by a dedicated
  classifier.
- **Latency measured on CPU.** The 213.9 ms figure is single-image CPU inference, not a throughput benchmark.

---

## Roadmap

- [ ] Learning-based ROI grounding (replace the central-band heuristic with SigLIP 2 patch grounding or a
      lightweight detector)
- [ ] Digit-count-aware decoding to eliminate the truncated-reading failure mode
- [ ] Perspective / homography normalisation of the counter face
- [ ] Batch inference endpoint and GPU throughput benchmarks
- [ ] ONNX / TensorRT export path for edge deployment
- [ ] Dockerfile and CI workflow

---

## References

The implementation is grounded in the following standards and literature. The complete annotated bibliography
lives in [apa7.md](apa7.md).

- **OIML R 49-1:2024** — *Water meters for cold potable water and hot water, Part 1: Metrological and
  technical requirements.* International Organization of Legal Metrology. (Black = cubic metres, red =
  sub-multiples.)
- Google Research — **SigLIP 2**: multilingual vision-language encoders with improved semantic understanding
  and dense features. [`google/siglip2-base-patch16-224`](https://huggingface.co/google/siglip2-base-patch16-224)
- Ultralytics — **YOLO26**: NMS-free end-to-end real-time object detection.
- Liao et al. (2019); Martinelli et al. (2023) — rolling-drum digit resolution via spatial clustering and
  confidence arbitration.
- Rodriguez et al. (2014) — dual-range HSV red-hue thresholding.
- Alfraheed (2024) — CIELAB `a*` opponent-chromaticity invariance under lighting casts.
- Nguyen Van et al. (2025); Syahfahlevi et al. (2026) — colour-aware m³ / litre separation.

Inspired by the open-source project
[Andrii-Radyhin/OCR-Water-Meter](https://github.com/Andrii-Radyhin/OCR-Water-Meter).

---

## License

This repository does not currently include a `LICENSE` file, which means **all rights are reserved by
default**. If you intend to use, modify, or redistribute this code — or to accept external contributions —
add an explicit license (MIT and Apache-2.0 are the common choices for projects like this). Until then, please
open an issue to discuss intended use.
