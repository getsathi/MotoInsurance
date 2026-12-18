"""SQLite persistence (relational store for policies, claims, officers, tasks, audit)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, title TEXT, avatar TEXT
);
CREATE TABLE IF NOT EXISTS policies (
    id TEXT PRIMARY KEY, customer_name TEXT NOT NULL, vehicle TEXT NOT NULL, vehicle_year INTEGER,
    fuel TEXT, expiry_date TEXT NOT NULL, premium INTEGER, tp_premium INTEGER, idv INTEGER, ncb INTEGER,
    tenure_years INTEGER, addons TEXT, officer_id TEXT REFERENCES users(id),
    contact_pref TEXT, contact_time TEXT, language TEXT, phone TEXT, email TEXT, city TEXT,
    parking TEXT, annual_km INTEGER, status TEXT NOT NULL DEFAULT 'Active'
);
CREATE TABLE IF NOT EXISTS claims (
    id TEXT PRIMARY KEY, policy_id TEXT REFERENCES policies(id), claim_date TEXT, type TEXT,
    amount INTEGER, status TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL REFERENCES policies(id),
    renewal_cycle TEXT NOT NULL,
    officer_id TEXT NOT NULL,
    contact_attempts INTEGER NOT NULL DEFAULT 0,
    customer_intent TEXT NOT NULL DEFAULT 'None',
    follow_up_date TEXT,
    renewal_status TEXT NOT NULL DEFAULT 'Not started',
    task_state TEXT NOT NULL DEFAULT 'Open',
    decline_reason TEXT,
    renewal_ref TEXT,
    priority_score INTEGER,
    priority_reasons TEXT,
    days_at_creation INTEGER,
    approved_draft_id INTEGER,
    uw_status TEXT NOT NULL DEFAULT 'Not required',
    uw_premium INTEGER,
    uw_note TEXT,
    uw_by TEXT,
    uw_at TEXT,
    created_on TEXT NOT NULL,
    updated_at TEXT,
    UNIQUE (policy_id, renewal_cycle)
);
CREATE TABLE IF NOT EXISTS contact_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT, at TEXT, business_date TEXT, channel TEXT,
    outcome TEXT, notes TEXT, officer_id TEXT
);
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT, channel TEXT, tone TEXT, ai_text TEXT,
    final_text TEXT, status TEXT, grounding TEXT, model TEXT, source TEXT, created_at TEXT,
    approved_at TEXT, approved_by TEXT, edit_ratio REAL
);
CREATE TABLE IF NOT EXISTS ai_outputs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT, kind TEXT, prompt TEXT, output TEXT,
    model TEXT, source TEXT, latency_ms INTEGER, error TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, actor TEXT, action TEXT, entity TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS ai_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ai_output_id INTEGER, at TEXT, user_id TEXT, kind TEXT, task_id TEXT,
    model TEXT, source TEXT, latency_ms INTEGER, input_tokens INTEGER, output_tokens INTEGER, estimated INTEGER, error TEXT
);
CREATE TABLE IF NOT EXISTS vehicle_images (
    model TEXT PRIMARY KEY, status TEXT, mime TEXT, data BLOB, source_title TEXT, source_page TEXT,
    file_url TEXT, author TEXT, licence TEXT, fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS vehicle_inspections (
    id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT, policy_id TEXT, mime TEXT, data BLOB, size_bytes INTEGER,
    uploaded_by TEXT, uploaded_at TEXT, ai_output_id INTEGER, ai_result TEXT, source TEXT, model TEXT,
    rule_discount_pct REAL, rule_reasons TEXT, status TEXT, reviewed_by TEXT, reviewed_at TEXT, review_note TEXT
);
CREATE TABLE IF NOT EXISTS scheduler_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, actor TEXT, demo_date TEXT, window_min INTEGER,
    window_max INTEGER, evaluated INTEGER, created INTEGER, duplicates INTEGER, out_of_window INTEGER,
    detail TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


UW_COLUMNS = {"uw_status": "TEXT NOT NULL DEFAULT 'Not required'", "uw_premium": "INTEGER", "uw_note": "TEXT",
              "uw_by": "TEXT", "uw_at": "TEXT"}


def init_schema() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        have = {r["name"] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
        for col, ddl in UW_COLUMNS.items():  # migrate databases created before underwriter approval existed
            if col not in have:
                conn.execute(f"ALTER TABLE tasks ADD COLUMN {col} {ddl}")
        have_ai = {r["name"] for r in conn.execute("PRAGMA table_info(ai_outputs)").fetchall()}
        for col, ddl in {"user_id": "TEXT", "input_tokens": "INTEGER", "output_tokens": "INTEGER"}.items():
            if col not in have_ai:  # token metering added later
                conn.execute(f"ALTER TABLE ai_outputs ADD COLUMN {col} {ddl}")
        if not conn.execute("SELECT 1 FROM ai_usage LIMIT 1").fetchone():
            # one-off backfill of calls made before metering: live tokens estimated at ~4 chars/token
            conn.execute(
                "INSERT INTO ai_usage (ai_output_id, at, user_id, kind, task_id, model, source, latency_ms, input_tokens,"
                " output_tokens, estimated, error) SELECT id, created_at, user_id, kind, task_id, model, source, latency_ms,"
                " CASE WHEN source='live' THEN COALESCE(input_tokens, length(prompt)/4) ELSE 0 END,"
                " CASE WHEN source='live' THEN COALESCE(output_tokens, length(output)/4) ELSE 0 END,"
                " CASE WHEN source='live' AND input_tokens IS NULL THEN 1 ELSE 0 END, error FROM ai_outputs"
                " WHERE model NOT LIKE '%seeded history%'")


def rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def row(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> dict[str, Any] | None:
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def audit(conn: sqlite3.Connection, actor: str, action: str, entity: str, detail: dict | None = None) -> None:
    conn.execute(
        "INSERT INTO audit_log (at, actor, action, entity, detail) VALUES (?,?,?,?,?)",
        (now_iso(), actor, action, entity, json.dumps(detail or {}, default=str)),
    )


def get_config(conn: sqlite3.Connection) -> dict[str, Any]:
    cfg = {r["key"]: r["value"] for r in rows(conn, "SELECT key, value FROM config")}
    return {
        "demo_date": cfg.get("demo_date", "2026-12-18"),
        "window_min": int(cfg.get("window_min", 30)),
        "window_max": int(cfg.get("window_max", 60)),
        "auto_scheduler": cfg.get("auto_scheduler", "false") == "true",
    }


def set_config(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO config (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value).lower() if isinstance(value, bool) else str(value)),
    )
