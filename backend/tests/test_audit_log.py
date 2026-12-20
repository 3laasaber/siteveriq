"""Tests for Phase 4 audit logging."""
import sqlite3
from types import SimpleNamespace
from siteveriq import audit


def _mock_db():
    conn = sqlite3.connect(":memory:")
    return SimpleNamespace(conn=lambda: conn)


def test_init_creates_table():
    db = _mock_db()
    audit.init(db)
    tables = db.conn().execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    assert ("audit_log",) in tables


def test_log_and_query():
    db = _mock_db()
    audit.init(db)
    eid = audit.log_event(
        audit.SCAN_STARTED,
        org_id="org1",
        user_id="u1",
        resource_type="scan",
        resource_id="run1",
        detail="target=example.com",
        ip="1.2.3.4",
    )
    assert eid
    events = audit.query("org1")
    assert len(events) == 1
    assert events[0]["action"] == "scan.started"
    assert events[0]["user_id"] == "u1"


def test_query_filter_action():
    db = _mock_db()
    audit.init(db)
    audit.log_event(audit.SCAN_STARTED, org_id="org1")
    audit.log_event(audit.USER_LOGIN, org_id="org1")
    events = audit.query("org1", action=audit.USER_LOGIN)
    assert len(events) == 1
    assert events[0]["action"] == "user.login"


def test_query_empty_org():
    db = _mock_db()
    audit.init(db)
    audit.log_event(audit.SCAN_STARTED, org_id="org1")
    events = audit.query("org2")
    assert events == []
