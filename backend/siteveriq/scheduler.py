"""Scheduled scans: stores the schedules, and a background thread starts the ones that are due.

Starting goes through the same function as a manual scan (api.py), so ownership, scope, plan and capacity are
checked again every time.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from typing import Any

log = logging.getLogger(__name__)

_db = None


def init(db_module: Any) -> None:
    global _db
    _db = db_module
    _db.conn().execute("""
        CREATE TABLE IF NOT EXISTS scan_schedules (
            id TEXT PRIMARY KEY,
            org_id TEXT NOT NULL,
            domain TEXT NOT NULL,
            cron_expr TEXT NOT NULL,
            next_run REAL NOT NULL,
            enabled INTEGER DEFAULT 1,
            scan_config TEXT DEFAULT '{}',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
    """)
    have = {r[1] for r in _db.conn().execute("PRAGMA table_info(scan_schedules)").fetchall()}
    for col in ("last_run_id", "last_error"):
        if col not in have:
            _db.conn().execute(f"ALTER TABLE scan_schedules ADD COLUMN {col} TEXT")
    _db.conn().execute("""
        CREATE INDEX IF NOT EXISTS idx_sched_next ON scan_schedules (enabled, next_run)
    """)
    _db.conn().commit()


def create_schedule(
    org_id: str,
    domain: str,
    cron_expr: str,
    scan_config: dict | None = None,
) -> dict:
    """Create a new scan schedule. Returns the schedule record."""
    sid = uuid.uuid4().hex[:16]
    now = time.time()
    next_run = _next_run_from_cron(cron_expr, now)
    row = {
        "id": sid,
        "org_id": org_id,
        "domain": domain,
        "cron_expr": cron_expr,
        "next_run": next_run,
        "enabled": True,
        "scan_config": scan_config or {},
        "created_at": now,
        "updated_at": now,
    }
    _db.conn().execute(
        "INSERT INTO scan_schedules (id, org_id, domain, cron_expr, next_run, enabled, scan_config, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)",
        (sid, org_id, domain, cron_expr, next_run, json.dumps(scan_config or {}), now, now),
    )
    _db.conn().commit()
    return row


def list_schedules(org_id: str) -> list[dict]:
    rows = _db.conn().execute(
        "SELECT id, domain, cron_expr, next_run, enabled, scan_config, created_at, last_run_id, last_error FROM scan_schedules WHERE org_id = ? ORDER BY created_at DESC",
        (org_id,),
    ).fetchall()
    return [
        {
            "id": r[0], "domain": r[1], "cron_expr": r[2],
            "next_run": r[3], "enabled": bool(r[4]),
            "scan_config": json.loads(r[5] or "{}"), "created_at": r[6],
            "last_run_id": r[7], "last_error": r[8],
        }
        for r in rows
    ]


def update_schedule(schedule_id: str, org_id: str, **updates) -> bool:
    sets = []
    params = []
    for key in ("cron_expr", "enabled", "scan_config"):
        if key in updates:
            val = updates[key]
            if key == "scan_config":
                val = json.dumps(val)
            if key == "enabled":
                val = int(val)
            sets.append(f"{key} = ?")
            params.append(val)
    if "cron_expr" in updates:
        next_run = _next_run_from_cron(updates["cron_expr"], time.time())
        sets.append("next_run = ?")
        params.append(next_run)
    sets.append("updated_at = ?")
    params.append(time.time())
    params.extend([schedule_id, org_id])
    n = _db.conn().execute(
        f"UPDATE scan_schedules SET {', '.join(sets)} WHERE id = ? AND org_id = ?",
        params,
    ).rowcount
    _db.conn().commit()
    return n > 0


def delete_schedule(schedule_id: str, org_id: str) -> bool:
    n = _db.conn().execute(
        "DELETE FROM scan_schedules WHERE id = ? AND org_id = ?",
        (schedule_id, org_id),
    ).rowcount
    _db.conn().commit()
    return n > 0


def get_due_schedules(now: float | None = None) -> list[dict]:
    """Return schedules that are due to run. Called by the background tick."""
    now = now or time.time()
    rows = _db.conn().execute(
        "SELECT id, org_id, domain, cron_expr, scan_config FROM scan_schedules WHERE enabled = 1 AND next_run <= ?",
        (now,),
    ).fetchall()
    return [
        {"id": r[0], "org_id": r[1], "domain": r[2], "cron_expr": r[3], "scan_config": json.loads(r[4] or "{}")}
        for r in rows
    ]


def mark_run(schedule_id: str, cron_expr: str) -> None:
    """After running a scheduled scan, advance next_run."""
    next_run = _next_run_from_cron(cron_expr, time.time())
    _db.conn().execute(
        "UPDATE scan_schedules SET next_run = ?, updated_at = ? WHERE id = ?",
        (next_run, time.time(), schedule_id),
    )
    _db.conn().commit()


def record_result(schedule_id: str, run_id: str | None, error: str | None) -> None:
    """What the last firing did: the scan it started, or why it did not start."""
    _db.conn().execute("UPDATE scan_schedules SET last_run_id = COALESCE(?, last_run_id), last_error = ? WHERE id = ?",
                       (run_id, error, schedule_id))
    _db.conn().commit()


def started(run_id: str) -> bool:
    """Did a schedule start this scan?"""
    return _db.conn().execute("SELECT 1 FROM scan_schedules WHERE last_run_id = ?", (run_id,)).fetchone() is not None


def start(run_due, every_s: float = 60.0) -> threading.Event:
    """Call ``run_due`` every minute. Schedules missed while the computer was off start once, not once per miss."""
    stop = threading.Event()

    def loop() -> None:
        while not stop.wait(every_s):
            try:
                run_due()
            except Exception:
                log.exception("schedule tick failed")

    threading.Thread(target=loop, daemon=True, name="ironeye-schedules").start()
    return stop


def _next_run_from_cron(cron_expr: str, after: float) -> float:
    """Simple cron-like interval parser.

    Supports: "every Nh" (every N hours), "every Nd" (every N days),
    "daily HH:MM" (daily at a specific time UTC).
    For production, replace with a proper cron library.
    """
    cron_expr = cron_expr.strip().lower()
    if cron_expr.startswith("every "):
        part = cron_expr[6:].strip()
        if part.endswith("h"):
            hours = int(part[:-1])
            return after + hours * 3600
        if part.endswith("d"):
            days = int(part[:-1])
            return after + days * 86400
        if part.endswith("m"):
            minutes = int(part[:-1])
            return after + minutes * 60
    if cron_expr.startswith("daily "):
        hm = cron_expr[6:].strip()
        h, m = (int(x) for x in hm.split(":"))
        import datetime
        dt = datetime.datetime.fromtimestamp(after, tz=datetime.timezone.utc)
        target = dt.replace(hour=h, minute=m, second=0, microsecond=0)
        if target.timestamp() <= after:
            target += datetime.timedelta(days=1)
        return target.timestamp()
    return after + 86400
