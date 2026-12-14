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
                        │     └ internally: IoM slot clustering,      │
                        │       rolling half-digit resolution,        │
                        │       m³ / litre colour split               │
                        │  2. estimate in-plane tilt; if significant, │
                        │     deskew the ROI and re-detect, keeping   │
                        │     the stronger of the two passes          │
                        │  3. orientation + reading assembly          │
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
or outdoor object"*).

The accept/reject rule is a **relative margin** — the image must look more like a meter than like junk:

```
margin = max(positive-prompt logits) - max(negative-prompt logits)     accept if margin >= 6.0
```

This replaced an absolute threshold of 0.50 on a single prompt's sigmoid, which was poorly calibrated: SigLIP's
`logits_per_image` carry a learned scale *and* a learned bias, so the sigmoid of one prompt pair is not a
well-behaved decision variable. On repeated held-out splits the margin rule raised recall from **0.790 to
0.986** while specificity also improved, 0.922 → 0.959. Set `OCR_SIGLIP_DECISION=absolute` to restore the old
behaviour; details and reproductions are in [Stage 1 gate calibration](#stage-1-gate-calibration).

Three cheap checks run **before** the transformer, so obviously unusable images never reach the model:

| Check | Threshold | Catches |
|---|---|---|
| Minimum resolution | `32 x 32 px` | Thumbnails, corrupt crops |
| Grayscale variance | `>= 10.0` | Blank / flat images |
| Laplacian variance | `>= 0.5` | Severe motion blur, defocus |

The stage **fails closed**: any unexpected inference error returns `is_valid_meter=False` rather than letting an
unverified image through to the detector.

The encoder is placed on the GPU when one is available (`OCR_SIGLIP_DEVICE`, default `auto`). That is worth
stating explicitly because it was originally missing, which left Stage 1 running on the CPU even on GPU hosts
and made it the slowest part of the pipeline — see the
[GPU benchmark](#gpu-benchmark-on-modal-tesla-t4).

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

#### In-plane rotation correction

Slot clustering assumes the digit row is aligned with an image axis, so even a few degrees of tilt merges or
duplicates reel slots and changes the digit count. Before a reading is accepted, the pipeline estimates the
counter's in-plane tilt, deskews it, and re-runs detection:

1. **Detect** on the ROI as usual.
2. **Estimate the tilt.** If three or more digit boxes were found, a line is fitted through their centres and
   the levelling angle is derived from its slope. Otherwise the estimator falls back to a projection-profile
   search, which needs no detections at all, and an optional template-matching path is used when
   `OCR_ROTATION_TEMPLATE_PATH` is set.
3. **Deskew and re-detect** only when the correction exceeds `OCR_ROTATION_MIN_ANGLE`, so level images are
   never resampled. Of the two passes, the one with **more digits** wins; on a tie, the **higher mean
   confidence** wins; on a further tie, the first pass is kept. The applied angle and method are reported in
   every successful response as `rotation_angle` and `rotation_method`.

The angle convention is fixed: `rotation_angle` is the **correction** applied, positive counter-clockwise. The
technique is adapted from Alves et al. (2026), with two deliberate changes described in
[Algorithm Notes](#rotation-estimation).

---

## Tech Stack

| Layer | Technology | Role |
|---|---|---|
| Stage 1 model | SigLIP 2 (`transformers`, `torch`) | Zero-shot meter verification |
| Stage 2 model | YOLO26 (`ultralytics`) | NMS-free digit detection |
| Colour analysis | OpenCV, NumPy | HSV + CIELAB segmentation, rotation estimation, deskew |
| Image I/O | Pillow | Decode, EXIF auto-orient |
| Async API | FastAPI + Uvicorn | Inference offloaded via `asyncio.to_thread` |
| Web UI / adapter | Flask + Jinja2 | Test bench at `/` |
| Contracts | Pydantic v2 | Request/response schemas |
| Packaging | `uv`, Hatchling | Locked, reproducible installs |
| Tests | pytest, pytest-asyncio | 61 unit + integration tests |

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
│   ├── rotation.py            # In-plane tilt estimation + deskew
│   ├── pipeline.py            # WaterMeterPipeline — orchestration + error mapping
│   ├── api_fastapi.py         # FastAPI app factory (multipart + base64 endpoints)
│   ├── api_flask.py           # Flask app factory (web UI + API)
│   └── templates/index.html   # White-theme web test bench
├── tests/                     # 10 test modules, 48 tests
├── docs/superpowers/plans/    # Design & implementation plan
├── docs/superpowers/specs/    # Design documents
├── weights/                   # Model weights (gitignored)
├── dataset/                   # Benchmark images + labels (gitignored)
├── validate_dataset.py        # Benchmark harness → validation_report.json
├── validate_rotation.py       # Rotation ablation harness → rotation_ablation_report.json
├── prepare_stage1_negatives.py    # Builds the Stage 1 negative set
├── analyze_stage1_gate.py     # Descriptive sweep of candidate gate rules
├── validate_stage1_gate.py    # Held-out selection of the gate rule
├── stage1_gate_logits.json    # Raw SigLIP logits behind that decision (evidence)
├── stage1_gate_report.json    # Descriptive gate analysis
├── stage1_gate_validation.json    # Held-out gate validation
├── modal_app.py               # GPU benchmark on Modal (speed + accuracy)
├── modal_benchmark_report.json    # Last recorded Modal benchmark
├── validation_report.json     # Last recorded benchmark results
├── rotation_ablation_report.json  # Last recorded rotation ablation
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

## Observability Dashboard

A React dashboard reads the telemetry this API records, served by the same FastAPI process at
**`/dashboard/`** — there is no second service to run.

![Observability dashboard](docs/dashboard.png)

**Runtime needs Python only.** The built assets are committed under
`src/water_meter_ocr/static/dashboard/`, so a fresh clone serves the dashboard without Node installed.

### What it shows

| View | Contents |
|---|---|
| Overview | KPI strip (requests, 5xx rate, p95 latency, rejection rate, error budget) with prior-period deltas and sparklines; traffic and latency charts on a shared time axis; status code breakdown; recent issues; endpoint performance table |
| Endpoints | Sortable, filterable, column-toggling endpoint table |
| Traces | Paginated trace list with status and path filters, and a slide-over inspector showing a per-stage waterfall |
| Test | Upload a photo, run the real pipeline, and read back the reading, per-digit confidences, rotation and latency |
| Devices & Keys | Register edge devices, issue and rotate their API keys, and see per-device traffic and online state |

Across the app: 15m/1h/6h/24h/7d ranges, live auto-refresh at 5s/30s/60s, a `⌘K` command palette, `⌘B` to
collapse the sidebar, light and dark themes, a chart brush that filters the tables to the brushed window, and
a URL hash per view so a refresh or a shared link lands on the same screen.

### The distinction that keeps the numbers honest

This API answers **HTTP 200 with `success: false`** when it declines to read an image. That is a quality
outcome, not an outage, so the dashboard reports two separate figures:

| Metric | Scope | Counts |
|---|---|---|
| Server error rate | All recorded routes | `5xx` responses |
| Reading rejections | `/api/v1/ocr*` only | HTTP `200` with `success: false` |
| OCR latency (p50/p95/p99) | `/api/v1/ocr*` only | Successful OCR requests (chart and KPI strip) |

Only `/api/v1/ocr*` paths are in the SLO scope (`is_slo_path` allowlist), so `/health`, `/api/v1/devices`,
and dashboard polling cannot dilute OCR latency or inflate reading rejections. Route paths with identifier
segments (such as `/api/v1/devices/{id}/rotate`) are normalized to a `path_template` in SQLite so the
Endpoint Performance table stays bounded regardless of device count. KPI deltas against the previous window
avoid dividing by tiny or zero baselines: ratios report percentage-point moves (`pp`) off zero, counts below
`10` report absolute changes, and percentages are capped at `±999%`. Browser noise such as `/favicon.ico`
is not recorded.

### Edge devices and API keys

An edge device is bound 1:1 to an API key. Requests that authenticate are attributed to that device, which is
what makes the per-device traffic, rejection rate and online state possible.

```bash
# Register a device (needs the admin token). The key is printed once.
curl.exe -X POST http://localhost:8000/api/v1/devices \
  -H "X-Admin-Token: $env:OCR_ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{\"name\":\"gate-north-01\",\"location\":\"north building\"}'

# Use it
curl.exe -X POST http://localhost:8000/api/v1/ocr/water-meter \
  -H "X-API-Key: wmk_..." -F "file=@meter.jpg;type=image/jpeg"
```

Security properties, each covered by a test:

| Property | How it holds |
|---|---|
| The key is never stored | Only a SHA-256 hash is persisted; the plaintext is returned once at creation |
| Verification is not timing-leaky | Lookup by public prefix, then `hmac.compare_digest` on the hash |
| Revocation is immediate | `revoked_at_ms` is checked on every request |
| Rotation is atomic | The new key is issued and the old one revoked in one transaction |
| Management is not open | Register, rotate and delete require `X-Admin-Token`; with `OCR_ADMIN_TOKEN` unset they are refused with 403 |

The admin check runs in middleware, before FastAPI validates the request body, so an unauthenticated caller
gets 403 rather than a schema error that would tell them what a valid body looks like.

Key enforcement is opt-in via `OCR_REQUIRE_API_KEY`. The default is `false` so an existing deployment keeps
working; set it to `true` to make OCR paths reject requests without a valid key. That default is a deliberate
rollout choice, not an oversight — say so if the report describes this as an authenticated API.

### Changing the dashboard

```bash
cd dashboard
pnpm install
pnpm dev          # hot-reload UI against a running API
pnpm build        # writes src/water_meter_ocr/static/dashboard/
pnpm typecheck
```

Commit the rebuilt assets when you change the UI, or the served dashboard stays stale.

### Telemetry configuration

| Variable | Default | Description |
|---|---|---|
| `OCR_TELEMETRY_ENABLED` | `true` | Turn recording off entirely |
| `OCR_TELEMETRY_DB_PATH` | `data/telemetry.sqlite3` | SQLite file holding the request log |
| `OCR_TELEMETRY_RETENTION_DAYS` | `7` | Rows older than this are pruned |
| `OCR_TELEMETRY_ENV` | `dev` | Environment label shown in the header |
| `OCR_SLO_AVAILABILITY` | `0.99` | Availability target behind the error budget |
| `OCR_SLO_LATENCY_P95_MS` | `2000` | Latency target behind the error budget |
| `OCR_ADMIN_TOKEN` | *(unset)* | Enables device and key management; unset disables it with 403 |
| `OCR_REQUIRE_API_KEY` | `false` | When true, OCR paths reject requests without a valid key |
| `OCR_DEVICE_ONLINE_WINDOW_SECONDS` | `300` | A device counts as online if seen within this window |
| `OCR_USE_DUMMY` | `false` | Run with stub detections instead of loading models |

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
    "latency_ms": 38.4,
    "rotation_angle": -3.5,
    "rotation_method": "detections"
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
| `OCR_MIN_METER_PROBABILITY` | `0.50` | Threshold for the legacy `absolute` decision mode |
| `OCR_SIGLIP_DECISION` | `margin` | Accept/reject rule: `margin` (validated) or `absolute` (legacy) |
| `OCR_SIGLIP_MARGIN_THRESHOLD` | `6.0` | Margin required to accept, in SigLIP logit units |
| `OCR_SIGLIP_DEVICE` | `auto` | Encoder placement: `auto` (CUDA when available), `cpu`, or `cuda` |
| `OCR_YOLO_MODEL_PATH` | `weights/Digit-Analog.pt` *(if present, else `models/yolo26_water_meter_digits.pt`)* | Stage 2 weights |
| `OCR_DIGIT_CONFIDENCE_THRESHOLD` | `0.40` | Detection confidence threshold for digits |
| `OCR_IOU_THRESHOLD` | `0.50` | IoU threshold for overlapping boxes |
| `OCR_ROTATION_ENABLED` | `true` | Enable in-plane rotation correction |
| `OCR_ROTATION_METHOD` | `auto` | `auto`, `detections`, `projection`, or `template` |
| `OCR_ROTATION_MAX_ANGLE` | `15.0` | Largest correction searched, in degrees |
| `OCR_ROTATION_COARSE_STEP` | `2.0` | Coarse search step, in degrees |
| `OCR_ROTATION_FINE_STEP` | `0.5` | Fine refinement step, in degrees |
| `OCR_ROTATION_MIN_ANGLE` | `0.5` | Corrections below this are ignored (no resampling) |
| `OCR_ROTATION_TEMPLATE_PATH` | *(none)* | Optional reference template for the template-matching path |
| `OCR_ROTATION_TEMPLATE_SCALE` | `0.55` | Template shrink factor before rotation |
| `OCR_ROTATION_MAX_SIDE` | `480` | Longest side used during the projection search |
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

### Effect of rotation correction (ablation)

Measured by `validate_rotation.py` over 40 real dataset photos at three synthetic tilts (120 evaluations),
comparing the same detector with and without the rotation stage. Recorded in
[rotation_ablation_report.json](rotation_ablation_report.json).

| Tilt | Exact match | Within ±0.05 m³ | CRR |
|---|---|---|---|
| 0° | 92.5 % → 92.5 % | 95.0 % → **97.5 %** | 98.27 % → **98.70 %** |
| −8° | 85.0 % → **87.5 %** | 95.0 % → 95.0 % | 96.97 % → **97.84 %** |
| +8° | 82.5 % → **90.0 %** | 90.0 % → **95.0 %** | 94.37 % → **98.27 %** |
| **Overall** | **86.67 % → 90.00 %** | **93.33 % → 95.83 %** | **96.54 % → 98.27 %** |

**+3.33 points** exact match, **+2.50 points** within tolerance, and **+1.73 points** CRR across the sample. The
gain scales with tilt (+7.5 points exact at +8°), and at 0° the exact-match rate is **unchanged** — the
correction does not trade away the already-level case (its small close-match and CRR gains there come from
dataset photos that were themselves slightly tilted). 46 of 120 evaluations applied a correction; the remainder
were below the deadzone or the retry did not beat the first pass.

Two honest caveats: this is a 40-image sample, so treat the deltas as indicative rather than precise; and the
tilt is applied synthetically, which is cleaner than a real off-axis photograph.

**Cost.** The correction is not free. On the same ablation, median latency rises from **215.6 ms to 456.4 ms**
per image (mean 252.5 ms → 494.8 ms, p90 327.1 ms → 667.3 ms), because a corrected counter is decoded twice.
The cost is paid only when a tilt is detected and accepted; `OCR_ROTATION_ENABLED=false` restores the
single-pass behaviour. In production the rotation runs on the Stage 1 ROI crop rather than the full frame, so
the absolute overhead there is lower than these full-image figures.

Reproduce with:

```bash
uv run python validate_rotation.py --sample 40 --angles 0,-8,8
```

### GPU benchmark on Modal (Tesla T4)

Run on a Modal T4 by `modal_app.py`, over the same 100-image sample. Recorded in
[modal_benchmark_report.json](modal_benchmark_report.json).

**Speed per image:**

| Path | CPU (local) | Tesla T4 | Speedup |
|---|---|---|---|
| Stage 2 detection only | 213.9 ms | **28.7 ms** | 7.5× |
| Stage 2 + rotation | 456.4 ms | **36.1 ms** | 12.6× |
| Full pipeline (SigLIP 2 + YOLO26 + rotation) | — | **91.7 ms** | — |

**Accuracy is unchanged by the GPU.** Stage 2 on the T4 reproduced the committed CPU benchmark *exactly*: 82.0 %
exact, 91.0 % within tolerance, 94.94 % CRR. Moving to a GPU is a speed change, not an accuracy change. The
rotation stage also helps on this sample: 82.0 % → **85.0 %** exact and 91.0 % → **93.0 %** within tolerance,
with 39 of 100 images corrected.

#### The first cloud run found a real bug

The initial Modal run showed the full pipeline taking **~1 second per image** — far worse than Stage 2 alone
would suggest. Cause: `stage1_filter.py` built the SigLIP 2 model and never moved it off the CPU, so Stage 1
ran on the CPU even on a GPU host and dominated the pipeline. Device placement (`OCR_SIGLIP_DEVICE`) fixed it;
the benchmark now runs both placements on the same T4 as a controlled A/B:

| Stage 1 encoder | Mean | Median | p95 | Success rate | Failures |
|---|---|---|---|---|---|
| CPU (before) | 891.1 ms | 902.9 ms | 933.1 ms | 73.33 % | 8 × `STAGE1_VERIFICATION_FAILED` |
| CUDA (after) | **91.7 ms** | **103.8 ms** | **112.4 ms** | 73.33 % | 8 × `STAGE1_VERIFICATION_FAILED` |

**9.7× faster with an identical success rate and an identical failure set** — the change moves placement only,
it does not alter behaviour. (The success and failure columns are from that run, taken before the gate fix
below; the current figures are 96.67 % and 1 failure, unchanged between the two arms.)

#### The gate was the accuracy bottleneck, and it is now fixed

Every failure in the earlier full-pipeline run (8 of 30, 26.7 %) was `STAGE1_VERIFICATION_FAILED`: the SigLIP 2
gate rejected **genuine** meter photos, which Stage 2 then reads at 82 % exact match. Accuracy was being lost
at the gate, not in the detector.

Re-running the identical 30 images after adopting the margin rule:

| | before | after |
|---|---|---|
| Full-pipeline success rate | 73.33 % | **96.67 %** |
| `STAGE1_VERIFICATION_FAILED` | 8 | **1** |

Stage 2 accuracy is unchanged — it is not affected by the gate — and the CPU and GPU arms still agree exactly,
with the same success rate and the same single failure.

#### Stage 1 gate calibration

The gate's threshold had never been fitted: 0.50 was arbitrary, and there was no negative set at all, so
nothing was ever measured about what the gate rejected. `prepare_stage1_negatives.py` builds one — 100 dataset
mask silhouettes, 75 background crops taken from meter photos (real photographic content that is *not* the
counter), plus synthetic blanks, noise, gradients and defocus — for **219 negatives against 100 positives**.

`modal_app.py::collect` then scores every image against a 15-prompt bank in one forward pass, returning **raw
logits** so the decision rule can be chosen from data afterwards rather than by intuition.
`validate_stage1_gate.py` fits each candidate rule's threshold on a random half and scores the other half, 400
times, so the numbers below are what a deployment should expect rather than a best-case fit:

| rule | recall (mean / min) | specificity (mean / min) | balanced (mean / min) |
|---|---|---|---|
| **shipped before**: `max(sigmoid(pos)) >= 0.50` | 0.790 | 0.922 | 0.856 |
| `max(sigmoid(pos))`, best threshold | 0.972 / 0.800 | 0.870 / 0.764 | 0.921 / 0.850 |
| **`logit_margin` (chosen)** | **0.986 / 0.920** | **0.959 / 0.882** | **0.973 / 0.931** |

`logit_margin` also proved the most *stable* to fit: across 400 splits the fitted threshold had p10 5.75,
median 6.0, p90 6.0, whereas alternative rules wandered far more. It needs no prompt change, which is why the
shipped fix is a few lines in `stage1_filter.py` rather than a new model.

Two things this analysis deliberately does **not** claim:

1. **The negative set is a proxy.** It has no real non-meter photographs — no selfies, receipts or screenshots —
   so the measured specificity (0.959) is indicative, not conclusive. The background crops are the hardest
   negatives present, and they are what stopped an earlier, rosier reading: against an easy-only negative set,
   one rule appeared to separate the classes perfectly at 1.000/1.000. Adding 75 real photographic negatives
   erased that margin entirely and no rule separates the classes any more.
2. **The threshold is model-specific.** `6.0` is in SigLIP 2's learned logit units; changing
   `OCR_SIGLIP_MODEL_ID` requires re-running `validate_stage1_gate.py` to refit it.

Reproduce with:

```bash
uv run --with modal python -m modal run modal_app.py::main --sample 100 --pipeline-sample 30

# Collect raw gate logits for re-fitting the decision rule (~2 min on T4)
uv run --with modal python -m modal run modal_app.py::collect
```

The GPU is chosen by `$env:BENCH_GPU` (default `T4`). The app builds its own CUDA image, caches the SigLIP 2
weights in a Modal Volume, and uploads a 100-image bundle plus the detector weights. Requires a Modal account
and `modal token new`; note that GPU time is billed to that account.

---

## Testing

```bash
uv run pytest tests/ -v
```

The suite covers 61 tests across 11 modules — unit tests for the colour separator, rotation estimator, Stage 1
filter and gate rule (including device selection), Stage 2 detector, schemas, and config, plus API contract
tests for both frameworks and an end-to-end integration test. Rotation tests build synthetic tilted digit rows
and gate tests use synthetic logit vectors, so both are verified without model weights. Model-backed paths are
exercised through the injectable dummy mode, so the suite runs in CI without weights or a GPU.

The rotation feature's effect on real accuracy is measured separately by `validate_rotation.py`, which tilts
real dataset photos by a known angle and reports the before/after difference.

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

### Rotation estimation

Adapted from Alves et al. (2026), who estimate a battery's rotation by rotating a template through an angle
range and keeping the best `cv2.matchTemplate` correlation. Two things about their setting shape our design:
their target is a **circle**, which carries no intrinsic orientation cue and therefore *requires* a template;
and their reported accuracy is **77.1 % of samples within 2.5°**, worst at low angles, because the correlation
coefficients of neighbouring angles are nearly equal.

A row of meter digits *does* carry an orientation cue, so the default estimator fits a line through the
detected box centres and needs no reference asset:

```
slope m of (centre_y vs centre_x)  ->  correction = atan(m)          # horizontal counters
slope m of (centre_x vs centre_y)  ->  correction = -atan(m)         # vertical counters
```

When fewer than three boxes are found, a **projection-profile** search takes over: the ROI is binarised with
Otsu, rotated over a coarse-to-fine angle grid, and the angle whose row-projection is sharpest (largest sum of
squared adjacent differences) wins. The profile is normalised by total ink so that rotating ink out of frame
does not by itself change the score. The **template path** mirrors the paper directly and is used only when
`OCR_ROTATION_TEMPLATE_PATH` is set.

Three deliberate deviations from the paper, each recorded in the design document:

1. **Normalised correlation.** Raw `TM_CCORR` is not amplitude-normalised, and rotating a template changes how
   much of it stays in frame, so the raw score rewards angles that merely retain more pixels. We divide by the
   rotated template's L2 norm to make the angles comparable.
2. **`BORDER_REPLICATE` when deskewing**, instead of black fill, which removes the dark corner wedges the paper
   reports in its own figures.
3. **Coarse-to-fine search over ±15°** rather than a full sweep, so a search costs ~25 evaluations instead of
   61+. The paper reports up to 4.5 s per part. Our measured cost is still real, though: the correction roughly
   doubles latency, because a corrected counter is decoded twice — see the ablation below.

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
- **Rotation is corrected; perspective is not.** In-plane tilt is now estimated and removed before decoding, but
  a meter photographed at a steep *oblique* angle (keystoned) is still not rectified — that needs a homography.
- **Rotation accuracy is bounded.** The source technique reports 77.1 % of samples within 2.5° and is weakest at
  low angles where neighbouring correlation scores are nearly equal. Sub-degree precision is not claimed, and
  the estimator inherits the paper's sensitivity to scale and lighting.
- **Rotation roughly doubles latency** when it triggers, because the counter is decoded twice. It is on by
  default because it buys accuracy on tilted input; turn it off with `OCR_ROTATION_ENABLED=false` when
  throughput matters more than robustness.
- **The gate's specificity rests on proxy negatives.** The margin rule was fitted against 219 negatives built
  from dataset masks, background crops and synthetic degradations. No real non-meter photographs (selfies,
  receipts, screenshots) were available, so the measured specificity is indicative rather than conclusive, and
  the `6.0` threshold is fitted to SigLIP 2 base patch16-224 specifically.
- **Serial numbers and other printed digits** are only filtered by the outlier heuristic, not by a dedicated
  classifier.
- **Latency measured on CPU.** The 213.9 ms figure is single-image CPU inference, not a throughput benchmark.

---

## Roadmap

- [x] In-plane rotation estimation and deskew, adapted from Alves et al. (2026)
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
- **Laroca, R., Araujo, A. B., Zanlorensi, L. A., de Almeida, E. C., & Menotti, D. (2021).** Towards
  image-based automatic meter reading in unconstrained scenarios: A robust and efficient approach.
  *IEEE Access*, *9*, 67569–67584. https://doi.org/10.1109/ACCESS.2021.3077415
- **Liao, S., Zhou, P., Wang, L., & Su, S. (2019).** Reading digital numbers of water meter with deep learning
  based object detector. In *PRCV 2019*, LNCS (Vol. 11858, pp. 280–291). Springer.
  https://doi.org/10.1007/978-3-030-31726-3_24 — rolling-drum slot clustering.
- **Liang, Y., Liao, Y., Li, S., Wang, Y., & Chen, X. (2022).** Research on water meter reading recognition
  based on deep learning. *Scientific Reports*, *12*(1), Article 13248.
  https://doi.org/10.1038/s41598-022-17255-3
- **Salomon, G., Laroca, R., & Menotti, D. (2022).** Image-based automatic dial meter reading in
  unconstrained scenarios. *Measurement*, *204*, Article 112025.
  https://doi.org/10.1016/j.measurement.2022.112025
- **Martinelli, F., Mercaldo, F., & Santone, A. (2023).** Water meter reading for smart grid monitoring.
  *Sensors*, *23*(1), Article 75. https://doi.org/10.3390/s23010075
- **Tschannen, M., Zhai, X., Beyer, L., Mustafa, B., Haris, M., & Houlsby, N. (2025).** *SigLIP 2:
  Multilingual vision-language encoders with improved semantic understanding, localization, and dense
  features* (arXiv:2502.14786). https://doi.org/10.48550/arXiv.2502.14786 —
  [`google/siglip2-base-patch16-224`](https://huggingface.co/google/siglip2-base-patch16-224).
- **Alves, T. S., Costa, J. B., Dutra, Y. B., Melo, T. E., Printes, A. L., & Torné, I. G. (2026).** Robust
  battery rotation estimation for industrial robotics using OpenCV and template matching. In Y. Iano et al.
  (Eds.), *Proceedings of the 11th Brazilian Technology Symposium (BTSym'25)* (pp. 51–60). Springer Nature
  Switzerland. https://doi.org/10.1007/978-3-032-24262-4_6 — source of the rotation estimation and deskew stage.
- **Pech-Pacheco, J. L., Cristóbal, G., Chamorro-Martínez, J., & Fernández-Valdivia, J. (2000).** Diatom
  autofocusing in brightfield microscopy: A comparative study. *ICPR 2000*, *3*, 314–317.
  https://doi.org/10.1109/ICPR.2000.903548 — Laplacian variance blur gate.
- **Otsu, N. (1979).** A threshold selection method from gray-level histograms. *IEEE Transactions on
  Systems, Man, and Cybernetics*, *9*(1), 62–66. https://doi.org/10.1109/TSMC.1979.4310076
- **Rodríguez, M., Berdugo, G., Jabba, D., Calle, M., & Jimeno, M. (2014).** HD_MR: A new algorithm for
  number recognition in electrical meters. *Turkish Journal of Electrical Engineering & Computer Sciences*,
  *22*(1), 87–96. https://doi.org/10.3906/elk-1202-34 — dual-range HSV red-hue thresholding.
- **Alfraheed, M. (2024).** Computer vision-based method for digitizing the surface of the dial instrument
  and tracking the pointer's movement. *Jordan Journal of Electrical Engineering*, *10*(3), 397–414.
  https://doi.org/10.5455/jjee.204-1700170952 — CIELAB `a*` opponent-chromaticity invariance.
- **Nguyen Van, B., et al. (2025).** Water meter reading based on text recognition techniques and deep
  learning. *IEEE Access*, *13*, 41422–41434. https://doi.org/10.1109/ACCESS.2025.3547225
- **Syahfahlevi, F. A., Sudianto, S., & Sa'adah, A. (2026).** Enhancing water meter digit recognition using
  YOLO-OCR. *Engineering, Technology & Applied Science Research*, *16*(3), 34838–34846.
  https://doi.org/10.48084/etasr.17291
- **Ultralytics (2026)** — **YOLO26**: NMS-free end-to-end real-time object detection.

Inspired by the open-source project
[Andrii-Radyhin/OCR-Water-Meter](https://github.com/Andrii-Radyhin/OCR-Water-Meter).

---

## License

The source code in this repository is licensed under the **MIT License** — see [LICENSE](LICENSE) for the full
text.

**Third-party models and dependencies** retain their own upstream licenses:
- **Ultralytics (`ultralytics`) / YOLO26**: licensed under **AGPL-3.0** (unless an Ultralytics Enterprise
  license is obtained for closed-source commercial redistribution).
- **Google SigLIP 2 (`google/siglip2-base-patch16-224`)**: **Apache-2.0**.
- **FastAPI / React / Vite / Tailwind CSS**: **MIT**; **PyTorch**: **BSD-3-Clause**.
