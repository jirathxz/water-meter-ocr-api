"""Deploy the Water Meter OCR FastAPI service on Modal.com.

Deploy:
    uv run modal deploy modal_api.py
"""

import os
import modal

GPU_TYPE = os.environ.get("MODAL_OCR_GPU", "T4")

app = modal.App("water-meter-ocr-api")

hf_cache = modal.Volume.from_name("water-meter-ocr-hf-cache", create_if_missing=True)
data_vol = modal.Volume.from_name("water-meter-ocr-data", create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("libglib2.0-0", "libgl1")
    .pip_install(
        "fastapi>=0.110.0",
        "uvicorn>=0.28.0",
        "python-multipart>=0.0.9",
        "httpx>=0.27.0",
        "pydantic>=2.7.0",
        "pydantic-settings>=2.2.0",
        "flask>=3.0.0",
        "torch",
        "torchvision",
        "ultralytics",
        "opencv-python-headless",
        "numpy",
        "pillow",
        "transformers",
    )
    .env(
        {
            "PYTHONPATH": "/root/project/src",
            "YOLO_CONFIG_DIR": "/tmp/ultralytics",
            "HF_HOME": "/root/.cache/huggingface",
            "MPLCONFIGDIR": "/tmp/mpl",
            "OPENBLAS_NUM_THREADS": "1",
            "OCR_YOLO_MODEL_PATH": "/root/weights/Digit-Analog.pt",
            "OCR_TELEMETRY_DB_PATH": "/root/data/telemetry.sqlite3",
            "OCR_TELEMETRY_ENV": "prod",
        }
    )
    .add_local_dir("src/water_meter_ocr", remote_path="/root/project/src/water_meter_ocr")
    .add_local_file("weights/Digit-Analog.pt", remote_path="/root/weights/Digit-Analog.pt")
    .add_local_dir("dataset/modal_bundle", remote_path="/root/project/dataset")
)


@app.function(
    image=image,
    gpu=GPU_TYPE,
    scaledown_window=300,
    timeout=300,
    volumes={
        "/root/.cache/huggingface": hf_cache,
        "/root/data": data_vol,
    },
)
@modal.asgi_app()
def fastapi_app():
    import os
    from fastapi.middleware.cors import CORSMiddleware
    from water_meter_ocr.api_fastapi import create_app

    os.chdir("/root/project")
    web = create_app()
    web.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return web
