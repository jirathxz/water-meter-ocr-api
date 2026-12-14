"""Tests for the telemetry store and its aggregations.

The most important behaviour pinned here is semantic: a pipeline rejection
(HTTP 200 with success=false) must never be counted as a server error. If that
regresses, the dashboard will report a healthy service as failing.
"""

import pytest

from water_meter_ocr.telemetry import (
    RequestRecord,
    TelemetryStore,
    is_slo_path,
    percentile,
    route_template,
    status_class,
)


@pytest.fixture()
def store():
    instance = TelemetryStore(":memory:")
    yield instance
    instance.close()


def rec(ts, status=200, success=True, path="/api/v1/ocr/water-meter", latency=100.0, **kwargs):
    return RequestRecord(
        ts_ms=ts,
        trace_id=kwargs.pop("trace_id", f"trace-{ts}-{status}"),
        method="POST",
        path=path,
        status=status,
        latency_ms=latency,
        success=success,
        **kwargs,
    )


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #


def test_status_class_maps_http_families():
    assert status_class(200) == "2xx"
    assert status_class(204) == "2xx"
    assert status_class(302) == "3xx"
    assert status_class(413) == "4xx"
    assert status_class(500) == "5xx"
    assert status_class(503) == "5xx"


def test_health_and_telemetry_paths_are_excluded_from_slo():
    assert is_slo_path("/api/v1/ocr/water-meter") is True
    assert is_slo_path("/api/v1/ocr/water-meter/base64") is True
    assert is_slo_path("/health") is False
    assert is_slo_path("/api/v1/telemetry/summary") is False
    # Device routes were silently treated as OCR paths by the old denylist, which
    # made a healthy admin endpoint report 62% "reading rejections".
    assert is_slo_path("/api/v1/devices") is False
    assert is_slo_path("/api/v1/devices/abc12345/rotate") is False


def test_route_template_collapses_identifier_segments():
    assert route_template("/api/v1/devices/4b9e0391992848bd") == "/api/v1/devices/{id}"
    assert route_template("/api/v1/devices/4b9e0391992848bd/rotate") == "/api/v1/devices/{id}/rotate"
    assert route_template("/api/v1/ocr/water-meter") == "/api/v1/ocr/water-meter"
    assert route_template("/health") == "/health"


def test_device_routes_do_not_count_as_rejections(store):
    """A 200 from an admin route carries no pipeline outcome, so it is not a refusal."""
    store.record(rec(1_000, status=200, success=True))
    store.record(rec(1_001, status=200, success=False, path="/api/v1/devices"))

    summary = store.summary(since_ms=0)

    assert summary["rejections"] == 0
    assert summary["rejection_rate"] == 0.0
    assert summary["ocr_requests"] == 1


def test_endpoints_group_by_route_template(store):
    """Every device id must not become its own row."""
    store.record(rec(1_000, path="/api/v1/devices/aaaaaaaa11112222/rotate", success=False))
    store.record(rec(1_001, path="/api/v1/devices/bbbbbbbb33334444/rotate", success=False))

    table = store.endpoints(since_ms=0)

    assert len(table) == 1
    assert table[0]["path"] == "/api/v1/devices/{id}/rotate"
    assert table[0]["requests"] == 2
    # Not an OCR path, so it is not a refused reading.
    assert table[0]["rejection_rate"] == 0.0


def test_traces_filter_matches_a_route_template(store):
    store.record(rec(1_000, path="/api/v1/devices/aaaaaaaa11112222/rotate"))
    store.record(rec(1_001, path="/api/v1/ocr/water-meter"))

    matched = store.traces(since_ms=0, path="/api/v1/devices/{id}/rotate")

    assert matched["total"] == 1
    assert matched["items"][0]["path_template"] == "/api/v1/devices/{id}/rotate"


def test_series_latency_excludes_non_ocr_paths(store):
    """Health checks must not flatter the reading-latency chart."""
    store.record(rec(60_000, latency=800.0))
    store.record(rec(61_000, latency=800.0))
    for i in range(8):
        store.record(rec(62_000 + i, latency=1.0, path="/health"))

    series = store.series(since_ms=0, step_seconds=300, until_ms=600_000)
    populated = [point for point in series["points"] if point["requests"] > 0][0]

    assert populated["requests"] == 10      # traffic counts everything
    assert populated["p95"] == 800.0        # latency counts only OCR


def test_percentile_interpolates_and_handles_edge_cases():
    assert percentile([], 0.95) == 0.0
    assert percentile([42.0], 0.95) == 42.0
    assert percentile([10.0, 20.0], 0.5) == 15.0
    # 1..100 -> p50 lands between the two middle values
    assert percentile([float(v) for v in range(1, 101)], 0.5) == pytest.approx(50.5, abs=0.01)
    assert percentile([float(v) for v in range(1, 101)], 0.95) == pytest.approx(95.05, abs=0.01)


# --------------------------------------------------------------------------- #
# The semantic distinction that keeps the dashboard honest
# --------------------------------------------------------------------------- #


def test_rejection_is_not_counted_as_a_server_error(store):
    """200 + success=false is a declined reading, not an outage."""
    store.record(rec(1_000, status=200, success=True))
    store.record(rec(1_001, status=200, success=False, error_code="STAGE1_VERIFICATION_FAILED"))
    store.record(rec(1_002, status=200, success=False, error_code="NO_DIGITS_DETECTED"))

    summary = store.summary(since_ms=0)

    assert summary["total_requests"] == 3
    assert summary["status_counts"]["2xx"] == 3
    assert summary["server_error_rate"] == 0.0
    assert summary["rejection_rate"] == pytest.approx(2 / 3, abs=1e-4)
    assert summary["rejections"] == 2


def test_server_errors_drive_error_rate_only_for_5xx(store):
    store.record(rec(1_000, status=200, success=True))
    store.record(rec(1_001, status=500, success=False))
    store.record(rec(1_002, status=413, success=False))

    summary = store.summary(since_ms=0)

    assert summary["status_counts"]["5xx"] == 1
    assert summary["status_counts"]["4xx"] == 1
    assert summary["server_error_rate"] == pytest.approx(1 / 3, abs=1e-4)


def test_health_checks_do_not_dilute_availability(store):
    """Trivial health 200s must not mask an OCR failure."""
    for i in range(50):
        store.record(rec(1_000 + i, status=200, success=True, path="/health"))
    store.record(rec(2_000, status=500, success=False))

    summary = store.summary(since_ms=0)

    # One OCR request, one failure -> availability 0.0 even though 51 requests succeeded.
    assert summary["ocr_requests"] == 1
    assert summary["slo"]["availability_observed"] == 0.0
    assert summary["slo"]["availability_met"] is False


def test_health_checks_are_not_counted_as_rejections(store):
    """`rejections` must agree with `rejection_rate`, which is OCR-scoped."""
    store.record(rec(1_000, status=200, success=False, error_code="STAGE1_VERIFICATION_FAILED"))
    store.record(rec(1_001, status=200, success=False, path="/health"))

    summary = store.summary(since_ms=0)

    assert summary["rejections"] == 1
    assert summary["rejection_rate"] == pytest.approx(1.0, abs=1e-4)

    series = store.series(since_ms=0, step_seconds=60, until_ms=120_000)
    assert sum(point["rejections"] for point in series["points"]) == 1


def test_latency_slo_uses_successful_ocr_requests_only(store):
    store.record(rec(1_000, status=200, success=True, latency=100.0))
    store.record(rec(1_001, status=200, success=True, latency=200.0))
    # A slow failure must not be judged against the reading-quality SLO.
    store.record(rec(1_002, status=200, success=False, latency=9000.0))

    summary = store.summary(since_ms=0, slo_latency_p95_ms=500.0)

    assert summary["ocr_latency_ms"]["p95"] < 500.0
    assert summary["slo"]["latency_met"] is True


def test_error_budget_goes_negative_when_slo_is_breached(store):
    # 10 OCR requests, target 0.99 availability -> allowed failures = 0.1
    for i in range(9):
        store.record(rec(1_000 + i, status=200, success=True))
    store.record(rec(1_100, status=500, success=False))

    summary = store.summary(since_ms=0, slo_availability=0.99)
    slo = summary["slo"]

    assert slo["actual_failures"] == 1
    assert slo["error_budget_remaining"] < 0
    assert slo["error_budget_remaining_pct"] < 0


# --------------------------------------------------------------------------- #
# Aggregations
# --------------------------------------------------------------------------- #


def test_window_filters_rows(store):
    store.record(rec(1_000))
    store.record(rec(10_000))

    assert store.summary(since_ms=5_000)["total_requests"] == 1
    assert store.summary(since_ms=0, until_ms=5_000)["total_requests"] == 1


def test_series_buckets_by_step(store):
    store.record(rec(60_000, latency=100.0))
    store.record(rec(61_000, latency=300.0))
    store.record(rec(120_000, latency=500.0))

    series = store.series(since_ms=0, step_seconds=60, until_ms=180_000)

    assert series["step_seconds"] == 60
    # Empty leading bucket is kept so the chart axis stays continuous.
    assert [point["t"] for point in series["points"]][:3] == [0, 60_000, 120_000]
    populated = series["points"][1]
    assert populated["requests"] == 2
    assert populated["p50"] == pytest.approx(200.0, abs=0.01)
    assert series["points"][2]["requests"] == 1


def test_series_caps_the_bucket_count_for_a_wide_window(store):
    """A huge window must widen the step, not build millions of buckets."""
    store.record(rec(1_000))

    series = store.series(since_ms=0, step_seconds=1, until_ms=10_000_000)

    assert len(series["points"]) <= 1501
    assert series["step_seconds"] > 1


def test_endpoints_table_sorts_worst_error_rate_first(store):
    store.record(rec(1_000, path="/api/v1/ocr/water-meter", status=200, success=True))
    store.record(rec(1_001, path="/api/v1/ocr/water-meter/base64", status=500, success=False))
    store.record(rec(1_002, path="/api/v1/ocr/water-meter/base64", status=200, success=True))

    table = store.endpoints(since_ms=0)

    assert table[0]["path"] == "/api/v1/ocr/water-meter/base64"
    assert table[0]["error_rate"] == pytest.approx(0.5, abs=1e-4)
    assert table[0]["requests"] == 2


def test_endpoints_table_does_not_report_health_as_rejected(store):
    store.record(rec(1_000, status=200, success=True, path="/health", latency=1.0))
    store.record(rec(1_001, status=200, success=False, error_code="NO_DIGITS_DETECTED"))

    table = {row["path"]: row for row in store.endpoints(since_ms=0)}

    assert table["/health"]["rejection_rate"] == 0.0
    assert table["/api/v1/ocr/water-meter"]["rejection_rate"] == pytest.approx(1.0, abs=1e-4)


def test_status_breakdown_reports_exact_and_class(store):
    store.record(rec(1_000, status=200))
    store.record(rec(1_001, status=200))
    store.record(rec(1_002, status=415))

    breakdown = store.status_breakdown(since_ms=0)

    assert breakdown["classes"]["2xx"] == 2
    assert breakdown["classes"]["4xx"] == 1
    assert breakdown["exact"]["200"] == 2
    assert breakdown["exact"]["415"] == 1


def test_traces_are_newest_first_and_paginate(store):
    for i in range(5):
        store.record(rec(1_000 + i))

    page_one = store.traces(since_ms=0, limit=2, offset=0)
    page_two = store.traces(since_ms=0, limit=2, offset=2)

    assert page_one["total"] == 5
    assert [item["ts_ms"] for item in page_one["items"]] == [1_004, 1_003]
    assert [item["ts_ms"] for item in page_two["items"]] == [1_002, 1_001]


def test_traces_filter_by_status_class_and_path(store):
    store.record(rec(1_000, status=200, success=True))
    store.record(rec(1_001, status=500, success=False))

    failures = store.traces(since_ms=0, status_filter="5xx")
    assert failures["total"] == 1
    assert failures["items"][0]["status"] == 500

    by_path = store.traces(since_ms=0, path="/health")
    assert by_path["total"] == 0


def test_trace_detail_exposes_the_stage_waterfall(store):
    store.record(
        rec(
            1_000,
            stage1_ms=12.5,
            stage2_ms=30.25,
            rotation_ms=4.5,
            rotation_angle=-2.5,
            rotation_method="detections",
        )
    )

    detail = store.trace("trace-1000-200")

    assert detail is not None
    assert detail["rotation"]["angle"] == -2.5
    assert detail["rotation"]["method"] == "detections"
    names = [stage["name"] for stage in detail["stages"]]
    assert any("Stage 1" in name for name in names)
    assert any("Stage 2" in name for name in names)


def test_trace_detail_returns_none_for_unknown_id(store):
    assert store.trace("does-not-exist") is None


def test_prune_removes_rows_older_than_retention(store):
    day = 86_400_000
    store.record(rec(1_000))            # ancient
    store.record(rec(10 * day - 1_000))  # recent

    removed = store.prune(now_ms=10 * day)

    assert removed == 1
    assert store.summary(since_ms=0)["total_requests"] == 1


def test_existing_database_is_migrated_without_losing_rows(tmp_path):
    """A database created before device attribution existed must still open."""
    import sqlite3

    db = tmp_path / "old.sqlite3"
    conn = sqlite3.connect(str(db))
    conn.executescript(
        """
        CREATE TABLE request_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts_ms INTEGER NOT NULL, trace_id TEXT NOT NULL, method TEXT NOT NULL,
            path TEXT NOT NULL, status INTEGER NOT NULL, latency_ms REAL NOT NULL,
            stage1_ms REAL NOT NULL DEFAULT 0, stage2_ms REAL NOT NULL DEFAULT 0,
            rotation_ms REAL NOT NULL DEFAULT 0, rotation_angle REAL NOT NULL DEFAULT 0,
            rotation_method TEXT NOT NULL DEFAULT 'none', success INTEGER NOT NULL DEFAULT 0,
            error_code TEXT, env TEXT NOT NULL DEFAULT 'dev'
        );
        """
    )
    conn.execute(
        "INSERT INTO request_log (ts_ms, trace_id, method, path, status, latency_ms) "
        "VALUES (1000, 'legacy', 'POST', '/api/v1/ocr/water-meter', 200, 50.0)"
    )
    conn.commit()
    conn.close()

    migrated = TelemetryStore(str(db))
    try:
        assert migrated.summary(since_ms=0)["total_requests"] == 1
        migrated.record(rec(2_000, device_id="dev-1", device_name="gate-1"))
        assert "dev-1" in migrated.device_stats(since_ms=0)
    finally:
        migrated.close()