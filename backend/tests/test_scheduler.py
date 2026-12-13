"""Tests for Phase 4 scan scheduler."""
import sqlite3
import time
from types import SimpleNamespace
from siteveriq import scheduler


def _mock_db():
    conn = sqlite3.connect(":memory:")
    return SimpleNamespace(conn=lambda: conn)


def test_create_and_list():
    db = _mock_db()
    scheduler.init(db)
    s = scheduler.create_schedule("org1", "example.com", "every 24h")
    assert s["id"]
    assert s["domain"] == "example.com"
    schedules = scheduler.list_schedules("org1")
    assert len(schedules) == 1
    assert schedules[0]["domain"] == "example.com"


def test_update_schedule():
    db = _mock_db()
    scheduler.init(db)
    s = scheduler.create_schedule("org1", "example.com", "every 24h")
    ok = scheduler.update_schedule(s["id"], "org1", cron_expr="every 12h")
    assert ok
    schedules = scheduler.list_schedules("org1")
    assert schedules[0]["cron_expr"] == "every 12h"


def test_delete_schedule():
    db = _mock_db()
    scheduler.init(db)
    s = scheduler.create_schedule("org1", "example.com", "every 24h")
    ok = scheduler.delete_schedule(s["id"], "org1")
    assert ok
    assert scheduler.list_schedules("org1") == []


def test_due_schedules():
    db = _mock_db()
    scheduler.init(db)
    scheduler.create_schedule("org1", "example.com", "every 1h")
    # The schedule's next_run is ~1h from now, so nothing due now
    due = scheduler.get_due_schedules()
    assert len(due) == 0
    # But if we check far in the future, it's due
    due = scheduler.get_due_schedules(time.time() + 7200)
    assert len(due) == 1


def test_mark_run_advances_next():
    db = _mock_db()
    scheduler.init(db)
    s = scheduler.create_schedule("org1", "example.com", "every 1h")
    old_next = s["next_run"]
    scheduler.mark_run(s["id"], "every 1h")
    schedules = scheduler.list_schedules("org1")
    assert schedules[0]["next_run"] >= old_next


def test_cron_daily():
    # daily 03:00 should be in the future
    next_run = scheduler._next_run_from_cron("daily 03:00", time.time())
    assert next_run > time.time()
