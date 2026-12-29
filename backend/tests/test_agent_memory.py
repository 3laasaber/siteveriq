"""Learning: answers are reused for the same page only, per organization, and not for ever."""

from siteveriq.agent.memory import MIN_RUNS, REUSE, Memory
from siteveriq.db import Database

TEXT = "Welcome to the shop with red mugs blue mugs lamps chairs tables and free delivery from fifty"


def test_reuse_changes_and_expiry(tmp_path):
    db = Database(tmp_path / "a.sqlite")
    m = Memory(db, "org-a", "https://shop.example", "model-1", "en", "")
    assert m.recall("page", "home", text=TEXT) is None
    m.keep("page", {"tests": [1]}, "home", text=TEXT)
    assert m.recall("page", "home", text=TEXT) == {"tests": [1]}
    assert m.recall("page", "other", text=TEXT) is None
    assert m.recall("page", "home", text="Site closed for maintenance") is None  # the page says something else now
    assert Memory(db, "org-b", "https://shop.example", "model-1", "en", "").recall("page", "home", text=TEXT) is None
    assert Memory(db, "org-a", "https://shop.example", "model-2", "en", "").recall("page", "home", text=TEXT) is None
    used = 1
    while m.recall("page", "home", text=TEXT):
        used += 1
    assert used == REUSE  # then the model looks again


def test_kinds_of_test_that_prove_problems_move_up(tmp_path):
    m = Memory(Database(tmp_path / "a.sqlite"), "o", "https://x.example", "m", "en", "")
    for i in range(MIN_RUNS):
        m.learned("search", False)
        m.learned("click", False)
        if i % 4 == 0:
            m.learned("search", True)
    assert m.head_start() == {"search": 14, "click": 0}


def test_removing_a_domain_removes_what_was_learned_about_it(tmp_path):
    db = Database(tmp_path / "a.sqlite")
    for origin in ("https://shop.example", "https://shop.example.org"):
        Memory(db, "o", origin, "m", "en", "").keep("page", 1, "home")
    db._exec("PRAGMA foreign_keys=OFF")
    cols = {r[1]: r for r in db._exec("PRAGMA table_info(domains)").fetchall()}
    need = {c: "x" for c, r in cols.items() if r[3] and r[4] is None}
    need |= {"id": "d1", "org_id": "o", "hostname": "shop.example"}
    db._exec(f"INSERT INTO domains ({','.join(need)}) VALUES ({','.join('?' * len(need))})", tuple(need.values()))
    assert db.delete_domain("o", "d1")
    assert [r[0] for r in db._exec("SELECT origin FROM agent_memory").fetchall()] == ["https://shop.example.org"]
