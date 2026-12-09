"""Regression: the shared SQLite connection must not mix rows between threads.

Before results were read inside the lock, concurrent session lookups and writes intermittently returned
another statement's row (seen in the browser suite as a TypeError in Database.session).
"""

import threading

from siteveriq.auth import new_session_token
from siteveriq.db import Database


def test_concurrent_reads_and_writes_never_mix_rows(tmp_path):
    db = Database(tmp_path / "c.sqlite3")
    ids = db.create_account(email="a@a.test", password_hash="x", display_name="A", org_name="Org")
    token, digest = new_session_token()
    db.create_session(digest, ids["user_id"], ids["org_id"], 3600)
    errors: list[BaseException] = []

    def reader():
        try:
            for _ in range(300):
                s = db.session(digest)
                assert s is not None and s["email"] == "a@a.test" and s["org_name"] == "Org"
                assert db.list_runs(ids["org_id"]) == []
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    def writer():
        try:
            for i in range(300):
                db.add_event("run-x", "info", f"event {i}", {"i": i})
                db.events("run-x")
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=reader) for _ in range(4)] + [threading.Thread(target=writer) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
