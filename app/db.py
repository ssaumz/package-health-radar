"""SQLite connection management, schema setup, and shared row helpers."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from app import config
from app.scoring import package_alert

DB_PATH = config.DB_PATH
DB_INIT_LOCK = threading.Lock()


def connect_db(db_path: str | None = None) -> sqlite3.Connection:
    connection = sqlite3.connect(db_path or DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_db() -> None:
    with DB_INIT_LOCK:
        connection = connect_db()
        try:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS snapshots ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "package_name TEXT NOT NULL, "
                "repository TEXT NOT NULL, "
                "score INTEGER NOT NULL, "
                "level TEXT NOT NULL, "
                "signals_json TEXT NOT NULL, "
                "checked_at TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS snapshots_package_time "
                "ON snapshots(package_name, checked_at)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS app_meta ("
                "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS tracked_packages ("
                "package_name TEXT PRIMARY KEY COLLATE NOCASE, "
                "added_at TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS dependency_projects ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "name TEXT NOT NULL UNIQUE COLLATE NOCASE, "
                "source_filename TEXT NOT NULL, "
                "imported_at TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS project_dependencies ("
                "project_id INTEGER NOT NULL, "
                "package_name TEXT NOT NULL COLLATE NOCASE, "
                "PRIMARY KEY(project_id, package_name), "
                "FOREIGN KEY(project_id) REFERENCES dependency_projects(id) ON DELETE CASCADE)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS discussion_analyses ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "package_name TEXT NOT NULL, "
                "repository TEXT NOT NULL, "
                "discussions_reviewed INTEGER NOT NULL, "
                "findings_json TEXT NOT NULL, "
                "checked_at TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS discussion_analyses_package_time "
                "ON discussion_analyses(package_name, checked_at)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS discussion_agent_runs ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "package_name TEXT NOT NULL, "
                "repository TEXT NOT NULL, "
                "summary TEXT NOT NULL, "
                "recommendation TEXT NOT NULL, "
                "tools_json TEXT NOT NULL, "
                "provider TEXT NOT NULL, "
                "model TEXT NOT NULL, "
                "latency_ms INTEGER NOT NULL, "
                "checked_at TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS discussion_agent_runs_package_time "
                "ON discussion_agent_runs(package_name, checked_at)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS quota_usage ("
                "day TEXT NOT NULL, action TEXT NOT NULL, scope TEXT NOT NULL, subject TEXT NOT NULL, "
                "used INTEGER NOT NULL CHECK (used >= 0), "
                "PRIMARY KEY(day, action, scope, subject))"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS scheduled_checks ("
                "package_name TEXT PRIMARY KEY COLLATE NOCASE, "
                "status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, "
                "next_attempt REAL NOT NULL DEFAULT 0, last_error TEXT)"
            )
            connection.executemany(
                "INSERT OR IGNORE INTO tracked_packages(package_name, added_at) VALUES (?, ?)",
                # A serverless database is per instance and short lived, so it starts empty.
                [(name, datetime.now(timezone.utc).isoformat())
                 for name in (() if config.serverless() else config.STARTER_PACKAGES)],
            )
            connection.commit()
        finally:
            connection.close()


@contextmanager
def database():
    connection = connect_db()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def enrich_package_row(
    connection: sqlite3.Connection,
    package_name: str,
    added_at: str | None = None,
) -> dict[str, Any]:
    recent = connection.execute(
        "SELECT repository, score, level, checked_at FROM snapshots "
        "WHERE lower(package_name) = lower(?) ORDER BY checked_at DESC LIMIT 2",
        (package_name,),
    ).fetchall()
    latest = recent[0] if recent else None
    previous_score = recent[1]["score"] if len(recent) > 1 else None
    score = latest["score"] if latest else None
    item: dict[str, Any] = {
        "package_name": package_name,
        "repository": latest["repository"] if latest else None,
        "score": score,
        "previous_score": previous_score,
        "score_delta": (
            score - previous_score
            if (score is not None and previous_score is not None)
            else None
        ),
        "level": latest["level"] if latest else None,
        "checked_at": latest["checked_at"] if latest else None,
        "alert": package_alert(score, previous_score),
    }
    if added_at is not None:
        item["added_at"] = added_at
    return item
