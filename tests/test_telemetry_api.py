"""Tests for the telemetry middleware and read API.

These cover the wiring rather than the aggregation maths, which lives in
test_telemetry.py. The behaviours that matter here are: every request gets a trace
id, the pipeline's stage timings reach the store, and the dashboard's own polling
is not recorded as application traffic.
"""

import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from water_meter_ocr.api_fastapi import create_app, range_to_ms
from water_meter_ocr.telemetry import TelemetryStore


@pytest.fixture()
def app_and_store():
    store = TelemetryStore(":memory:")
    app = create_app(use_dummy=True, telemetry_store=store)
    yield app, store
    store.close()


def _meter_bytes() -> bytes:
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG")
    return buf.getvalue()


def test_range_parser_handles_units_and_falls_back(app_and_store):
    assert range_to_ms("30s") == 30_000
    assert range_to_ms("15m") == 900_000
    assert range_to_ms("1h") == 3_600_000
    assert range_to_ms("24h") == 86_400_000
    assert range_to_ms("7d") == 604_800_000
    # Anything unparseable must degrade to the hourly default, not raise.
    assert range_to_ms("nonsense") == 3_600_000
    assert range_to_ms("") == 3_600_000


def test_ocr_request_is_recorded_and_tagged_with_a_trace_id(app_and_store):
    app, store = app_and_store
    client = TestClient(app)

    response = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", _meter_bytes(), "image/jpeg")},
    )

    trace_id = response.headers.get("X-Trace-Id")
    assert trace_id, "every recorded request must carry a trace id"

    traces = client.get("/api/v1/telemetry/traces").json()
    assert traces["total"] == 1
    assert traces["items"][0]["trace_id"] == trace_id
    assert traces["items"][0]["path"] == "/api/v1/ocr/water-meter"


def test_recorded_trace_exposes_pipeline_stage_timings(app_and_store):
    app, store = app_and_store
    client = TestClient(app)

    response = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", _meter_bytes(), "image/jpeg")},
    )
    trace_id = response.headers["X-Trace-Id"]

    detail = client.get(f"/api/v1/telemetry/traces/{trace_id}").json()

    assert detail["trace_id"] == trace_id
    assert detail["success"] is True
    # Dummy mode still runs both stages, so the waterfall must not be empty.
    stage_names = [stage["name"] for stage in detail["stages"]]
    assert any("Stage 1" in name for name in stage_names)
    assert any("Stage 2" in name for name in stage_names)


def test_pipeline_rejection_is_recorded_as_unsuccessful(app_and_store):
    app, store = app_and_store
    client = TestClient(app)

    # A blank white image fails the Stage 1 quality gate.
    blank = Image.fromarray(np.ones((200, 200, 3), dtype=np.uint8) * 255)
    buf = io.BytesIO()
    blank.save(buf, format="JPEG")

    response = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("blank.jpg", buf.getvalue(), "image/jpeg")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is False

    traces = client.get("/api/v1/telemetry/traces").json()
    assert traces["items"][0]["success"] is False
    assert traces["items"][0]["status"] == 200
    assert traces["items"][0]["status_class"] == "2xx"
    assert traces["items"][0]["error_code"] == "STAGE1_VERIFICATION_FAILED"


def test_dashboard_polling_does_not_record_itself(app_and_store):
    """Otherwise the dashboard's own traffic dominates the volume it reports."""
    app, store = app_and_store
    client = TestClient(app)

    for _ in range(5):
        client.get("/api/v1/telemetry/summary")
        client.get("/api/v1/telemetry/series")

    assert store.summary(since_ms=0)["total_requests"] == 0


def test_browser_noise_is_not_recorded(app_and_store):
    """A favicon 404 is not application traffic and must not appear as an issue."""
    app, store = app_and_store
    client = TestClient(app)

    client.get("/favicon.ico")
    client.get("/robots.txt")
    client.get("/dashboard/")

    assert store.summary(since_ms=0)["total_requests"] == 0


def test_should_record_allowlist():
    from water_meter_ocr.api_fastapi import should_record

    assert should_record("/health") is True
    assert should_record("/api/v1/ocr/water-meter") is True
    assert should_record("/api/v1/telemetry/summary") is False
    assert should_record("/dashboard/") is False
    assert should_record("/favicon.ico") is False
    assert should_record("/") is False


def test_transport_errors_are_recorded_with_their_status(app_and_store):
    app, store = app_and_store
    client = TestClient(app)

    response = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("bad.txt", b"not an image", "text/plain")},
    )

    assert response.status_code == 415
    breakdown = client.get("/api/v1/telemetry/status-codes").json()
    assert breakdown["classes"]["4xx"] == 1


def test_summary_endpoint_reports_health_and_slo(app_and_store):
    app, store = app_and_store
    client = TestClient(app)

    client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", _meter_bytes(), "image/jpeg")},
    )

    summary = client.get("/api/v1/telemetry/summary").json()

    assert summary["ocr_requests"] == 1
    assert summary["server_error_rate"] == 0.0
    assert summary["slo"]["availability_observed"] == 1.0
    assert "error_budget_remaining" in summary["slo"]


def test_unknown_trace_id_returns_404(app_and_store):
    app, store = app_and_store
    client = TestClient(app)

    assert client.get("/api/v1/telemetry/traces/does-not-exist").status_code == 404


def test_endpoints_table_endpoint_returns_items(app_and_store):
    app, store = app_and_store
    client = TestClient(app)

    client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", _meter_bytes(), "image/jpeg")},
    )

    payload = client.get("/api/v1/telemetry/endpoints").json()

    assert any(item["path"] == "/api/v1/ocr/water-meter" for item in payload["items"])


def test_telemetry_can_be_disabled(monkeypatch):
    from water_meter_ocr.config import Settings

    settings = Settings(telemetry_enabled=False)
    app = create_app(use_dummy=True, settings=settings)
    client = TestClient(app)

    assert app.state.telemetry is None
    assert client.get("/api/v1/telemetry/summary").status_code == 503
    # Requests still work with telemetry off.
    assert client.get("/health").status_code == 200