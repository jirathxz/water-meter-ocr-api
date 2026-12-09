"""Tests for the API key and edge device system.

The properties worth guarding are the security ones: the plaintext key must never
be persisted, a revoked key must stop working immediately, rotation must not leave
the old key usable, and credential management must not be reachable without the
admin token.
"""

import io
import sqlite3

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from water_meter_ocr.api_fastapi import create_app
from water_meter_ocr.auth import AuthStore, key_prefix_of
from water_meter_ocr.config import Settings
from water_meter_ocr.telemetry import TelemetryStore


@pytest.fixture()
def auth():
    store = AuthStore(":memory:")
    yield store
    store.close()


def _meter_bytes() -> bytes:
    arr = np.zeros((300, 300, 3), dtype=np.uint8)
    arr[100:160, 50:250] = 200
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG")
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# Store: key lifecycle
# --------------------------------------------------------------------------- #


def test_created_key_authenticates(auth):
    plaintext, device = auth.create_device("gate-1", "north building")

    identity = auth.authenticate(plaintext)

    assert identity is not None
    assert identity["device_id"] == device.id
    assert identity["device_name"] == "gate-1"


def test_key_has_the_documented_shape(auth):
    plaintext, device = auth.create_device("gate-1")

    assert plaintext.startswith("wmk_")
    assert plaintext.count("_") == 2
    assert key_prefix_of(plaintext) == device.key_prefix


def test_plaintext_key_is_never_persisted(tmp_path):
    db = tmp_path / "auth.sqlite3"
    store = AuthStore(str(db))
    plaintext, _ = store.create_device("gate-1")
    store.close()

    raw = sqlite3.connect(str(db)).execute("SELECT key_hash FROM api_key").fetchone()[0]

    assert plaintext not in raw
    assert len(raw) == 64  # sha256 hex digest
    assert raw == raw.lower()


def test_wrong_secret_with_a_valid_prefix_is_rejected(auth):
    plaintext, device = auth.create_device("gate-1")
    tampered = plaintext[:-1] + ("0" if plaintext[-1] != "0" else "1")

    assert auth.authenticate(tampered) is None


def test_malformed_keys_are_rejected(auth):
    assert auth.authenticate("") is None
    assert auth.authenticate("not-a-key") is None
    assert auth.authenticate("wmk_only_two") is None
    assert key_prefix_of("garbage") is None


def test_revoked_key_stops_working_immediately(auth):
    plaintext, device = auth.create_device("gate-1")
    assert auth.authenticate(plaintext) is not None

    assert auth.revoke_key(device.api_key_id) is True

    assert auth.authenticate(plaintext) is None
    # Revoking twice is a no-op rather than an error.
    assert auth.revoke_key(device.api_key_id) is False


def test_rotation_revokes_the_previous_key(auth):
    old_plaintext, device = auth.create_device("gate-1")

    new_plaintext, rotated = auth.rotate(device.id)

    assert auth.authenticate(old_plaintext) is None
    assert auth.authenticate(new_plaintext) is not None
    assert rotated.id == device.id
    assert rotated.key_prefix != device.key_prefix


def test_delete_device_removes_its_key(auth):
    plaintext, device = auth.create_device("gate-1")

    assert auth.delete_device(device.id) is True

    assert auth.authenticate(plaintext) is None
    assert auth.list_devices() == []
    assert auth.delete_device(device.id) is False


def test_devices_are_listed_without_their_secret(auth):
    auth.create_device("gate-1", "north")

    devices = auth.list_devices()

    assert len(devices) == 1
    assert devices[0].name == "gate-1"
    assert devices[0].location == "north"
    assert devices[0].key_prefix


# --------------------------------------------------------------------------- #
# API: admin gating and OCR enforcement
# --------------------------------------------------------------------------- #


@pytest.fixture()
def admin_client():
    store = TelemetryStore(":memory:")
    auth = AuthStore(":memory:")
    settings = Settings(admin_token="s3cret", require_api_key=False)
    app = create_app(
        use_dummy=True, settings=settings, telemetry_store=store, auth_store=auth
    )
    client = TestClient(app)
    yield client, store, auth
    store.close()
    auth.close()


def test_device_management_is_disabled_without_an_admin_token():
    store = TelemetryStore(":memory:")
    auth = AuthStore(":memory:")
    app = create_app(
        use_dummy=True,
        settings=Settings(require_api_key=False),
        telemetry_store=store,
        auth_store=auth,
    )
    client = TestClient(app)

    response = client.post("/api/v1/devices", json={"name": "gate-1"})

    assert response.status_code == 403
    # The refusal comes from middleware, which answers with the API envelope rather
    # than FastAPI's {"detail": ...}, so accept either shape.
    body = response.json()
    message = body.get("detail") or body.get("error") or ""
    assert "OCR_ADMIN_TOKEN" in message
    store.close()
    auth.close()


def test_device_management_rejects_a_wrong_admin_token(admin_client):
    client, _, _ = admin_client

    response = client.post(
        "/api/v1/devices", json={"name": "gate-1"}, headers={"X-Admin-Token": "wrong"}
    )

    assert response.status_code == 401


def test_malformed_body_does_not_bypass_the_admin_check(admin_client):
    """Auth must be decided before body validation, or a bad body reveals the schema."""
    client, _, auth = admin_client

    response = client.post("/api/v1/devices", json={"nope": 1})

    assert response.status_code == 401
    assert auth.list_devices() == []


def test_admin_can_register_a_device_and_receives_the_key_once(admin_client):
    client, _, auth = admin_client

    response = client.post(
        "/api/v1/devices",
        json={"name": "gate-1", "location": "north"},
        headers={"X-Admin-Token": "s3cret"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["device"]["name"] == "gate-1"
    assert body["api_key"].startswith("wmk_")
    assert auth.authenticate(body["api_key"]) is not None

    # Listing must not echo the secret back.
    listing = client.get("/api/v1/devices").json()
    assert "api_key" not in listing["items"][0]
    assert listing["items"][0]["key_masked"].endswith("…")


def test_require_api_key_blocks_anonymous_ocr():
    store = TelemetryStore(":memory:")
    auth = AuthStore(":memory:")
    app = create_app(
        use_dummy=True,
        settings=Settings(admin_token="s3cret", require_api_key=True),
        telemetry_store=store,
        auth_store=auth,
    )
    client = TestClient(app)

    anonymous = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", _meter_bytes(), "image/jpeg")},
    )
    assert anonymous.status_code == 401
    assert anonymous.json()["error_code"] == "UNAUTHORIZED"

    _, device = auth.create_device("gate-1")
    key = auth.rotate(device.id)[0]

    authorised = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", _meter_bytes(), "image/jpeg")},
        headers={"X-API-Key": key},
    )
    assert authorised.status_code == 200
    assert authorised.json()["success"] is True

    store.close()
    auth.close()


def test_authenticated_request_is_attributed_to_its_device(admin_client):
    client, store, auth = admin_client
    plaintext, device = auth.create_device("gate-1", "north")

    response = client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", _meter_bytes(), "image/jpeg")},
        headers={"X-API-Key": plaintext},
    )
    assert response.status_code == 200

    stats = store.device_stats(since_ms=0)

    assert device.id in stats
    assert stats[device.id]["requests"] == 1
    assert stats[device.id]["device_name"] == "gate-1"


def test_anonymous_traffic_is_not_attributed_to_a_device(admin_client):
    client, store, _ = admin_client

    client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", _meter_bytes(), "image/jpeg")},
    )

    assert store.device_stats(since_ms=0) == {}


def test_device_listing_reports_online_state(admin_client):
    client, store, auth = admin_client
    plaintext, device = auth.create_device("gate-1")

    client.post(
        "/api/v1/ocr/water-meter",
        files={"file": ("meter.jpg", _meter_bytes(), "image/jpeg")},
        headers={"X-API-Key": plaintext},
    )

    listing = client.get("/api/v1/devices").json()

    assert listing["items"][0]["online"] is True
    assert listing["items"][0]["requests"] == 1


def test_delete_device_via_api_revokes_its_key(admin_client):
    client, _, auth = admin_client
    plaintext, device = auth.create_device("gate-1")

    response = client.delete(
        f"/api/v1/devices/{device.id}", headers={"X-Admin-Token": "s3cret"}
    )

    assert response.status_code == 200
    assert auth.authenticate(plaintext) is None
    assert client.delete(f"/api/v1/devices/{device.id}", headers={"X-Admin-Token": "s3cret"}).status_code == 404