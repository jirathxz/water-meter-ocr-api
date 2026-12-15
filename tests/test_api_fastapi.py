import io
import base64
from PIL import Image
import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient
from water_meter_ocr.api_fastapi import create_app


def test_module_level_app_is_not_built_at_import_time():
    """Importing the module must not load models.

    The module-level ASGI app used to be created eagerly, so importing it loaded the
    SigLIP 2 weights. This guards that regression.
    """
    import water_meter_ocr.api_fastapi as module

    assert not isinstance(module.app, FastAPI)


def test_create_app_still_returns_a_fastapi_app():
    assert isinstance(create_app(use_dummy=True), FastAPI)


def test_health_check_endpoint():
    app = create_app(use_dummy=True)
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "app" in data


def test_ocr_multipart_upload_endpoint():
    app = create_app(use_dummy=True)
    client = TestClient(app)
    
    # Generate test image
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    
    response = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", buf.getvalue(), "image/jpeg")},
    )
    assert response.status_code == 200
    json_data = response.json()
    assert json_data["success"] is True
    assert json_data["data"]["numeric_value"] > 0


def test_ocr_base64_endpoint():
    app = create_app(use_dummy=True)
    client = TestClient(app)
    
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    b64_str = base64.b64encode(buf.getvalue()).decode("utf-8")
    
    response = client.post(
        "/api/v1/ocr/water-meter/base64",
        json={"image_base64": b64_str},
    )
    assert response.status_code == 200
    json_data = response.json()
    assert json_data["success"] is True


def test_fastapi_validate_model():
    client = TestClient(create_app(use_dummy=True))
    response = client.post("/api/v1/model/validate")
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True
    assert data["dummy_mode"] is True
    assert data["stage1"]["loaded"] is True
    assert data["stage2"]["loaded"] is True
    assert isinstance(data["check_ms"], (int, float))


def test_fastapi_ocr_url_rejects_non_http_scheme():
    client = TestClient(create_app(use_dummy=True))
    response = client.post(
        "/api/v1/ocr/water-meter/url",
        json={"url": "file:///etc/passwd"},
    )
    assert response.status_code == 400


def test_fastapi_ocr_url_reads_remote_image(monkeypatch):
    client = TestClient(create_app(use_dummy=True))
    arr = np.zeros((200, 200, 3), dtype=np.uint8)
    arr[60:120, 40:160] = 200
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    class _FakeResp:
        headers = {"content-type": "image/png"}
        content = png_bytes

        def raise_for_status(self):
            return None

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url):
            return _FakeResp()

    monkeypatch.setattr("water_meter_ocr.api_fastapi.httpx.AsyncClient", _FakeClient)

    response = client.post(
        "/api/v1/ocr/water-meter/url",
        json={"url": "https://example.com/meter.png"},
    )
    assert response.status_code == 200
    assert response.json()["success"] is True


def test_fastapi_validate_benchmark_runs_on_dataset(tmp_path, monkeypatch):
    ds = tmp_path / "dataset"
    imgs = ds / "images"
    imgs.mkdir(parents=True)
    arr = np.zeros((160, 160, 3), dtype=np.uint8)
    arr[40:100, 30:130] = 200
    Image.fromarray(arr).save(imgs / "m1.jpg", format="JPEG")
    (ds / "data.csv").write_text("photo_name,value\nm1.jpg,12.345\n", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    client = TestClient(create_app(use_dummy=True))
    response = client.post(
        "/api/v1/benchmark/validate",
        json={"dataset_dir": "dataset", "sample_size": 5, "mode": "pipeline", "tolerance_m3": 0.05},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total_tested"] == 1
    assert data["total_available"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["photo_name"] == "m1.jpg"


def test_fastapi_validate_benchmark_rejects_outside_workspace():
    client = TestClient(create_app(use_dummy=True))
    response = client.post(
        "/api/v1/benchmark/validate",
        json={"dataset_dir": "../../etc"},
    )
    assert response.status_code == 400


def test_fastapi_validate_benchmark_stream_emits_checkpoints(tmp_path, monkeypatch):
    import json

    ds = tmp_path / "dataset"
    imgs = ds / "images"
    imgs.mkdir(parents=True)
    arr = np.zeros((160, 160, 3), dtype=np.uint8)
    arr[40:100, 30:130] = 200
    Image.fromarray(arr).save(imgs / "m1.jpg", format="JPEG")
    Image.fromarray(arr).save(imgs / "m2.jpg", format="JPEG")
    (ds / "data.csv").write_text(
        "photo_name,value\nm1.jpg,12.345\nm2.jpg,67.890\n",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    client = TestClient(create_app(use_dummy=True))
    with client.stream(
        "POST",
        "/api/v1/benchmark/validate/stream",
        json={"dataset_dir": "dataset", "sample_size": 5, "mode": "pipeline", "tolerance_m3": 0.05},
    ) as response:
        assert response.status_code == 200
        events = [json.loads(line) for line in response.iter_lines() if line]

    types = [ev["type"] for ev in events]
    assert "checkpoint" in types
    assert types.count("progress") == 2
    assert types[-1] == "done"
    assert events[-1]["percent"] == 100
    assert events[-1]["result"]["total_tested"] == 2
    assert len(events[-1]["result"]["items"]) == 2
