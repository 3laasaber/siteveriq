from dataclasses import replace

from fastapi.testclient import TestClient

from siteveriq.api import create_app

BODY = {"target_url": "https://example.com/", "authorization_confirmed": True}


def client(settings):
    return TestClient(create_app(settings))


def test_health_and_config_expose_missing_ai_credentials(settings):
    c = client(settings)
    assert c.get("/api/health").json()["status"] == "ok"
    cfg = c.get("/api/config").json()
    assert cfg["ai"]["configured"] is False and cfg["ai"]["missing"]


def test_requires_authorization_confirmation(settings):
    r = client(settings).post("/api/runs", json=BODY | {"authorization_confirmed": False})
    assert r.status_code == 400 and "authorized" in r.json()["detail"]


def test_ssrf_targets_rejected(settings):
    c = client(settings)
    for url in ["http://127.0.0.1/", "http://169.254.169.254/latest/meta-data/", "http://localhost:8000/", "file:///etc/passwd"]:
        r = c.post("/api/runs", json=BODY | {"target_url": url})
        assert r.status_code == 400, url


def test_budget_caps_enforced(settings):
    r = client(settings).post("/api/runs", json=BODY | {"max_steps": 10_000})
    assert r.status_code == 400 and "max_steps" in r.json()["detail"]


def test_ai_planner_unconfigured_is_explicit(settings):
    r = client(settings).post("/api/runs", json=BODY | {"planner": "ai", "max_ai_cost_usd": 0.1})
    assert r.status_code == 409
    assert "ANTHROPIC_API_KEY" in " ".join(r.json()["detail"]["missing"]) or r.json()["detail"]["missing"]


def test_artifact_path_traversal_and_unknown_run(settings):
    c = client(settings)
    assert c.get("/api/runs/../../etc/passwd").status_code == 404
    assert c.get("/api/runs/" + "a" * 32).status_code == 404
    assert c.get("/api/runs/" + "a" * 32 + "/artifacts/..%2f..%2fsiteveriq.sqlite3").status_code == 404


def test_api_token(settings):
    c = client(replace(settings, api_token="s3cret"))
    assert c.get("/api/runs").status_code == 401
    assert c.get("/api/runs", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert c.get("/api/runs", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert c.get("/api/health").status_code == 200


def test_security_headers(settings):
    r = client(settings).get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"


def test_overview_aggregates_only_stored_data(settings):
    from siteveriq.budget import BudgetLimits

    c = client(settings)
    empty = c.get("/api/overview").json()
    assert empty["totals"]["runs"] == 0 and empty["recent"] == []
    assert empty["findings_by_severity"] == {"high": 0, "medium": 0, "low": 0, "info": 0}
    db = c.app.state.db
    rid = db.create_run(target_url="https://example.com/", origin="https://example.com", planner="heuristic",
                        limits=BudgetLimits(5, 60, 0))
    db.update_run(rid, status="completed", usage={"steps": 4, "browser_seconds": 2.5, "ai_cost_usd": 0.0})
    db.upsert_finding(rid, {"fingerprint": "a", "kind": "k", "severity": "high", "title": "t", "detail": "d"})
    db.upsert_finding(rid, {"fingerprint": "b", "kind": "k", "severity": "low", "title": "t", "detail": "d"})
    o = c.get("/api/overview").json()
    assert o["totals"]["runs"] == 1 and o["totals"]["steps"] == 4 and o["totals"]["browser_seconds"] == 2.5
    assert o["findings_by_severity"]["high"] == 1 and o["recent"][0]["findings"]["low"] == 1
    assert o["status_counts"] == {"completed": 1}
