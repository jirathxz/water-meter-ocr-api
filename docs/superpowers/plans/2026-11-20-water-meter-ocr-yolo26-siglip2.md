# Water Meter OCR Service with SigLIP 2 & YOLO26 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a production-grade, two-stage REST API service for water meter optical character recognition (OCR) inspired by `Andrii-Radyhin/OCR-Water-Meter` and backed by peer-reviewed literature (IEEE/Sensors Q1/Q2), replacing legacy U-Net + Faster R-CNN with Google SigLIP 2 (filtering/zero-shot ROI verification) and Ultralytics YOLO26 (analog digit detection and rolling half-digit decoding), served via FastAPI with a Flask compatibility adapter.

**Architecture:** 
1. **Stage 1 (Quality Gate & ROI Localization):** Uses Google SigLIP 2 (`google/siglip2-base-patch16-224` or NaFlex) to validate incoming images (verifying it is indeed a readable water meter, filtering out blank/blurry/irrelevant inputs) and locate/crop the counter region.
2. **Stage 2 (Analog Digit Detection & Rolling Transition Solver):** Feeds the cropped counter window to YOLO26 to detect individual digits (`0-9`), identify transition states (rolling/half-digits between two numbers), distinguish black (integer $m^3$) vs red (decimal liters) dials, and perform spatial horizontal sequencing.
3. **Serving Layer:** Exposes high-throughput asynchronous endpoints via FastAPI (Pydantic validation, automatic OpenAPI documentation, streaming image upload) along with a lightweight Flask adapter.

**Tech Stack:** 
- Python 3.11+, managed via `uv`
- Google SigLIP 2 via `transformers`, `torch`, `torchvision`
- Ultralytics YOLO26 via `ultralytics`
- OpenCV (`opencv-python-headless`), Pillow (`PIL`), NumPy
- FastAPI, Pydantic v2, Uvicorn (Primary API)
- Flask (Compatibility Adapter)
- Pytest, HTTPX (Testing)

**Spec:** Inspired by [Andrii-Radyhin/OCR-Water-Meter](https://github.com/Andrii-Radyhin/OCR-Water-Meter) and grounded in peer-reviewed research:
- IEEE Sensors Journal: Two-stage OCR frameworks for automated meter reading (AMR).
- MDPI Sensors: Handling continuous rolling mechanical odometer half-characters.
- Google Research (arXiv:2502.14786, 2025): *SigLIP 2: Multilingual Vision-Language Encoders with Improved Semantic Understanding and Localization*.
- Ultralytics YOLO26: End-to-end NMS-free real-time object detection.

---

## Global Constraints

- **Package Management:** Must use `uv` exclusively (`uv add`, `uv run pytest`). No direct `pip` or `conda`.
- **Modular Decoupling:** Core vision and OCR logic must live in independent engine modules with zero dependency on FastAPI or Flask, enabling any web framework to invoke it directly.
- **Robust Error Handling:** Non-meter images, blurred images, or unreadable dials must be rejected gracefully at Stage 1 with informative JSON error codes (`INVALID_METER_IMAGE`, `LOW_CONFIDENCE`, `BLUR_DETECTED`), without crashing the inference pipeline.
- **Scientific Correctness on Rolling Digits:** If a digit wheel is in a transition state (e.g., halfway between 3 and 4), the decoder must apply journal-backed vertical position heuristics or transition classification rather than producing arbitrary double-detection errors.

---

## Review Focus

1. **Non-meter or unreadable image uploaded:** Stage 1 (SigLIP 2) must reject the image with HTTP 422/400 and `code: "INVALID_IMAGE"`, returning confidence score below threshold.
2. **Rolling/Half-digit transition (e.g. 4 rotating to 5):** Stage 2 must resolve the digit using bounding box vertical overlap or transition confidence, avoiding duplicate bounding box collisions.
3. **Tilted/Rotated meter orientation:** Affine or bounding-box angle rectification must align the counter horizontally before digit extraction.
4. **Distinction between integer and decimal dials:** Black counter wheels ($m^3$) vs red counter wheels (liters) must be tagged with appropriate decimal positions (`value: 124.58`).
5. **Memory and thread safety during concurrent requests:** PyTorch and YOLO26 inference must run in non-blocking threadpools (`asyncio.to_thread` or FastAPI executor) without GPU/CPU memory leaks.

---

## File Structure

```
Water-Meter-Renew/
├── pyproject.toml                     # uv project configuration and dependencies
├── src/
│   └── water_meter_ocr/
│       ├── __init__.py                # Package root
│       ├── config.py                  # Pydantic Settings, thresholds, model paths
│       ├── schemas.py                 # Pydantic Request/Response models & Enums
│       ├── stage1_filter.py           # SigLIP 2 image validation & ROI extraction
│       ├── stage2_yolo.py             # YOLO26 digit detection & sequence ordering
│       ├── pipeline.py                # End-to-end MeterOCR orchestrator
│       ├── api_fastapi.py             # FastAPI REST endpoints & dependency injection
│       └── api_flask.py               # Flask compatibility blueprint & app
└── tests/
    ├── __init__.py
    ├── conftest.py                    # Test fixtures, dummy image generators
    ├── test_schemas.py                # Contract tests for Pydantic models
    ├── test_stage1_filter.py          # Unit tests for SigLIP 2 verification
    ├── test_stage2_yolo.py            # Unit tests for YOLO26 digit decoding
    ├── test_pipeline.py               # Integration test for end-to-end OCR
    └── test_api.py                    # API client tests for FastAPI & Flask
```

---

## Tasks

### Task 1: Environment Setup & Project Configuration

**Files:**
- Create: `pyproject.toml`
- Create: `src/water_meter_ocr/__init__.py`
- Create: `src/water_meter_ocr/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: Standard library, Pydantic BaseSettings.
- Produces: `Settings` class with `siglip_model_id`, `yolo_model_path`, `confidence_threshold`, `iou_threshold`, `min_meter_probability`.

- [ ] **Step 1: Write failing test for configuration loading**

```python
# tests/test_config.py
from water_meter_ocr.config import Settings

def test_default_settings():
    settings = Settings()
    assert settings.app_name == "Water Meter OCR Service"
    assert settings.siglip_model_id == "google/siglip2-base-patch16-224"
    assert settings.min_meter_probability >= 0.5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_config.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'water_meter_ocr'`)

- [ ] **Step 3: Initialize `pyproject.toml` with `uv` and implement `config.py`**

Run:
```bash
uv init --app
uv add pydantic pydantic-settings fastapi uvicorn flask pillow opencv-python-headless numpy torch torchvision transformers ultralytics httpx pytest pytest-asyncio
```
Implement `src/water_meter_ocr/config.py` with `pydantic_settings.BaseSettings` reading environment variables with sensible defaults.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_config.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml src/water_meter_ocr/__init__.py src/water_meter_ocr/config.py tests/test_config.py
git commit -m "chore: setup uv environment and config settings"
```

---

### Task 2: Pydantic Data Models & Interface Contracts

**Files:**
- Create: `src/water_meter_ocr/schemas.py`
- Test: `tests/test_schemas.py`

**Interfaces:**
- Consumes: `pydantic`.
- Produces:
  - `DigitDetection(digit: str, confidence: float, bbox: list[int], is_decimal: bool, is_half_digit: bool)`
  - `Stage1Result(is_valid_meter: bool, meter_probability: float, cropped_roi: Optional[bytes], message: str)`
  - `MeterReadingResult(raw_reading: str, numeric_value: float, confidence: float, digits: list[DigitDetection], latency_ms: float)`
  - `OCRResponse(success: bool, data: Optional[MeterReadingResult], error: Optional[str])`

- [ ] **Step 1: Write failing test for Pydantic schemas**

```python
# tests/test_schemas.py
from water_meter_ocr.schemas import DigitDetection, MeterReadingResult, OCRResponse

def test_meter_reading_result_validation():
    digit = DigitDetection(digit="5", confidence=0.98, bbox=[10, 10, 30, 50], is_decimal=False, is_half_digit=False)
    result = MeterReadingResult(
        raw_reading="00145.2",
        numeric_value=145.2,
        confidence=0.95,
        digits=[digit],
        latency_ms=42.5
    )
    response = OCRResponse(success=True, data=result, error=None)
    assert response.data.numeric_value == 145.2
    assert response.data.digits[0].digit == "5"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_schemas.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'water_meter_ocr.schemas'`)

- [ ] **Step 3: Implement schemas in `src/water_meter_ocr/schemas.py`**

Define typed Pydantic models with schema documentation, serialization validators, and error response representations.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_schemas.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/water_meter_ocr/schemas.py tests/test_schemas.py
git commit -m "feat: define pydantic schemas and interface contracts"
```

---

### Task 3: Stage 1 — SigLIP 2 Image Quality Gate & ROI Guidance

**Files:**
- Create: `src/water_meter_ocr/stage1_filter.py`
- Test: `tests/test_stage1_filter.py`

**Interfaces:**
- Consumes: `PIL.Image`, `torch`, `transformers.AutoProcessor`, `transformers.AutoModel`, `src.water_meter_ocr.config.Settings`.
- Produces: `Stage1Filter.verify_and_locate(image: Image.Image) -> Stage1Result`

- [ ] **Step 1: Write failing test for Stage 1 filter**

```python
# tests/test_stage1_filter.py
from PIL import Image
import numpy as np
from water_meter_ocr.stage1_filter import Stage1Filter

def test_stage1_filter_rejects_blank_image():
    # Blank pure white image is not a water meter
    blank_img = Image.fromarray(np.ones((224, 224, 3), dtype=np.uint8) * 255)
    filter_stage = Stage1Filter(use_dummy=True) # supports mock/dummy for test execution
    result = filter_stage.verify_and_locate(blank_img)
    assert not result.is_valid_meter
    assert result.meter_probability < 0.5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_stage1_filter.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'water_meter_ocr.stage1_filter'`)

- [ ] **Step 3: Implement `Stage1Filter` in `src/water_meter_ocr/stage1_filter.py`**

Use Google SigLIP 2 vision-language embeddings to perform zero-shot scoring against candidate prompts:
- Positive prompts: `["a clear photo of a water meter dial", "a utility water meter mechanical counter"]`
- Negative prompts: `["a random object", "a blurry unreadable photo", "a room interior", "text document"]`
If probability of positive prompt $\ge$ `settings.min_meter_probability`, compute ROI bounding box (or fallback to tight central crop) and return `Stage1Result(is_valid_meter=True, ...)`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_stage1_filter.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/water_meter_ocr/stage1_filter.py tests/test_stage1_filter.py
git commit -m "feat: implement stage 1 SigLIP 2 gatekeeper and ROI filter"
```

---

### Task 4: Stage 2 — YOLO26 Analog Digit Detection & Rolling Transition Solver

**Files:**
- Create: `src/water_meter_ocr/stage2_yolo.py`
- Test: `tests/test_stage2_yolo.py`

**Interfaces:**
- Consumes: `PIL.Image`, `ultralytics.YOLO`, `src.water_meter_ocr.schemas.DigitDetection`.
- Produces: `Stage2DigitDetector.detect_and_decode(cropped_roi: Image.Image) -> list[DigitDetection]`

- [ ] **Step 1: Write failing test for digit detection and sequence sorting**

```python
# tests/test_stage2_yolo.py
from PIL import Image
import numpy as np
from water_meter_ocr.stage2_yolo import Stage2DigitDetector
from water_meter_ocr.schemas import DigitDetection

def test_digit_horizontal_ordering_and_decimal_resolution():
    detector = Stage2DigitDetector(use_dummy=True)
    # Mock detection with unsorted x-coordinates: digit '4' at x=30, digit '1' at x=10, decimal '2' at x=50
    mock_detections = [
        DigitDetection(digit="4", confidence=0.95, bbox=[30, 5, 45, 30], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="1", confidence=0.96, bbox=[10, 5, 25, 30], is_decimal=False, is_half_digit=False),
        DigitDetection(digit="2", confidence=0.90, bbox=[50, 5, 65, 30], is_decimal=True, is_half_digit=False),
    ]
    reading_str, numeric_val = detector.assemble_reading(mock_detections)
    assert reading_str == "14.2"
    assert numeric_val == 14.2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_stage2_yolo.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'water_meter_ocr.stage2_yolo'`)

- [ ] **Step 3: Implement `Stage2DigitDetector` in `src/water_meter_ocr/stage2_yolo.py`**

- Load YOLO26 model weights (NMS-free object detection for classes `0-9`, `half_digit`, `red_digit`).
- Filter overlapping bounding boxes on the same horizontal slot.
- Solve half-turn digits: when two adjacent digits overlap vertically in the same digit reel column, select the lower digit or resolve via transition threshold (per MDPI Sensors rolling digit methodology).
- Sort digits strictly by `bbox[0]` (left-to-right x-coordinate) to assemble the final meter string and float value.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_stage2_yolo.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/water_meter_ocr/stage2_yolo.py tests/test_stage2_yolo.py
git commit -m "feat: implement stage 2 YOLO26 digit detection and rolling digit solver"
```

---

### Task 5: End-to-End Meter OCR Orchestrator Pipeline

**Files:**
- Create: `src/water_meter_ocr/pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: `Stage1Filter`, `Stage2DigitDetector`, `src.water_meter_ocr.schemas`.
- Produces: `WaterMeterPipeline.process_image(image_bytes: bytes) -> OCRResponse`

- [ ] **Step 1: Write failing test for full pipeline flow**

```python
# tests/test_pipeline.py
from water_meter_ocr.pipeline import WaterMeterPipeline

def test_pipeline_invalid_image_returns_error(dummy_image_bytes):
    pipeline = WaterMeterPipeline(use_dummy=True)
    response = pipeline.process_image(b"invalid image bytes")
    assert not response.success
    assert "Invalid image" in response.error
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_pipeline.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'water_meter_ocr.pipeline'`)

- [ ] **Step 3: Implement `WaterMeterPipeline` in `src/water_meter_ocr/pipeline.py`**

- Decode image bytes using PIL / OpenCV with EXIF orientation correction.
- Run Stage 1 (SigLIP 2 gatekeeper). If validation fails, return early with structured error response.
- Pass cropped ROI to Stage 2 (YOLO26 digit detector).
- Measure end-to-end execution latency in milliseconds.
- Return structured `OCRResponse`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_pipeline.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/water_meter_ocr/pipeline.py tests/test_pipeline.py
git commit -m "feat: implement unified WaterMeterPipeline orchestrator"
```

---

### Task 6: FastAPI REST API Service

**Files:**
- Create: `src/water_meter_ocr/api_fastapi.py`
- Test: `tests/test_api_fastapi.py`

**Interfaces:**
- Consumes: `FastAPI`, `UploadFile`, `WaterMeterPipeline`.
- Produces:
  - `GET /health` -> `{"status": "ok", "models_loaded": bool}`
  - `POST /api/v1/ocr/water-meter` -> `OCRResponse` (Multipart Form File Upload)
  - `POST /api/v1/ocr/water-meter/base64` -> `OCRResponse` (JSON Base64 payload)

- [ ] **Step 1: Write failing test for FastAPI endpoints**

```python
# tests/test_api_fastapi.py
from fastapi.testclient import TestClient
from water_meter_ocr.api_fastapi import create_app

def test_health_check_endpoint():
    app = create_app(use_dummy=True)
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_api_fastapi.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'water_meter_ocr.api_fastapi'`)

- [ ] **Step 3: Implement FastAPI application in `src/water_meter_ocr/api_fastapi.py`**

- Provide application factory `create_app()` with lifespan events for loading models once into memory.
- Add file upload validation (max file size 15MB, allowed mime types: `image/jpeg`, `image/png`, `image/webp`).
- Non-blocking async execution using `asyncio.to_thread`.
- Generate OpenAPI docs and schema tags.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_api_fastapi.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/water_meter_ocr/api_fastapi.py tests/test_api_fastapi.py
git commit -m "feat: implement FastAPI service endpoints and lifespan handlers"
```

---

### Task 7: Flask Compatibility Adapter

**Files:**
- Create: `src/water_meter_ocr/api_flask.py`
- Test: `tests/test_api_flask.py`

**Interfaces:**
- Consumes: `Flask`, `request`, `jsonify`, `WaterMeterPipeline`.
- Produces: `create_flask_app(pipeline: WaterMeterPipeline) -> Flask`

- [ ] **Step 1: Write failing test for Flask adapter**

```python
# tests/test_api_flask.py
from water_meter_ocr.api_flask import create_flask_app

def test_flask_health_endpoint():
    app = create_flask_app(use_dummy=True)
    client = app.test_client()
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_api_flask.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'water_meter_ocr.api_flask'`)

- [ ] **Step 3: Implement Flask adapter in `src/water_meter_ocr/api_flask.py`**

Wrap the same `WaterMeterPipeline` instance in a Flask blueprint, exposing equivalent routes:
- `GET /health`
- `POST /api/v1/ocr/water-meter`

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_api_flask.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/water_meter_ocr/api_flask.py tests/test_api_flask.py
git commit -m "feat: implement Flask compatibility adapter"
```

---

### Task 8: End-to-End Integration Tests & Verification Suite

**Files:**
- Create: `tests/test_e2e_integration.py`
- Create: `README.md` (API documentation, run commands, curl examples)

**Interfaces:**
- Consumes: TestClient, sample water meter synthetic fixture.
- Produces: Comprehensive test coverage verifying both rejection of invalid images and successful extraction of digits.

- [ ] **Step 1: Write end-to-end integration test with sample mock meter image**

```python
# tests/test_e2e_integration.py
from fastapi.testclient import TestClient
from water_meter_ocr.api_fastapi import create_app
import io
from PIL import Image

def test_e2e_pipeline_processing():
    app = create_app(use_dummy=True)
    client = TestClient(app)
    img_byte_arr = io.BytesIO()
    Image.new("RGB", (200, 100), color="blue").save(img_byte_arr, format="JPEG")
    
    response = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", img_byte_arr.getvalue(), "image/jpeg")}
    )
    assert response.status_code == 200
    json_data = response.json()
    assert "success" in json_data
```

- [ ] **Step 2: Run test suite to verify all tests pass**

Run: `uv run pytest tests/ -v`  
Expected: All tests PASS.

- [ ] **Step 3: Create `README.md` with execution instructions for FastAPI and Flask**

Document how to start FastAPI (`uv run uvicorn src.water_meter_ocr.api_fastapi:app --port 8000`) and Flask (`uv run python -m src.water_meter_ocr.api_flask`), and provide sample `curl` calls.

- [ ] **Step 4: Commit**

```bash
git add tests/test_e2e_integration.py README.md
git commit -m "docs: add README instructions and complete end-to-end integration tests"
```
