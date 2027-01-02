"""Phase 4 — Audit logging for security-relevant events.

Records who did what, when, and from where. Stored in the SQLite database
alongside other data, queryable via API for org admins.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

_db = None


def init(db_module: Any) -> None:
    """Call once at startup with the db module to create the audit table."""
    global _db
    _db = db_module
    db_module.conn().execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id TEXT PRIMARY KEY,
            ts REAL NOT NULL,
            org_id TEXT,
            user_id TEXT,
            action TEXT NOT NULL,
            resource_type TEXT,
            resource_id TEXT,
            detail TEXT,
            ip TEXT,
            user_agent TEXT
        )
    """)
    db_module.conn().execute("""
        CREATE INDEX IF NOT EXISTS idx_audit_org_ts ON audit_log (org_id, ts DESC)
    """)
    db_module.conn().commit()


def log_event(
    action: str,
    *,
    org_id: str | None = None,
    user_id: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    detail: str | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
) -> str:
    """Record an audit event. Returns the event id."""
    if _db is None:
        return ""
    eid = uuid.uuid4().hex[:16]
    _db.conn().execute(
        "INSERT INTO audit_log (id, ts, org_id, user_id, action, resource_type, resource_id, detail, ip, user_agent) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (eid, time.time(), org_id, user_id, action, resource_type, resource_id, detail, ip, user_agent),
    )
    _db.conn().commit()
    return eid


def query(
    org_id: str,
    *,
    action: str | None = None,
    user_id: str | None = None,
    since: float | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """Query audit log for an org. Returns list of events, newest first."""
    if _db is None:
        return []
    sql = "SELECT id, ts, user_id, action, resource_type, resource_id, detail, ip FROM audit_log WHERE org_id = ?"
    params: list = [org_id]
    if action:
        sql += " AND action = ?"
        params.append(action)
    if user_id:
        sql += " AND user_id = ?"
        params.append(user_id)
    if since:
        sql += " AND ts >= ?"
        params.append(since)
    sql += " ORDER BY ts DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    rows = _db.conn().execute(sql, params).fetchall()
    cols = ["id", "ts", "user_id", "action", "resource_type", "resource_id", "detail", "ip"]
    return [dict(zip(cols, r)) for r in rows]


# Action constants
SCAN_STARTED = "scan.started"
SCAN_COMPLETED = "scan.completed"
SCAN_DELETED = "scan.deleted"
DOMAIN_VERIFIED = "domain.verified"
DOMAIN_ADDED = "domain.added"
USER_LOGIN = "user.login"
USER_SIGNUP = "user.signup"
USER_INVITED = "user.invited"
TEAM_MEMBER_ADDED = "team.member_added"
TEAM_MEMBER_REMOVED = "team.member_removed"
SETTINGS_CHANGED = "settings.changed"
SCHEDULE_CREATED = "schedule.created"
SCHEDULE_DELETED = "schedule.deleted"
API_KEY_CREATED = "api_key.created"
API_KEY_REVOKED = "api_key.revoked"
NOTIFICATION_CONFIGURED = "notification.configured"
REPORT_GENERATED = "report.generated"
REPORT_DOWNLOADED = "report.downloaded"
