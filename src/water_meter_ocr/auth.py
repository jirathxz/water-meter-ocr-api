"""API keys and edge devices.

Security properties that matter here:

1. The plaintext key is shown exactly once, at creation, and never stored. Only a
   SHA-256 hash is persisted, so a leaked database does not leak usable keys.
2. Verification looks the key up by its public prefix and then compares the hash in
   constant time, so a wrong key cannot be narrowed down by timing.
3. Keys are revocable and rotatable. Rotation issues a new key and revokes the old
   one in a single transaction, which is what an edge deployment actually needs.
4. Managing keys is itself a privileged operation and is gated by an admin token in
   the API layer. Without that gate this module would let anyone mint credentials.

An edge device is bound 1:1 to an API key. Requests authenticated with a device key
are attributed to that device in telemetry, which is what makes the device view and
the per-device rejection rate possible.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

KEY_PREFIX = "wmk"
_PREFIX_BYTES = 6  # 12 hex characters, public and used for lookup
_SECRET_BYTES = 16  # 32 hex characters, never stored

_SCHEMA = """
CREATE TABLE IF NOT EXISTS api_key (
    id             TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    prefix         TEXT NOT NULL UNIQUE,
    key_hash       TEXT NOT NULL,
    created_at_ms  INTEGER NOT NULL,
    revoked_at_ms  INTEGER
);
CREATE TABLE IF NOT EXISTS edge_device (
    id             TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    location       TEXT NOT NULL DEFAULT '',
    api_key_id     TEXT NOT NULL,
    created_at_ms  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_edge_device_key ON edge_device (api_key_id);
"""


def _now_ms() -> int:
    return int(time.time() * 1000)


def _hash_key(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def _mint() -> Tuple[str, str, str]:
    """Return (plaintext, prefix, hash). The plaintext is never persisted."""
    prefix = secrets.token_hex(_PREFIX_BYTES)
    secret = secrets.token_hex(_SECRET_BYTES)
    plaintext = f"{KEY_PREFIX}_{prefix}_{secret}"
    return plaintext, prefix, _hash_key(plaintext)


def key_prefix_of(plaintext: str) -> Optional[str]:
    """Extract the public prefix, or None when the value is not a well-formed key."""
    parts = (plaintext or "").strip().split("_")
    if len(parts) != 3 or parts[0] != KEY_PREFIX or not parts[1]:
        return None
    return parts[1]


def mask_key(plaintext: str) -> str:
    """Display form: enough to recognise a key, not enough to use it."""
    prefix = key_prefix_of(plaintext) or "unknown"
    return f"{KEY_PREFIX}_{prefix}_…"


@dataclass(frozen=True)
class DeviceRecord:
    id: str
    name: str
    location: str
    api_key_id: str
    key_prefix: str
    key_name: str
    created_at_ms: int
    revoked: bool


class AuthStore:
    """SQLite-backed API key and edge device registry."""

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(db_path))
            if parent:
                os.makedirs(parent, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(_SCHEMA)
            if db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- devices --------------------------------------------------------- #

    def create_device(self, name: str, location: str = "") -> Tuple[str, DeviceRecord]:
        """Register a device and return its plaintext key. The only time it is visible."""
        name = (name or "").strip() or "unnamed device"
        plaintext, prefix, key_hash = _mint()
        key_id = secrets.token_hex(8)
        device_id = secrets.token_hex(8)
        now = _now_ms()
        with self._lock:
            self._conn.execute(
                "INSERT INTO api_key (id, name, prefix, key_hash, created_at_ms) VALUES (?,?,?,?,?)",
                (key_id, f"{name} key", prefix, key_hash, now),
            )
            self._conn.execute(
                "INSERT INTO edge_device (id, name, location, api_key_id, created_at_ms) VALUES (?,?,?,?,?)",
                (device_id, name, (location or "").strip(), key_id, now),
            )
            self._conn.commit()
        return plaintext, DeviceRecord(
            id=device_id,
            name=name,
            location=(location or "").strip(),
            api_key_id=key_id,
            key_prefix=prefix,
            key_name=f"{name} key",
            created_at_ms=now,
            revoked=False,
        )

    def list_devices(self) -> List[DeviceRecord]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT d.id, d.name, d.location, d.api_key_id, d.created_at_ms,
                       k.prefix, k.name AS key_name, k.revoked_at_ms
                FROM edge_device d
                JOIN api_key k ON k.id = d.api_key_id
                ORDER BY d.created_at_ms DESC
                """
            ).fetchall()
        return [
            DeviceRecord(
                id=row["id"],
                name=row["name"],
                location=row["location"],
                api_key_id=row["api_key_id"],
                key_prefix=row["prefix"],
                key_name=row["key_name"],
                created_at_ms=row["created_at_ms"],
                revoked=row["revoked_at_ms"] is not None,
            )
            for row in rows
        ]

    def rotate(self, device_id: str) -> Optional[Tuple[str, DeviceRecord]]:
        """Issue a new key for a device and revoke the old one in one transaction."""
        plaintext, prefix, key_hash = _mint()
        new_key_id = secrets.token_hex(8)
        now = _now_ms()
        with self._lock:
            row = self._conn.execute(
                "SELECT api_key_id, name, location, created_at_ms FROM edge_device WHERE id = ?",
                (device_id,),
            ).fetchone()
            if row is None:
                return None
            old_key_id = row["api_key_id"]
            self._conn.execute(
                "UPDATE api_key SET revoked_at_ms = ? WHERE id = ? AND revoked_at_ms IS NULL",
                (now, old_key_id),
            )
            self._conn.execute(
                "INSERT INTO api_key (id, name, prefix, key_hash, created_at_ms) VALUES (?,?,?,?,?)",
                (new_key_id, f"{row['name']} key", prefix, key_hash, now),
            )
            self._conn.execute(
                "UPDATE edge_device SET api_key_id = ? WHERE id = ?", (new_key_id, device_id)
            )
            self._conn.commit()
        return plaintext, DeviceRecord(
            id=device_id,
            name=row["name"],
            location=row["location"],
            api_key_id=new_key_id,
            key_prefix=prefix,
            key_name=f"{row['name']} key",
            created_at_ms=row["created_at_ms"],
            revoked=False,
        )

    def delete_device(self, device_id: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT api_key_id FROM edge_device WHERE id = ?", (device_id,)
            ).fetchone()
            if row is None:
                return False
            self._conn.execute("DELETE FROM edge_device WHERE id = ?", (device_id,))
            self._conn.execute("DELETE FROM api_key WHERE id = ?", (row["api_key_id"],))
            self._conn.commit()
        return True

    def revoke_key(self, key_id: str) -> bool:
        with self._lock:
            cursor = self._conn.execute(
                "UPDATE api_key SET revoked_at_ms = ? WHERE id = ? AND revoked_at_ms IS NULL",
                (_now_ms(), key_id),
            )
            self._conn.commit()
            return (cursor.rowcount or 0) > 0

    # -- authentication -------------------------------------------------- #

    def authenticate(self, presented: str) -> Optional[Dict[str, object]]:
        """Resolve a presented key to its device, or None if invalid or revoked."""
        prefix = key_prefix_of(presented)
        if prefix is None:
            return None
        supplied_hash = _hash_key(presented.strip())
        with self._lock:
            row = self._conn.execute(
                """
                SELECT k.id AS key_id, k.name AS key_name, k.key_hash, k.revoked_at_ms,
                       d.id AS device_id, d.name AS device_name, d.location
                FROM api_key k
                LEFT JOIN edge_device d ON d.api_key_id = k.id
                WHERE k.prefix = ?
                """,
                (prefix,),
            ).fetchone()

        if row is None or row["revoked_at_ms"] is not None:
            return None
        # Constant-time comparison even though the lookup already narrowed the row.
        if not hmac.compare_digest(supplied_hash, row["key_hash"]):
            return None

        return {
            "key_id": row["key_id"],
            "key_name": row["key_name"],
            "device_id": row["device_id"],
            "device_name": row["device_name"],
            "location": row["location"],
        }