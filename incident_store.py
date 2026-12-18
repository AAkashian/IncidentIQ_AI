"""Small SQLite store for incidents and human approval audit events."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_DIRECTORY = Path(__file__).resolve().parent


def _database_path() -> Path:
    state_directory = Path(os.getenv("INCIDENTIQ_STATE_DIR", str(PROJECT_DIRECTORY / "state")))
    configured = os.getenv("INCIDENTIQ_INCIDENT_DB")
    path = Path(configured) if configured else state_directory / "incidents.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(_database_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=5000")
    return connection


@contextmanager
def _connection():
    """Commit or roll back a transaction, then always close its SQLite handle."""
    connection = _connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    result = dict(row)
    for key in ("plan", "report", "timeline"):
        result[key] = json.loads(result[key]) if result.get(key) else None
    return result


def _ensure_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS incidents (
            incident_id TEXT PRIMARY KEY,
            service TEXT NOT NULL,
            description TEXT NOT NULL,
            priority TEXT NOT NULL,
            started_at TEXT,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            plan TEXT,
            report TEXT,
            timeline TEXT
        );
        CREATE TABLE IF NOT EXISTS incident_audit (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            incident_id TEXT NOT NULL,
            event TEXT NOT NULL,
            actor TEXT NOT NULL,
            detail TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (incident_id) REFERENCES incidents(incident_id)
        );
        CREATE TABLE IF NOT EXISTS remediation_actions (
            incident_id TEXT NOT NULL,
            idempotency_key TEXT NOT NULL,
            action_id TEXT NOT NULL,
            status TEXT NOT NULL,
            result TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (incident_id, idempotency_key),
            FOREIGN KEY (incident_id) REFERENCES incidents(incident_id)
        );
        CREATE INDEX IF NOT EXISTS idx_incident_audit_id ON incident_audit(incident_id, audit_id);
        """
    )


def create_incident(record: dict[str, Any]) -> dict[str, Any]:
    now = _now()
    with _connection() as connection:
        _ensure_schema(connection)
        connection.execute(
            "INSERT INTO incidents (incident_id, service, description, priority, started_at, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'created', ?, ?)",
            (
                record["incident_id"],
                record["service"],
                record["description"],
                record["priority"],
                record.get("started_at"),
                now,
                now,
            ),
        )
        connection.execute(
            "INSERT INTO incident_audit (incident_id, event, actor, detail, created_at) VALUES (?, ?, ?, ?, ?)",
            (record["incident_id"], "created", "operator", "Incident record created.", now),
        )
        row = connection.execute("SELECT * FROM incidents WHERE incident_id = ?", (record["incident_id"],)).fetchone()
    return _decode(row)


def get_incident(incident_id: str) -> dict[str, Any] | None:
    with _connection() as connection:
        _ensure_schema(connection)
        row = connection.execute("SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)).fetchone()
    return _decode(row)


def list_incidents(limit: int = 50) -> list[dict[str, Any]]:
    with _connection() as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            "SELECT * FROM incidents ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_decode(row) for row in rows]


def update_incident(
    incident_id: str,
    *,
    status: str,
    plan: dict[str, Any] | None = None,
    report: dict[str, Any] | None = None,
    timeline: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    with _connection() as connection:
        _ensure_schema(connection)
        assignments = ["status = ?", "updated_at = ?"]
        values: list[Any] = [status, _now()]
        for column, value in (("plan", plan), ("report", report), ("timeline", timeline)):
            if value is not None:
                assignments.append(f"{column} = ?")
                values.append(json.dumps(value, ensure_ascii=False, default=str))
        values.append(incident_id)
        connection.execute(f"UPDATE incidents SET {', '.join(assignments)} WHERE incident_id = ?", values)
        row = connection.execute("SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)).fetchone()
    return _decode(row)


def add_audit_event(incident_id: str, event: str, actor: str, detail: dict[str, Any] | str | None = None) -> None:
    if isinstance(detail, (dict, list)):
        detail = json.dumps(detail, ensure_ascii=False, default=str)
    with _connection() as connection:
        _ensure_schema(connection)
        connection.execute(
            "INSERT INTO incident_audit (incident_id, event, actor, detail, created_at) VALUES (?, ?, ?, ?, ?)",
            (incident_id, event, actor[:120], str(detail)[:4000] if detail is not None else None, _now()),
        )


def audit_events(incident_id: str, after_id: int = 0) -> list[dict[str, Any]]:
    with _connection() as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            "SELECT audit_id, event, actor, detail, created_at FROM incident_audit WHERE incident_id = ? AND audit_id > ? ORDER BY audit_id",
            (incident_id, after_id),
        ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        try:
            item["detail"] = json.loads(item["detail"]) if item["detail"] else None
        except json.JSONDecodeError:
            pass
        result.append(item)
    return result


def transition_status(incident_id: str, expected: list[str], status: str) -> bool:
    """Atomically claim a lifecycle transition to prevent duplicate workers."""
    if not expected:
        return False
    placeholders = ",".join("?" for _ in expected)
    with _connection() as connection:
        _ensure_schema(connection)
        cursor = connection.execute(
            f"UPDATE incidents SET status = ?, updated_at = ? WHERE incident_id = ? AND status IN ({placeholders})",
            [status, _now(), incident_id, *expected],
        )
        return cursor.rowcount == 1


def active_incidents() -> list[dict[str, Any]]:
    with _connection() as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            "SELECT * FROM incidents WHERE status IN ('queued', 'investigating') ORDER BY created_at"
        ).fetchall()
    return [_decode(row) for row in rows]


def claim_remediation(incident_id: str, idempotency_key: str, action_id: str) -> dict[str, Any]:
    now = _now()
    with _connection() as connection:
        _ensure_schema(connection)
        cursor = connection.execute(
            "INSERT OR IGNORE INTO remediation_actions "
            "(incident_id, idempotency_key, action_id, status, created_at, updated_at) VALUES (?, ?, ?, 'running', ?, ?)",
            (incident_id, idempotency_key, action_id, now, now),
        )
        row = connection.execute(
            "SELECT * FROM remediation_actions WHERE incident_id = ? AND idempotency_key = ?",
            (incident_id, idempotency_key),
        ).fetchone()
    result = dict(row)
    result["newly_claimed"] = cursor.rowcount == 1
    if result.get("result"):
        try:
            result["result"] = json.loads(result["result"])
        except json.JSONDecodeError:
            pass
    return result


def finish_remediation(incident_id: str, idempotency_key: str, status: str, result: dict[str, Any]) -> None:
    with _connection() as connection:
        _ensure_schema(connection)
        connection.execute(
            "UPDATE remediation_actions SET status = ?, result = ?, updated_at = ? WHERE incident_id = ? AND idempotency_key = ?",
            (status, json.dumps(result, ensure_ascii=False, default=str), _now(), incident_id, idempotency_key),
        )
