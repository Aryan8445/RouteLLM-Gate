from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
from typing import Iterator, Optional

from .config import DB_PATH
from .schemas import RequestTrace, TeamConfig

_LOCK = threading.RLock()
_INITIALIZED_DB: Optional[str] = None

DEFAULT_TEAMS = [
    ("platform-core", "Platform Core", "sk-gate-platform-01", 25.0, 0.0, 60, 12, "all"),
    ("product-search", "Product Search", "sk-gate-search-02", 8.0, 0.0, 30, 6, "fast"),
    ("eval-ci", "Eval CI Runner", "sk-gate-eval-03", 0.015, 0.0, 20, 4, "all"),
]


def _ensure_schema() -> None:
    global _INITIALIZED_DB
    target = str(DB_PATH)
    if _INITIALIZED_DB == target and DB_PATH.exists():
        return
    with _LOCK:
        if _INITIALIZED_DB == target and DB_PATH.exists():
            return
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(target, timeout=15.0, check_same_thread=False)
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA busy_timeout=15000;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS teams (
                    team_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    api_key TEXT UNIQUE NOT NULL,
                    monthly_budget_usd REAL NOT NULL,
                    spent_usd REAL NOT NULL DEFAULT 0.0,
                    rpm_limit INTEGER NOT NULL,
                    burst_capacity INTEGER NOT NULL,
                    allowed_tier TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS traces (
                    trace_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    team_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_traces_ts ON traces(timestamp DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_traces_team_ts ON traces(team_id, timestamp DESC)")
            for row in DEFAULT_TEAMS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO teams
                    (team_id, display_name, api_key, monthly_budget_usd, spent_usd, rpm_limit, burst_capacity, allowed_tier)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    row,
                )
            conn.commit()
        finally:
            conn.close()
        _INITIALIZED_DB = target


@contextlib.contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    _ensure_schema()
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    _ensure_schema()


def list_teams() -> list[TeamConfig]:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM teams ORDER BY team_id ASC").fetchall()
    return [TeamConfig(**dict(r)) for r in rows]


def get_team_by_key(api_key: str) -> Optional[TeamConfig]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM teams WHERE api_key = ?", (api_key,)).fetchone()
    return TeamConfig(**dict(row)) if row else None


def get_team(team_id: str) -> Optional[TeamConfig]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM teams WHERE team_id = ?", (team_id,)).fetchone()
    return TeamConfig(**dict(row)) if row else None


def add_team_spend(team_id: str, amount_usd: float) -> None:
    if amount_usd <= 0:
        return
    with _LOCK:
        with _connect() as conn:
            conn.execute(
                "UPDATE teams SET spent_usd = MAX(0.0, ROUND(spent_usd + ?, 6)) WHERE team_id = ?",
                (amount_usd, team_id),
            )


def reserve_team_budget(team_id: str, reserve_usd: float) -> bool:
    amount = max(0.000001, reserve_usd)
    with _LOCK:
        with _connect() as conn:
            cur = conn.execute(
                """
                UPDATE teams
                SET spent_usd = ROUND(spent_usd + ?, 6)
                WHERE team_id = ? AND (spent_usd < monthly_budget_usd)
                """,
                (amount, team_id),
            )
            return cur.rowcount == 1


def reconcile_team_spend(team_id: str, reserved_usd: float, actual_usd: float) -> None:
    delta = actual_usd - max(0.000001, reserved_usd)
    with _LOCK:
        with _connect() as conn:
            conn.execute(
                "UPDATE teams SET spent_usd = MAX(0.0, ROUND(spent_usd + ?, 6)) WHERE team_id = ?",
                (delta, team_id),
            )


def update_team(
    team_id: str,
    monthly_budget_usd: Optional[float] = None,
    rpm_limit: Optional[int] = None,
    burst_capacity: Optional[int] = None,
    reset_spend: bool = False,
) -> Optional[TeamConfig]:
    with _LOCK:
        with _connect() as conn:
            row = conn.execute("SELECT * FROM teams WHERE team_id = ?", (team_id,)).fetchone()
            if not row:
                return None
            budget = monthly_budget_usd if monthly_budget_usd is not None else row["monthly_budget_usd"]
            rpm = rpm_limit if rpm_limit is not None else row["rpm_limit"]
            burst = burst_capacity if burst_capacity is not None else row["burst_capacity"]
            spent = 0.0 if reset_spend else row["spent_usd"]
            conn.execute(
                "UPDATE teams SET monthly_budget_usd=?, spent_usd=?, rpm_limit=?, burst_capacity=? WHERE team_id=?",
                (budget, spent, rpm, burst, team_id),
            )
    return get_team(team_id)


def record_trace(trace: RequestTrace) -> None:
    with _LOCK:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO traces (trace_id, timestamp, team_id, payload_json) VALUES (?, ?, ?, ?)",
                (trace.trace_id, trace.timestamp, trace.team_id, trace.model_dump_json()),
            )


def list_traces(limit: int = 60, team_id: Optional[str] = None) -> list[RequestTrace]:
    with _connect() as conn:
        if team_id:
            rows = conn.execute(
                "SELECT payload_json FROM traces WHERE team_id = ? ORDER BY timestamp DESC LIMIT ?",
                (team_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT payload_json FROM traces ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [RequestTrace.model_validate(json.loads(r["payload_json"])) for r in rows]


def clear_traces() -> None:
    with _LOCK:
        with _connect() as conn:
            conn.execute("DELETE FROM traces")
