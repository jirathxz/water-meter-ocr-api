# Water Meter OCR Service (SigLIP 2 + YOLO26)

High-performance, two-stage computer vision OCR API for reading mechanical water meters. Inspired by the open-source project [Andrii-Radyhin/OCR-Water-Meter](https://github.com/Andrii-Radyhin/OCR-Water-Meter) and grounded in peer-reviewed research (IEEE Access, Sensors MDPI, Measurement Elsevier, Google Research SigLIP 2).

For complete academic bibliography and journal quality checks, see [apa7.md](apa7.md).

---

## 🏛️ Two-Stage Architecture

1. **Stage 1 — Quality Gatekeeper & ROI Grounding (SigLIP 2):**
   - Uses Google SigLIP 2 (`google/siglip2-base-patch16-224` or NaFlex) zero-shot vision-language embeddings to verify that the uploaded image contains a readable water meter.
   - Automatically filters out blank, severely blurred, or non-meter images before expensive OCR processing.
   - Computes region-of-interest (ROI) bounding box coordinates around the numerical counter drum.

2. **Stage 2 — Analog Digit Detection & Sequence Solver (YOLO26):**
   - Employs Ultralytics YOLO26 NMS-free real-time object detection on the cropped counter window.
   - Detects numeric digits (`0–9`) and distinguishes between black integer dials ($m^3$) and red decimal dials (liters).
   - Solves the **mechanical rolling half-digit problem** (where digit wheels sit mid-transition between two numbers) using horizontal spatial clustering and vertical confidence arbitration.
   - Assembles the extracted reading string and floating-point value.

---

## 🚀 Quickstart with `uv`

### 1. Installation

Ensure Python 3.11+ and `uv` are installed. Clone the repository and sync dependencies:

```bash
uv sync
```

### 2. Running Tests

Run the complete test suite (20 unit & end-to-end integration tests):

```bash
uv run pytest tests/ -v
```

### 3. Starting the API Server

#### Windows (All-in-One)

ดับเบิลคลิกไฟล์ `run.bat` หรือพิมพ์ `run.bat` ใน Terminal โดยระบบจะมีเมนูให้เลือก:

- **[1] Flask Web UI + API (Default):** รันหน้าเว็บทดสอบ White Theme และ API บนพอร์ต 5000 (`http://localhost:5000`)
- **[2] FastAPI Service:** รัน FastAPI Asynchronous Service พร้อม Swagger Docs บนพอร์ต 8000 (`http://localhost:8000/docs`)
- **[3] Run Both Services:** รันทั้ง 2 บริการพร้อมกัน (5000 & 8000)
- **[4] Run Automated Tests:** รันชุดทดสอบ pytest ทั้งหมด

#### Manual Command Line




Start the FastAPI server on port 8000:

```bash
uv run uvicorn src.water_meter_ocr.api_fastapi:app --host 0.0.0.0 --port 8000 --reload
```

- Interactive OpenAPI Swagger UI: `http://localhost:8000/docs`
- Alternative ReDoc documentation: `http://localhost:8000/redoc`

#### Flask (Compatibility Adapter)

Start the Flask server on port 5000:

```bash
uv run python -m src.water_meter_ocr.api_flask
```

---

## 📡 API Usage Examples

### Health Check

```bash
curl -X GET http://localhost:8000/health
```

**Response:**
```json
{
  "status": "ok",
  "app": "Water Meter OCR Service",
  "dummy_mode": false
}
```

### Multipart File Upload (`POST /api/v1/ocr/water-meter`)

```bash
curl -X POST "http://localhost:8000/api/v1/ocr/water-meter" \
     -H "accept: application/json" \
     -H "Content-Type: multipart/form-data" \
     -F "file=@/path/to/water_meter.jpg;type=image/jpeg"
```

**Example Successful Response:**
```json
{
  "success": true,
  "data": {
    "raw_reading": "00142.85",
    "numeric_value": 142.85,
    "confidence": 0.9450,
    "digits": [
      {
        "digit": "0",
        "confidence": 0.97,
        "bbox": [85, 125, 110, 175],
        "is_decimal": false,
        "is_half_digit": false
      },
      {
        "digit": "1",
        "confidence": 0.98,
        "bbox": [145, 125, 170, 175],
        "is_decimal": false,
        "is_half_digit": false
      },
      {
        "digit": "4",
        "confidence": 0.95,
        "bbox": [175, 125, 200, 175],
        "is_decimal": false,
        "is_half_digit": false
      },
      {
        "digit": "2",
        "confidence": 0.92,
        "bbox": [205, 125, 230, 175],
        "is_decimal": false,
        "is_half_digit": false
      },
      {
        "digit": "8",
        "confidence": 0.91,
        "bbox": [245, 125, 270, 175],
        "is_decimal": true,
        "is_half_digit": false
      },
      {
        "digit": "5",
        "confidence": 0.89,
        "bbox": [275, 125, 300, 175],
        "is_decimal": true,
        "is_half_digit": false
      }
    ],
    "latency_ms": 38.40
  },
  "error": null
}
```

### Rejection on Unreadable / Non-Meter Image

```json
{
  "success": false,
  "data": null,
  "error": "Stage 1 Verification Failed: Invalid or blank image detected (insufficient visual contrast) (score: 0.01)"
}
```

---

## ⚙️ Configuration

Environment variables can be configured directly or via a `.env` file with prefix `OCR_`:

| Variable | Default | Description |
|---|---|---|
| `OCR_SIGLIP_MODEL_ID` | `google/siglip2-base-patch16-224` | Hugging Face model repository for SigLIP 2 |
| `OCR_MIN_METER_PROBABILITY` | `0.50` | Minimum probability required to pass Stage 1 |
| `OCR_YOLO_MODEL_PATH` | `models/yolo26_water_meter_digits.pt` | Path to YOLO26 model weights file |
| `OCR_DIGIT_CONFIDENCE_THRESHOLD` | `0.45` | Bounding box detection threshold for digits |
| `OCR_IOU_THRESHOLD` | `0.50` | IoU threshold for overlapping digit boxes |
| `OCR_MAX_UPLOAD_SIZE_MB` | `15` | Maximum upload file size in megabytes |
