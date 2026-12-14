"""Per-request telemetry: capture, store in SQLite, and aggregate for the dashboard.

Design notes that matter for correctness of the numbers shown on the dashboard:

1. A pipeline rejection is NOT a system error. This API returns HTTP 200 with
   ``success=false`` for images it declines to read (``STAGE1_VERIFICATION_FAILED``,
   ``NO_DIGITS_DETECTED``, ...). Those are expected business outcomes, so the store
   keeps ``error_rate`` (5xx only) separate from ``rejection_rate`` (200 + failure).
   Conflating them would make a healthy service look broken.

2. ``/health`` and the telemetry routes themselves are excluded from SLO maths.
   A health check measures liveness, not reading quality, and counting it would let
   trivial 200s dilute the availability figure.

3. Percentiles are computed in Python over the window's rows rather than in SQL.
   With an indexed time range the row count stays small, and the arithmetic is
   auditable in a way nested SQL is not.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
import time
from contextvars import ContextVar, Token
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

STATUS_CLASSES = ("2xx", "3xx", "4xx", "5xx")

# Upper bound on buckets returned by series(), so a wide window cannot exhaust memory.
_MAX_BUCKETS = 1500

# Paths that never count toward availability or latency SLOs.
_OCR_PATH_PREFIX = "/api/v1/ocr"

# An opaque identifier segment: a long hex run. Used to collapse route cardinality.
_ID_SEGMENT = re.compile(r"^[0-9a-fA-F]{8,64}$")


def route_template(path: str) -> str:
    """Replace opaque id segments so route cardinality stays bounded.

    /api/v1/devices/4b9e.../rotate and /api/v1/devices/c224.../rotate are the same
    route. Without this, every device id adds its own row to the endpoint table.
    """
    parts = path.split("/")
    return "/".join("{id}" if _ID_SEGMENT.match(part) else part for part in parts)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS request_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_ms           INTEGER NOT NULL,
    trace_id        TEXT    NOT NULL,
    method          TEXT    NOT NULL,
    path            TEXT    NOT NULL,
    status          INTEGER NOT NULL,
    latency_ms      REAL    NOT NULL,
    stage1_ms       REAL    NOT NULL DEFAULT 0,
    stage2_ms       REAL    NOT NULL DEFAULT 0,
    rotation_ms     REAL    NOT NULL DEFAULT 0,
    rotation_angle  REAL    NOT NULL DEFAULT 0,
    rotation_method TEXT    NOT NULL DEFAULT 'none',
    success         INTEGER NOT NULL DEFAULT 0,
    error_code      TEXT,
    env             TEXT    NOT NULL DEFAULT 'dev',
    api_key_id      TEXT,
    device_id       TEXT,
    device_name     TEXT,
    path_template   TEXT
);
CREATE INDEX IF NOT EXISTS idx_request_log_ts ON request_log (ts_ms);
CREATE INDEX IF NOT EXISTS idx_request_log_path_ts ON request_log (path, ts_ms);
CREATE INDEX IF NOT EXISTS idx_request_log_trace ON request_log (trace_id);
"""

# Columns added after the first release. Applied with ALTER TABLE so an existing
# database keeps its data instead of needing to be deleted.
_LATE_COLUMNS = (
    ("api_key_id", "TEXT"),
    ("device_id", "TEXT"),
    ("device_name", "TEXT"),
    ("path_template", "TEXT"),
)


def status_class(status: int) -> str:
    """Map an HTTP status to its 2xx/3xx/4xx/5xx class."""
    if 200 <= status < 300:
        return "2xx"
    if 300 <= status < 400:
        return "3xx"
    if 400 <= status < 500:
        return "4xx"
    return "5xx"


def is_slo_path(path: str) -> bool:
    """Whether a path belongs to the OCR surface.

    This is an allowlist on purpose. A denylist silently admitted new routes: when
    /api/v1/devices was added it was classified as an OCR path, so its 200s were
    counted as declined readings and a healthy admin endpoint displayed as 62%
    rejected. New routes must now opt in explicitly.
    """
    return path.startswith(_OCR_PATH_PREFIX)


def percentile(values: List[float], fraction: float) -> float:
    """Linear-interpolated percentile over already-collected values."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 2)
    position = (len(ordered) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return round(float(ordered[low]) * (1 - weight) + float(ordered[high]) * weight, 2)


@dataclass
class RequestRecord:
    """One observed HTTP request."""

    ts_ms: int
    trace_id: str
    method: str
    path: str
    status: int
    latency_ms: float
    stage1_ms: float = 0.0
    stage2_ms: float = 0.0
    rotation_ms: float = 0.0
    rotation_angle: float = 0.0
    rotation_method: str = "none"
    success: bool = False
    error_code: Optional[str] = None
    env: str = "dev"
    api_key_id: Optional[str] = None
    device_id: Optional[str] = None
    device_name: Optional[str] = None


class TelemetryStore:
    """SQLite-backed request log with the aggregations the dashboard needs."""

    def __init__(self, db_path: str = ":memory:", retention_days: int = 7):
        self.db_path = db_path
        self.retention_days = retention_days
        if db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(db_path))
            if parent:
                os.makedirs(parent, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self.init()

    def init(self) -> None:
        with self._lock:
            self._conn.executescript(_SCHEMA)
            # WAL lets the reader and the writer work concurrently; without it a
            # concurrent insert raises "database is locked" under load.
            if self.db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._migrate()
            self._conn.commit()

    def _migrate(self) -> None:
        """Add columns introduced after the first release, keeping existing rows."""
        present = {row[1] for row in self._conn.execute("PRAGMA table_info(request_log)")}
        for column, declaration in _LATE_COLUMNS:
            if column not in present:
                self._conn.execute(f"ALTER TABLE request_log ADD COLUMN {column} {declaration}")
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_request_log_device_ts ON request_log (device_id, ts_ms)"
        )
        # Backfill templates for rows written before the column existed.
        stale = self._conn.execute(
            "SELECT id, path FROM request_log WHERE path_template IS NULL"
        ).fetchall()
        if stale:
            self._conn.executemany(
                "UPDATE request_log SET path_template = ? WHERE id = ?",
                [(route_template(row["path"]), row["id"]) for row in stale],
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- writes ---------------------------------------------------------- #

    def record(self, record: RequestRecord) -> None:
        payload = asdict(record)
        payload["success"] = 1 if record.success else 0
        payload["path_template"] = route_template(record.path)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO request_log (
                    ts_ms, trace_id, method, path, status, latency_ms,
                    stage1_ms, stage2_ms, rotation_ms, rotation_angle,
                    rotation_method, success, error_code, env,
                    api_key_id, device_id, device_name, path_template
                ) VALUES (
                    :ts_ms, :trace_id, :method, :path, :status, :latency_ms,
                    :stage1_ms, :stage2_ms, :rotation_ms, :rotation_angle,
                    :rotation_method, :success, :error_code, :env,
                    :api_key_id, :device_id, :device_name, :path_template
                )
                """,
                payload,
            )
            self._conn.commit()

    def prune(self, now_ms: Optional[int] = None) -> int:
        """Delete rows older than the retention window and return how many went."""
        cutoff = (now_ms if now_ms is not None else int(time.time() * 1000)) - (
            self.retention_days * 86_400_000
        )
        with self._lock:
            cursor = self._conn.execute("DELETE FROM request_log WHERE ts_ms < ?", (cutoff,))
            self._conn.commit()
            return int(cursor.rowcount or 0)

    # -- reads ----------------------------------------------------------- #

    def _rows(self, since_ms: int, until_ms: Optional[int] = None) -> List[sqlite3.Row]:
        query = "SELECT * FROM request_log WHERE ts_ms >= ?"
        params: List[Any] = [since_ms]
        if until_ms is not None:
            query += " AND ts_ms < ?"
            params.append(until_ms)
        query += " ORDER BY ts_ms"
        with self._lock:
            return list(self._conn.execute(query, params).fetchall())

    def summary(
        self,
        since_ms: int,
        until_ms: Optional[int] = None,
        slo_availability: float = 0.99,
        slo_latency_p95_ms: float = 2000.0,
    ) -> Dict[str, Any]:
        """Headline numbers for the KPI strip, plus the SLO error budget."""
        rows = self._rows(since_ms, until_ms)
        until = until_ms if until_ms is not None else int(time.time() * 1000)
        span_seconds = max((until - since_ms) / 1000.0, 1e-6)

        total = len(rows)
        counts = {name: 0 for name in STATUS_CLASSES}
        for row in rows:
            counts[status_class(row["status"])] += 1

        # System errors are 5xx only. A 200 with success=false is a reading the
        # pipeline declined, which is a quality signal, not an outage.
        server_errors = counts["5xx"]
        ocr_rows = [row for row in rows if is_slo_path(row["path"])]
        ocr_total = len(ocr_rows)
        # Only OCR paths can "reject a reading". /health returns 200 with no pipeline
        # outcome, so counting it here would make `rejections` disagree with
        # `rejection_rate`, which is already OCR-scoped.
        ocr_rejections = sum(1 for row in ocr_rows if row["status"] == 200 and not row["success"])
        rejections = ocr_rejections

        slo_rows = [row for row in ocr_rows]
        slo_ok = sum(1 for row in slo_rows if row["status"] < 500)
        availability = (slo_ok / ocr_total) if ocr_total else 1.0

        successful = [row["latency_ms"] for row in ocr_rows if row["success"]]
        latencies = [row["latency_ms"] for row in rows]

        allowed_failures = (1.0 - slo_availability) * ocr_total
        actual_failures = ocr_total - slo_ok
        budget_remaining = allowed_failures - actual_failures

        return {
            "window": {
                "since_ms": since_ms,
                "until_ms": until,
                "span_seconds": round(span_seconds, 1),
            },
            "total_requests": total,
            "rps": round(total / span_seconds, 4),
            "ocr_requests": ocr_total,
            "status_counts": counts,
            "server_error_rate": round(server_errors / total, 4) if total else 0.0,
            "rejection_rate": round(ocr_rejections / ocr_total, 4) if ocr_total else 0.0,
            "rejections": rejections,
            "latency_ms": {
                "p50": percentile(latencies, 0.50),
                "p95": percentile(latencies, 0.95),
                "p99": percentile(latencies, 0.99),
                "mean": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
                "max": round(max(latencies), 2) if latencies else 0.0,
            },
            "ocr_latency_ms": {
                "p50": percentile(successful, 0.50),
                "p95": percentile(successful, 0.95),
                "p99": percentile(successful, 0.99),
            },
            "slo": {
                "availability_target": slo_availability,
                "availability_observed": round(availability, 4),
                "availability_met": bool(ocr_total == 0 or availability >= slo_availability),
                "latency_p95_target_ms": slo_latency_p95_ms,
                "latency_p95_observed_ms": percentile(successful, 0.95),
                "latency_met": bool(
                    not successful or percentile(successful, 0.95) <= slo_latency_p95_ms
                ),
                "allowed_failures": round(allowed_failures, 2),
                "actual_failures": actual_failures,
                "error_budget_remaining": round(budget_remaining, 2),
                "error_budget_remaining_pct": round(
                    100.0 * budget_remaining / allowed_failures, 1
                )
                if allowed_failures > 0
                else 100.0,
            },
        }

    def series(self, since_ms: int, step_seconds: int = 60, until_ms: Optional[int] = None) -> Dict[str, Any]:
        """Time-bucketed totals for the traffic and latency chart.

        The bucket count is capped. Without the cap, a caller passing a wide window
        (or ``since_ms=0`` with an implicit ``now``) asks this method to build one
        dict per step from the epoch to the present, which is tens of millions of
        buckets and will exhaust memory.
        """
        until = until_ms if until_ms is not None else int(time.time() * 1000)
        if until <= since_ms:
            return {"step_seconds": step_seconds, "points": []}

        step_ms = max(int(step_seconds), 1) * 1000
        span = until - since_ms
        if span // step_ms > _MAX_BUCKETS:
            # Widen the step instead of dropping data, so the chart still spans
            # the whole window at a coarser resolution.
            step_ms = span // _MAX_BUCKETS + 1

        rows = self._rows(since_ms, until_ms)

        buckets: Dict[int, Dict[str, Any]] = {}
        aligned_start = (since_ms // step_ms) * step_ms
        for stamp in range(aligned_start, until + step_ms, step_ms):
            buckets[stamp] = {
                "t": stamp,
                "requests": 0,
                "errors": 0,
                "rejections": 0,
                "latencies": [],
            }
        for row in rows:
            key = (row["ts_ms"] // step_ms) * step_ms
            bucket = buckets.get(key)
            if bucket is None:
                continue
            bucket["requests"] += 1
            if row["status"] >= 500:
                bucket["errors"] += 1
            if row["status"] == 200 and not row["success"] and is_slo_path(row["path"]):
                bucket["rejections"] += 1
            # Latency stays OCR-scoped: a 1 ms /health response would otherwise
            # flatter the reading-latency chart.
            if is_slo_path(row["path"]):
                bucket["latencies"].append(row["latency_ms"])

        points = []
        for stamp in sorted(buckets):
            bucket = buckets[stamp]
            latencies = bucket.pop("latencies")
            bucket["p50"] = percentile(latencies, 0.50)
            bucket["p95"] = percentile(latencies, 0.95)
            points.append(bucket)

        return {"step_seconds": round(step_ms / 1000.0, 3), "points": points}

    def endpoints(self, since_ms: int, until_ms: Optional[int] = None) -> List[Dict[str, Any]]:
        """Per-path performance table, worst error rate first."""
        rows = self._rows(since_ms, until_ms)
        grouped: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            template = row["path_template"] or route_template(row["path"])
            entry = grouped.setdefault(
                template,
                {"path": template, "requests": 0, "errors": 0, "rejections": 0, "latencies": []},
            )
            entry["requests"] += 1
            if row["status"] >= 500:
                entry["errors"] += 1
            # Only OCR paths can reject a reading. /health returns 200 with no
            # pipeline outcome, so counting it would report 100% rejection for it.
            if row["status"] == 200 and not row["success"] and is_slo_path(row["path"]):
                entry["rejections"] += 1
            entry["latencies"].append(row["latency_ms"])

        table = []
        for path, entry in grouped.items():
            latencies = entry.pop("latencies")
            entry["error_rate"] = round(entry["errors"] / entry["requests"], 4) if entry["requests"] else 0.0
            entry["rejection_rate"] = (
                round(entry["rejections"] / entry["requests"], 4) if entry["requests"] else 0.0
            )
            entry["p50"] = percentile(latencies, 0.50)
            entry["p95"] = percentile(latencies, 0.95)
            entry["p99"] = percentile(latencies, 0.99)
            entry["mean"] = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
            table.append(entry)

        table.sort(key=lambda item: (-item["error_rate"], -item["p95"]))
        return table

    def status_breakdown(self, since_ms: int, until_ms: Optional[int] = None) -> Dict[str, Any]:
        """Exact status-code counts and their class rollup."""
        rows = self._rows(since_ms, until_ms)
        exact: Dict[int, int] = {}
        classes = {name: 0 for name in STATUS_CLASSES}
        for row in rows:
            exact[row["status"]] = exact.get(row["status"], 0) + 1
            classes[status_class(row["status"])] += 1
        return {
            "total": len(rows),
            "classes": classes,
            "exact": {str(code): count for code, count in sorted(exact.items())},
        }

    def device_stats(self, since_ms: int, until_ms: Optional[int] = None) -> Dict[str, Dict[str, Any]]:
        """Per-device traffic keyed by device_id, for the edge device view.

        Only requests that authenticated with a device key appear here. Anonymous
        traffic is deliberately not attributed to any device.
        """
        rows = self._rows(since_ms, until_ms)
        grouped: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            device_id = row["device_id"]
            if not device_id:
                continue
            entry = grouped.setdefault(
                device_id,
                {
                    "device_id": device_id,
                    "device_name": row["device_name"],
                    "requests": 0,
                    "errors": 0,
                    "rejections": 0,
                    "latencies": [],
                    "last_seen_ms": 0,
                },
            )
            entry["requests"] += 1
            if row["status"] >= 500:
                entry["errors"] += 1
            if row["status"] == 200 and not row["success"] and is_slo_path(row["path"]):
                entry["rejections"] += 1
            entry["latencies"].append(row["latency_ms"])
            entry["last_seen_ms"] = max(entry["last_seen_ms"], row["ts_ms"])

        result: Dict[str, Dict[str, Any]] = {}
        for device_id, entry in grouped.items():
            latencies = entry.pop("latencies")
            requests = entry["requests"] or 1
            entry["error_rate"] = round(entry["errors"] / requests, 4)
            entry["rejection_rate"] = round(entry["rejections"] / requests, 4)
            entry["p50"] = percentile(latencies, 0.50)
            entry["p95"] = percentile(latencies, 0.95)
            result[device_id] = entry
        return result

    def traces(
        self,
        since_ms: int,
        until_ms: Optional[int] = None,
        limit: int = 50,
        offset: int = 0,
        status_filter: Optional[str] = None,
        path: Optional[str] = None,
        device_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Paginated trace list, newest first, with optional filters."""
        rows = self._rows(since_ms, until_ms)
        if status_filter:
            wanted = status_filter.lower()
            rows = [row for row in rows if status_class(row["status"]) == wanted]
        if path:
            rows = [
                row
                for row in rows
                if row["path"] == path
                or (row["path_template"] or route_template(row["path"])) == path
            ]
        if device_id:
            rows = [row for row in rows if row["device_id"] == device_id]

        total = len(rows)
        window = list(reversed(rows))[max(offset, 0): max(offset, 0) + max(limit, 1)]
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [
                {
                    "trace_id": row["trace_id"],
                    "ts_ms": row["ts_ms"],
                    "method": row["method"],
                    "path": row["path"],
                    "status": row["status"],
                    "status_class": status_class(row["status"]),
                    "latency_ms": round(row["latency_ms"], 2),
                    "success": bool(row["success"]),
                    "error_code": row["error_code"],
                    "device_name": row["device_name"],
                    "path_template": row["path_template"] or route_template(row["path"]),
                }
                for row in window
            ],
        }

    def trace(self, trace_id: str) -> Optional[Dict[str, Any]]:
        """Full detail for one trace, including the per-stage waterfall."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM request_log WHERE trace_id = ? LIMIT 1", (trace_id,)
            ).fetchone()
        if row is None:
            return None
        stages = [
            {"name": "Stage 1: SigLIP 2 gate", "duration_ms": round(row["stage1_ms"], 2)},
            {"name": "Stage 2: YOLO26 + rotation", "duration_ms": round(row["stage2_ms"], 2),},
        ]
        return {
            "trace_id": row["trace_id"],
            "ts_ms": row["ts_ms"],
            "method": row["method"],
            "path": row["path"],
            "status": row["status"],
            "status_class": status_class(row["status"]),
            "latency_ms": round(row["latency_ms"], 2),
            "success": bool(row["success"]),
            "error_code": row["error_code"],
            "rotation": {
                "angle": row["rotation_angle"],
                "method": row["rotation_method"],
                "duration_ms": round(row["rotation_ms"], 2),
            },
            "stages": [stage for stage in stages if stage["duration_ms"] > 0],
            "env": row["env"],
        }


# --------------------------------------------------------------------------- #
# Per-request context so the pipeline can report stage timings without importing
# FastAPI. asyncio.to_thread copies the context, so values survive the hop into
# the inference thread.
# --------------------------------------------------------------------------- #

_request_context: ContextVar[Optional[Dict[str, Any]]] = ContextVar(
    "ocr_telemetry_context", default=None
)


def start_request_context() -> Token:
    return _request_context.set({})


def end_request_context(token: Token) -> None:
    _request_context.reset(token)


def current_context() -> Optional[Dict[str, Any]]:
    return _request_context.get()


def note(**fields: Any) -> None:
    """Record fields into the current request context, if one is active."""
    context = _request_context.get()
    if context is not None:
        context.update(fields)