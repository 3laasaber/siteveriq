"""The public live demo (/api/showcase): off by default, synthetic only, nothing private, verified screenshots only.

Ported from PR #14 and adapted to the reconciled response, which has the same shape as the landing snapshot.
"""

import hashlib
import json
import time
from dataclasses import replace

from fastapi.testclient import TestClient

from siteveriq.api import create_app
from siteveriq.budget import BudgetLimits

from .conftest import tenant_client

SHOP = "127.0.0.1:8100"


def _run_with_evidence(app, org_id: str, user_id: str, tag: str, origin: str = f"http://{SHOP}") -> str:
    db, s = app.state.db, app.state.settings
    run_id = db.create_run(org_id=org_id, created_by=user_id, target_url=origin + "/", origin=origin,
                           planner="heuristic", limits=BudgetLimits(max_steps=10, max_seconds=60, max_ai_cost_usd=0.0))
    db.update_run(run_id, status="completed", stop_reason="no_more_actions", started_at=time.time(),
                  finished_at=time.time(), usage={"steps": 2, "pages_observed": 2, "browser_seconds": 3.5, "ai_cost_usd": 0.0,
                                                  "artifact_bytes": 2048, "secret_internal": "x"})
    art = s.data_dir / "artifacts" / run_id
    art.mkdir(parents=True)
    for i in (1, 2):
        data = f"{tag}-jpeg-{i}".encode()
        (art / f"step-00{i}.jpg").write_bytes(data)
        db.add_step(run_id, {"idx": i, "action": {"type": "goto"}, "planner": "heuristic", "rationale": "r",
                             "outcome": {"ok": True, "kind": "navigate", "passed_checks": ["a"], "new_findings": 1},
                             "url": f"{origin}/cart?item={i}", "status_code": 200,
                             "screenshot": f"step-00{i}.jpg", "screenshot_sha256": hashlib.sha256(data).hexdigest(),
                             "started_at": time.time(), "duration_ms": 100})
    db.upsert_finding(run_id, {"fingerprint": f"fp-{tag}", "kind": "business_logic_subtotal", "severity": "high",
                               "title": "Cart subtotal wrong", "detail": "d", "url": f"{origin}/cart",
                               "step_idx": 1, "evidence": {"expected": "25.00", "actual": "12.50",
                                                           "form_values": {"email": "typed@example.test"}}})
    db.upsert_finding(run_id, {"fingerprint": f"fp-500-{tag}", "kind": "form_submit_error", "severity": "high",
                               "title": "Form crashes", "detail": f"Submitting post {origin}/checkout returned HTTP 500 from {origin.split('//')[1]}.",
                               "url": f"{origin}/checkout", "step_idx": 2, "evidence": {"status": 500}})
    db.upsert_finding(run_id, {"fingerprint": f"fp-logo-{tag}", "kind": "broken_resource", "severity": "medium",
                               "title": "Logo missing", "detail": "d", "url": f"{origin}/", "step_idx": 2,
                               "evidence": {"url": f"{origin}/static/logo.png", "status": 404}})
    return run_id


def _setup(settings, showcase=True, seeded_origin=f"http://{SHOP}"):
    app = create_app(replace(settings, showcase=showcase, dev_outbox=True, allowed_private_targets=[SHOP]))
    owner = tenant_client(app, "showcase-owner@example.test", org="Showcase Org")
    user = app.state.db.user_by_email("showcase-owner@example.test")
    run_id = _run_with_evidence(app, owner.get("/api/auth/me").json()["org"]["id"], user["id"], "a", seeded_origin)
    other = tenant_client(app, "other-owner@example.test", org="Other Org")
    other_user = app.state.db.user_by_email("other-owner@example.test")
    other_run = _run_with_evidence(app, other.get("/api/auth/me").json()["org"]["id"], other_user["id"], "b")
    (app.state.settings.data_dir / "demo-seeded.json").write_text(json.dumps({"run_id": run_id, "monitor_id": ""}))
    return app, run_id, other_run


def test_showcase_is_off_unless_enabled(settings):
    assert settings.showcase is False  # the default, with no environment variable set
    app, _, _ = _setup(settings, showcase=False)
    c = TestClient(app)
    assert c.get("/api/showcase").status_code == 404
    assert c.get("/api/showcase/artifacts/step-001.jpg").status_code == 404
    assert c.get("/api/health").json()["showcase"] is False


def test_showcase_needs_a_recorded_demo(settings):
    app = create_app(replace(settings, showcase=True))
    assert TestClient(app).get("/api/showcase").status_code == 404


def test_showcase_is_synthetic_only(settings):
    """A marker pointing at a run on any site other than the allowed demo shop serves nothing."""
    app, run_id, _ = _setup(settings, seeded_origin="https://customer.example")
    c = TestClient(app)
    assert c.get("/api/showcase").status_code == 404
    assert c.get("/api/showcase/artifacts/step-001.jpg").status_code == 404


def test_showcase_serves_only_the_seeded_run_without_private_data(settings):
    app, run_id, other_run = _setup(settings)
    c = TestClient(app)  # anonymous
    r = c.get("/api/showcase")
    assert r.status_code == 200
    body = r.json()
    raw = json.dumps(body)
    for leak in ("@", "Showcase Org", "Other Org", run_id, other_run, "typed@", "form_values", "secret_internal",
                 "127.0.0.1", "org_id", "created_by"):
        assert leak not in raw, leak
    assert body["live"] is True
    assert body["run"]["status"] == "completed" and body["run"]["usage"]["steps"] == 2
    assert [s["url"] for s in body["steps"]] == ["/cart?item=1", "/cart?item=2"]
    assert body["evidence"] == {"screenshots": 2, "intact": 2}
    by_kind = {f["kind"]: f for f in body["findings"]}
    # Text that quoted a full URL keeps only the path, and a bare host is not shown.
    assert by_kind["form_submit_error"]["text"]["en"]["detail"] == "Submitting post /checkout returned HTTP 500 from demo-shop."
    assert by_kind["business_logic_subtotal"]["evidence"] == {"expected": "25.00", "actual": "12.50",
                                                              "screenshot": "step-001.jpg"}
    # The same score as the run page. This recorded run did not note what it examined, so there is none to show.
    assert body["score"] is None
    # Cost is computed from the measured usage with the operator's rates, as in the committed snapshot.
    assert body["cost"]["ai_usd"] == 0.0 and body["cost"]["run_usd"] > 0
    # Seeded defects are matched against the full stored findings: the logo hint sits in a field not returned.
    defects = {d["key"]: d for d in body["defects"]}
    assert defects["missing_logo_asset"]["found"] is True
    assert defects["cart_subtotal_ignores_quantity"]["found"] is True
    assert defects["product_js_error"]["found"] is False


def test_showcase_screenshots_are_hash_checked_and_scoped(settings):
    app, run_id, other_run = _setup(settings)
    c = TestClient(app)
    ok = c.get("/api/showcase/artifacts/step-001.jpg")
    assert ok.status_code == 200 and ok.content == b"a-jpeg-1"
    for bad in ("..%2Fsiteveriq.sqlite3", "step-009.jpg", "demo-seeded.json", "x.svg", "step-1.jpg"):
        assert c.get(f"/api/showcase/artifacts/{bad}").status_code == 404, bad
    # A tampered file is neither served nor listed as intact, nor offered as a finding's screenshot.
    (app.state.settings.data_dir / "artifacts" / run_id / "step-002.jpg").write_bytes(b"changed")
    assert c.get("/api/showcase/artifacts/step-002.jpg").status_code == 404
    body = c.get("/api/showcase").json()
    assert body["evidence"] == {"screenshots": 2, "intact": 1}
    assert body["steps"][1]["screenshot"] is None and body["steps"][1]["screenshot_sha256"] is None
    assert "screenshot" not in {f["kind"]: f for f in body["findings"]}["broken_resource"]["evidence"]


def test_showcase_never_opens_another_tenant(settings):
    """The other organization's run stays private through the normal API, even to the showcase owner."""
    app, run_id, other_run = _setup(settings)
    assert TestClient(app).get(f"/api/runs/{other_run}").status_code == 401
    owner = TestClient(app)
    owner.cookies = tenant_client(app, "third@example.test", org="Third Org").cookies
    assert owner.get(f"/api/runs/{other_run}").status_code == 404
    assert owner.get(f"/api/runs/{other_run}/artifacts/step-001.jpg").status_code == 404


def test_session_endpoint_is_quiet_when_signed_out(settings):
    app = create_app(settings)
    assert TestClient(app).get("/api/auth/session").json() == {"me": None}
    owner = tenant_client(app, "session@example.test")
    assert owner.get("/api/auth/session").json()["me"]["user"]["email"] == "session@example.test"
