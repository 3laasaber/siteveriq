"""Everything a scan found is counted once, with how it ended. What was not tried never looks like a pass."""

from dataclasses import replace

import pytest

from siteveriq import ledger
from siteveriq.agent.runner import Account, AgentRun

from .test_agent_run import Scripted, scan  # noqa: F401  (fixture)
from .test_read_only import live_site  # noqa: F401  (fixture)


def rows(events):
    return {r["group"]: r for r in ledger.read(events)["rows"]}


def test_each_thing_is_counted_once_and_a_proved_problem_stays_one():
    book = ledger.Ledger()
    book.put("forms", "a", "problem")
    book.put("forms", "a", "ok")
    book.put("forms", "b", "untried", "max_steps")
    book.put("forms", "b", "ok")
    book.put("forms", "c", "blocked", "read_only", "Send", "http://x.test/")
    got = rows([{"data": {"tried": book.data()}}])["forms"]
    assert got["total"] == 3 and got["results"] == {"problem": 1, "ok": 1, "blocked": 1}
    assert got["reasons"] == [{"result": "blocked", "why": "read_only", "n": 1}]
    with pytest.raises(AssertionError):
        book.put("forms", "d", "passed")


def test_the_list_is_bounded_and_says_how_many_are_missing():
    book = ledger.Ledger()
    for i in range(200):
        book.put("pages", str(i), "untried", "max_seconds")
    data = book.data()
    assert data["rows"][0]["total"] == 200 and len(data["items"]) == ledger.MAX_ITEMS and data["more"] == 200 - ledger.MAX_ITEMS


def test_an_old_scan_has_no_invented_numbers():
    assert ledger.read([{"data": {}}]) is None
    assert ledger.read([{"data": {"tried": {"version": 99, "rows": [], "items": [], "more": 0}}}]) is None


def test_every_word_exists_in_both_languages():
    for table in (ledger.GROUPS, ledger.RESULTS, ledger.WHY):
        assert all(len(v) == 2 and all(v) and v[0] != v[1] for v in table.values())
    assert set(ledger.GROUP_OF.values()) <= set(ledger.GROUPS)


def adds_up(got):
    assert all(sum(r["results"].values()) == r["total"] for r in got.values())


@pytest.mark.browser
def test_a_live_site_counts_its_forms_as_not_allowed(live_site, scan):  # noqa: F811
    make, _, db = live_site
    run = make(lab=False)
    run.run()
    got = rows(db.events(run.run_id))
    adds_up(got)
    assert got["forms"]["results"] == {"blocked": 1} and got["forms"]["reasons"][0]["why"] == "read_only"
    _, _, _, db, ctx = scan(Scripted(), lab=False)  # the same with the agent
    got = rows(db.events(ctx.run_id))
    adds_up(got)
    assert set(got["forms"]["results"]) == {"blocked"} and got["forms"]["total"] >= 2


@pytest.mark.browser
def test_what_a_short_scan_did_not_reach_is_told(scan):  # noqa: F811
    _, _, _, db, ctx = scan(Scripted(), steps=5, accounts=[Account("ghost", "nobody", "wrong-secret-pw")])
    got = rows(db.events(ctx.run_id))
    adds_up(got)
    left = [x for r in got.values() for x in r["reasons"] if x["result"] == "untried"]
    assert sum(x["n"] for x in left) > 0 and {x["why"] for x in left} <= {"max_steps"}


@pytest.mark.browser
def test_the_agent_counts_proved_problems_and_who_signed_in(scan, monkeypatch):  # noqa: F811
    original = AgentRun.sign_in
    monkeypatch.setattr(AgentRun, "sign_in", lambda self, a: original(self, replace(a, login_url=self.target.origin + "/login")))
    _, findings, _, db, ctx = scan(Scripted(), accounts=[Account("admin", "admin", "admin-secret-pw"), Account("ghost", "nobody", "wrong-secret-pw")])
    got = rows(db.events(ctx.run_id))
    adds_up(got)
    assert any(f["kind"].startswith("agent_") for f in findings)
    assert sum(r["results"].get("problem", 0) for g, r in got.items() if g not in ("pages", "links", "goals")) >= 1
    assert got["accounts"]["results"] == {"ok": 2, "stopped": 1} and got["accounts"]["reasons"] == [{"result": "stopped", "why": "no_sign_in", "n": 1}]
