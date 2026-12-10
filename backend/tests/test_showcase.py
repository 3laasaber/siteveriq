"""The public live demo (/api/showcase): opt-in, one seeded run only, nothing private, verified screenshots only."""

import hashlib
import json
import time
from dataclasses import replace

from fastapi.testclient import TestClient

from siteveriq.api import create_app
from siteveriq.budget import BudgetLimits

from .conftest import tenant_client


def _run_with_evidence(app, org_id: str, user_id: str, tag: str) -> str:
    db, s = app.state.db, app.state.settings
    run_id = db.create_run(org_id=org_id, created_by=user_id, target_url="http://127.0.0.1:8100/",
                           origin="http://127.0.0.1:8100", planner="heuristic",
                           limits=BudgetLimits(max_steps=10, max_seconds=60, max_ai_cost_usd=0.0))
    db.update_run(run_id, status="completed", stop_reason="no_more_actions", started_at=time.time(),
                  finished_at=time.time(), usage={"steps": 2, "browser_seconds": 3.5, "ai_cost_usd": 0.0,
                                                  "secret_internal": "x"})
    art = s.data_dir / "artifacts" / run_id
    art.mkdir(parents=True)
    for i in (1, 2):
        data = f"{tag}-jpeg-{i}".encode()
        (art / f"step-00{i}.jpg").write_bytes(data)
        db.add_step(run_id, {"idx": i, "action": {"type": "goto"}, "planner": "heuristic", "rationale": "r",
                             "outcome": {"ok": True, "kind": "navigate", "passed_checks": ["a"], "new_findings": 1},
                             "url": f"http://127.0.0.1:8100/cart?item={i}", "status_code": 200,
                             "screenshot": f"step-00{i}.jpg",
                             "screenshot_sha256": hashlib.sha256(data).hexdigest(),
                             "started_at": time.time(), "duration_ms": 100})
    db.upsert_finding(run_id, {"fingerprint": f"fp-{tag}", "kind": "business_logic_subtotal", "severity": "high",
                               "title": "Cart subtotal wrong", "detail": "d", "url": "http://127.0.0.1:8100/cart",
                               "step_idx": 1, "evidence": {"expected": "25.00", "actual": "12.50",
                                                           "form_values": {"email": "typed@example.test"}}})
    return run_id


def _setup(settings, showcase=True):
    app = create_app(replace(settings, showcase=showcase, dev_outbox=True))
    owner = tenant_client(app, "showcase-owner@example.test", org="Showcase Org")
    me = owner.get("/api/auth/me").json()
    user = app.state.db.user_by_email("showcase-owner@example.test")
    run_id = _run_with_evidence(app, me["org"]["id"], user["id"], "a")
    other = tenant_client(app, "other-owner@example.test", org="Other Org")
    other_user = app.state.db.user_by_email("other-owner@example.test")
    other_run = _run_with_evidence(app, other.get("/api/auth/me").json()["org"]["id"], other_user["id"], "b")
    (app.state.settings.data_dir / "demo-seeded.json").write_text(json.dumps({"run_id": run_id, "monitor_id": ""}))
    return app, run_id, other_run


def test_showcase_is_off_unless_enabled(settings):
    app, _, _ = _setup(settings, showcase=False)
    c = TestClient(app)
    assert c.get("/api/showcase").status_code == 404
    assert c.get("/api/showcase/artifacts/step-001.jpg").status_code == 404
    assert c.get("/api/health").json()["showcase"] is False


def test_showcase_needs_a_recorded_demo(settings):
    app = create_app(replace(settings, showcase=True))
    assert TestClient(app).get("/api/showcase").status_code == 404


def test_showcase_serves_only_the_seeded_run_without_private_data(settings):
    app, run_id, other_run = _setup(settings)
    c = TestClient(app)  # anonymous
    r = c.get("/api/showcase")
    assert r.status_code == 200
    body = r.json()
    raw = json.dumps(body)
    # Nothing that identifies people, organizations or rows; no submitted form values; no unknown usage keys.
    for leak in ("@", "Showcase Org", "Other Org", run_id, other_run, "typed@", "form_values", "secret_internal"):
        assert leak not in raw, leak
    assert body["source"] == "synthetic-demo-shop"
    assert body["run"]["status"] == "completed" and body["run"]["usage"]["steps"] == 2
    assert [s["path"] for s in body["steps"]] == ["/cart?item=1", "/cart?item=2"]
    assert body["evidence"] == {"screenshots": 2, "intact": 2}
    assert body["findings"][0]["evidence"] == {"expected": "25.00", "actual": "12.50"}
    assert body["trial"]["runs"] >= 1


def test_showcase_screenshots_are_hash_checked_and_scoped(settings):
    app, run_id, other_run = _setup(settings)
    c = TestClient(app)
    ok = c.get("/api/showcase/artifacts/step-001.jpg")
    assert ok.status_code == 200 and ok.content == b"a-jpeg-1"
    for bad in ("..%2Fsiteveriq.sqlite3", "step-009.jpg", "demo-seeded.json", "x.svg"):
        assert c.get(f"/api/showcase/artifacts/{bad}").status_code == 404, bad
    # A tampered file is neither served nor counted as intact.
    (app.state.settings.data_dir / "artifacts" / run_id / "step-002.jpg").write_bytes(b"changed")
    assert c.get("/api/showcase/artifacts/step-002.jpg").status_code == 404
    body = c.get("/api/showcase").json()
    assert body["evidence"] == {"screenshots": 2, "intact": 1}
    assert body["steps"][1]["screenshot"] is None
    # The other organization's run stays private even though its files have the same names.
    assert c.get(f"/api/runs/{other_run}").status_code == 401


def test_session_endpoint_is_quiet_when_signed_out(settings):
    app = create_app(settings)
    anon = TestClient(app)
    assert anon.get("/api/auth/session").json() == {"me": None}
    owner = tenant_client(app, "session@example.test")
    me = owner.get("/api/auth/session").json()["me"]
    assert me["user"]["email"] == "session@example.test"
