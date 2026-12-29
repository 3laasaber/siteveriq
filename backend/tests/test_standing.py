"""Six words for where a problem stands. Each may be said only with its reason."""
import pytest

from siteveriq import standing
from siteveriq.api import create_app
from siteveriq.budget import BudgetLimits

from .conftest import tenant_client

HOME = "https://example.com/"


@pytest.fixture
def world(settings):
    app = create_app(settings)
    c, other = tenant_client(app, "a@example.com"), tenant_client(app, "b@example.com")
    db, org = app.state.db, c.get("/api/auth/me").json()["org"]["id"]
    clock = iter(range(1000, 9000, 10))

    def scan(found=(), pages=("/cart",), planner="agent", status="completed", target=HOME, **agent):
        """`found`: (fingerprint, page) or with a proof."""
        rid = db.create_run(org_id=org, created_by="u", target_url=target, origin="https://example.com", planner=planner, limits=BudgetLimits(5, 60, 0))
        db._exec("UPDATE runs SET created_at=? WHERE id=?", (next(clock), rid))
        for i, p in enumerate(pages, 1):
            db.add_step(rid, {"idx": i, "action": {"type": "click", "label": "Add", "role": None} if p.startswith("+") else {"type": "visit"}, "planner": planner, "rationale": "",
                              "outcome": {}, "url": f"https://example.com{p.lstrip('+')}", "status_code": 200, "screenshot": None, "screenshot_sha256": None, "started_at": 0, "duration_ms": 1})
        for fp, page, *proof in found:
            db.upsert_finding(rid, {"fingerprint": fp, "kind": "js_error", "severity": "high", "title": fp, "detail": "", "url": f"https://example.com{page.lstrip('+')}",
                                    "step_idx": pages.index(page) + 1, "evidence": {"proof": proof[0] if proof else "reproduced"}})
        db.update_run(rid, status=status, **({"agent": agent} if agent else {}))
        return rid

    def look(rid, fp, verdict):
        x = db.create_run(org_id=org, created_by="u", target_url=HOME + "cart", origin="https://example.com", planner="recheck", limits=BudgetLimits(2, 60, 0), recheck=(rid, fp))
        db.update_run(x, status="completed", usage={"recheck": {"verdict": verdict, "reason": "x"}})

    def words(rid):
        return {f["fingerprint"]: f["standing"] for f in c.get(f"/api/runs/{rid}").json()["findings"]}
    return type("World", (), {"c": c, "other": other, "scan": staticmethod(scan), "look": staticmethod(look), "words": staticmethod(words), "db": db, "org": org})


def test_proof_decides_between_confirmed_and_suspected(world):
    assert world.words(world.scan([("a", "/cart"), ("b", "/cart", "ai_reviewed"), ("c", "/cart", "measured")])) == {"a": "confirmed", "b": "suspected", "c": "confirmed"}


def test_fixed_needs_a_second_look_that_found_nothing(world):
    rid = world.scan([("a", "/cart"), ("b", "/cart")])
    world.look(rid, "a", "closed")
    world.look(rid, "b", "unclear")
    assert world.words(rid) == {"a": "fixed", "b": "confirmed"}


def test_a_regression_was_shown_to_be_gone(world):
    bug = [("a", "/cart")]
    first = world.scan(bug)
    assert world.words(first) == {"a": "confirmed"}
    assert world.words(world.scan(bug)) == {"a": "confirmed"}  # it was there all the time
    world.scan([], pages=("/about",))
    assert world.words(world.scan(bug)) == {"a": "confirmed"}  # the scan between them never opened that page
    world.scan([], status="failed")
    assert world.words(world.scan(bug)) == {"a": "confirmed"}  # nor does a scan that broke off say anything
    world.scan([], planner="heuristic")
    assert world.words(world.scan(bug)) == {"a": "confirmed"}  # or one that looks for other things
    world.scan([])
    back = world.scan(bug)
    assert world.words(back) == {"a": "regression"} and world.words(first) == {"a": "confirmed"}


def test_a_problem_that_a_check_closed_is_a_regression_when_it_returns(world):
    rid = world.scan([("a", "/cart")])
    world.look(rid, "a", "closed")
    assert world.words(world.scan([("a", "/cart")])) == {"a": "regression"}


def test_what_was_done_on_the_page_must_be_the_same(world):
    world.scan([("a", "+/cart")], pages=("+/cart",))
    world.scan([], pages=("/cart",))  # opened, but the button was not used
    assert world.words(world.scan([("a", "+/cart")], pages=("+/cart",))) == {"a": "confirmed"}
    world.scan([], pages=("+/cart",))
    assert world.words(world.scan([("a", "+/cart")], pages=("+/cart",))) == {"a": "regression"}


def test_a_person_can_call_it_no_problem_and_take_that_back(world):
    c, rid = world.c, world.scan([("a", "/cart"), ("b", "/cart")])
    at = f"/api/runs/{rid}/findings/a/mark"
    assert c.put(at, json={"false_positive": True}).status_code == 400  # not without a reason
    assert c.put(f"/api/runs/{rid}/findings/nope/mark", json={"false_positive": True, "note": "x"}).status_code == 404
    score = c.get(f"/api/runs/{rid}").json()["score"]
    r = c.put(at, json={"false_positive": True, "note": "This is how we sell"})
    assert r.json()["standing"] == "false_positive" and r.json()["mark"]["note"] == "This is how we sell"
    assert world.words(rid) == {"a": "false_positive", "b": "confirmed"}
    assert c.get(f"/api/runs/{rid}").json()["score"] == score  # nobody can mark a better score
    assert c.get(f"/api/runs/{rid}/fix-prompt").json()["count"] == 1
    assert world.words(world.scan([("a", "/cart")])) == {"a": "false_positive"}  # it holds for the next scan
    assert {e["action"] for e in c.get("/api/audit").json()["events"]} >= {"finding.false_positive"}
    assert {f["fingerprint"]: f["standing"] for f in c.get(f"/api/runs/{rid}/report.json").json()["findings"]} == {"a": "false_positive", "b": "confirmed"}
    c.put(at, json={"false_positive": True, "note": "<b>sale</b>"})
    page = c.get(f"/api/runs/{rid}/report-pro.html").text
    assert "Not a problem" in page and "Your team said" in page and "&lt;b&gt;sale" in page and "<b>sale" not in page
    assert "ليست مشكلة" in c.get(f"/api/runs/{rid}/report-pro.html?lang=ar").text
    assert c.put(at, json={"false_positive": False}).json() == {"standing": "confirmed", "mark": None}


def test_a_mark_belongs_to_one_organization(world):
    rid = world.scan([("a", "/cart")])
    assert world.other.put(f"/api/runs/{rid}/findings/a/mark", json={"false_positive": True, "note": "x"}).status_code == 404
    world.c.put(f"/api/runs/{rid}/findings/a/mark", json={"false_positive": True, "note": "x"})
    assert world.db.marks("another", "https://example.com") == {} and world.db.marks(world.org, "https://example.org") == {}


def test_suspicions_say_why_they_are_no_findings(world):
    s = {"id": "s", "title": "t", "expected": "", "observed": "", "severity": "low", "reason": ""}
    rid = world.scan([], suspects=[{**s, "status": st, "why": why} for st, why in (("suspected", "opinion"), ("suspected", "not_again"), ("suspected", "not_checked"), ("rejected", "not_sure"))]
                     + [{**s, "status": "suspected"}])
    got = [x["standing"] for x in world.c.get(f"/api/runs/{rid}").json()["agent"]["suspects"]]
    assert got == ["suspected", "unverified", "unverified", "false_positive", "unverified"] and set(got) <= set(standing.STANDINGS)
