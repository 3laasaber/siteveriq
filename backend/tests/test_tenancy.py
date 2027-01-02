"""Tenant isolation: one organization can never see, change or infer another's runs and evidence."""

import hashlib

import pytest
from fastapi.testclient import TestClient

from siteveriq.budget import BudgetLimits

from .conftest import CSRF, tenant_client


def seed_run(app, org_id: str, user_id: str, status: str = "completed") -> str:
    """A stored run with a step, a screenshot on disk and a finding, without launching a browser."""
    db, settings = app.state.db, app.state.settings
    rid = db.create_run(org_id=org_id, created_by=user_id, target_url="https://example.com/",
                        origin="https://example.com", planner="heuristic", limits=BudgetLimits(5, 60, 0))
    shot = b"\xff\xd8\xff\xe0fake-jpeg-bytes"
    art = settings.data_dir / "artifacts" / rid
    art.mkdir(parents=True)
    (art / "step-001.jpg").write_bytes(shot)
    db.add_step(rid, {"idx": 1, "action": {"type": "visit"}, "planner": "heuristic", "rationale": "start",
                      "outcome": {}, "url": "https://example.com/", "status_code": 200,
                      "screenshot": "step-001.jpg", "screenshot_sha256": hashlib.sha256(shot).hexdigest(),
                      "started_at": 0.0, "duration_ms": 1})
    db.upsert_finding(rid, {"fingerprint": "fp-secret", "kind": "http_5xx", "severity": "high",
                            "title": "Secret tenant A finding", "detail": "only A may read this"})
    db.update_run(rid, status=status, usage={"steps": 1, "browser_seconds": 1.0})
    return rid


def ids(client: TestClient) -> tuple[str, str]:
    me = client.get("/api/auth/me").json()
    org_id = me["org"]["id"]
    user = client.app.state.db.user_by_email(me["user"]["email"])
    return org_id, user["id"]


@pytest.fixture
def two_tenants(app):
    a = tenant_client(app, "alice@a.example", org="Org A")
    b = tenant_client(app, "bob@b.example", org="Org B")
    return a, b


def run_routes(app):
    """Every HTTP route that addresses a single run, discovered from the app, so new routes are covered too."""
    out = []
    for r in app.routes:
        path = getattr(r, "path", "")
        # A paired computer signs in with a token, not as a person: test_devices.py checks who may use these two.
        if "{run_id}" in path and not path.startswith("/api/runner/"):
            for m in r.methods - {"HEAD", "OPTIONS"}:
                out.append((m, path))
    assert len(out) >= 5, out  # get, cancel, report.json, report.html, artifacts
    return sorted(out)


def fill(path: str, rid: str) -> str:
    return path.replace("{run_id}", rid).replace("{other_id}", rid).replace("{name}", "step-001.jpg").replace("{fingerprint}", "fp-secret")


BODIES = {"mark": {"false_positive": True, "note": "x"}, "control": {"action": "pause"}, "input": {"kind": "back"}, "guide": {"goal": "Buy a mug"}}


def test_every_run_route_hides_other_tenants_runs(app, two_tenants):
    a, b = two_tenants
    rid = seed_run(app, *ids(a), status="running")
    for method, path in run_routes(app):
        url = fill(path, rid)
        got = b.request(method, url, json=BODIES.get(path.rsplit("/", 1)[-1]))
        assert got.status_code == 404, (method, url, got.status_code, got.text)
        assert "Secret" not in got.text and rid not in got.text
        # The owner can reach the same route (cancel last, it changes state).
    for method, path in run_routes(app):
        if path.endswith("/cancel"):
            continue
        last = path.rsplit("/", 1)[-1]
        body = {"question": "What is wrong?"} if last == "assistant" else BODIES.get(last)
        # The PDF and a second look at a finding wait for the scan to end. This seeded run has no browser: nothing to watch, control or play back.
        expected = {"report.pdf": 409, "recheck": 409, "live": 409, "control": 409, "input": 409, "guide": 409, "recording": 404, "{fingerprint}": 404,
                    "shares": 409 if method == "POST" else 200, "{share_id}": 404,
                    "{run_id}": 409 if method == "DELETE" else 200}.get(last, 200)  # a running scan is not deleted
        assert a.request(method, fill(path, rid), json=body).status_code == expected, (method, path)
    assert a.post(f"/api/runs/{rid}/cancel").status_code == 200


def test_foreign_and_unknown_runs_are_indistinguishable(app, two_tenants):
    a, b = two_tenants
    rid = seed_run(app, *ids(a))
    foreign = b.get(f"/api/runs/{rid}")
    unknown = b.get("/api/runs/" + "f" * 32)
    assert foreign.status_code == unknown.status_code == 404
    assert foreign.json() == unknown.json()


def test_lists_and_overview_are_scoped(app, two_tenants):
    a, b = two_tenants
    seed_run(app, *ids(a))
    assert len(a.get("/api/runs").json()["runs"]) == 1
    assert b.get("/api/runs").json()["runs"] == []
    oa, ob = a.get("/api/overview").json(), b.get("/api/overview").json()
    assert oa["totals"]["runs"] == 1 and oa["findings_by_severity"]["high"] == 1
    assert ob["totals"]["runs"] == 0 and ob["findings_by_severity"]["high"] == 0 and ob["recent"] == []
    assert ob["status_counts"] == {}


def test_cancel_cannot_touch_other_tenants_run(app, two_tenants):
    a, b = two_tenants
    rid = seed_run(app, *ids(a), status="running")
    assert b.post(f"/api/runs/{rid}/cancel").status_code == 404
    assert app.state.db.get_run(rid)["cancel_requested"] is False


def test_anonymous_requests_get_401_everywhere(app, two_tenants):
    a, _ = two_tenants
    rid = seed_run(app, *ids(a))
    anon = TestClient(app, headers=CSRF)
    for method, path in run_routes(app):
        assert anon.request(method, fill(path, rid)).status_code == 401, path
    for path in ("/api/runs", "/api/overview", "/api/config", "/api/auth/me", "/api/me/prefs", "/api/org"):
        assert anon.get(path).status_code == 401, path
    assert anon.post("/api/runs", json={"target_url": "https://example.com/",
                                        "authorization_confirmed": True}).status_code == 401


def test_prefs_are_per_user(app, two_tenants):
    a, b = two_tenants
    assert a.put("/api/me/prefs", json={"lang": "ar", "palette": "enterprise"}).status_code == 200
    assert b.get("/api/me/prefs").json() == {"prefs": {"lang": "en", "palette": "owl", "appearance": "system",
                                                       "accentLight": None, "accentDark": None, "motion": "system"},
                                             "stored": False}
    assert a.get("/api/me/prefs").json()["prefs"]["lang"] == "ar"


def test_branding_is_per_org_and_admin_only(app, two_tenants):
    a, b = two_tenants
    assert a.put("/api/org", json={"brand_accent": "#7a1f5c", "report_footer": "Acme QA"}).status_code == 200
    assert b.get("/api/org").json()["brand_accent"] is None
    # A plain member of org A cannot change branding.
    org_a, _ = ids(a)
    m = tenant_client(app, "member@a.example", org="Scratch")
    db = app.state.db
    member = db.user_by_email("member@a.example")
    db._exec("DELETE FROM memberships WHERE user_id=?", (member["id"],))
    db._exec("INSERT INTO memberships (user_id,org_id,role,created_at) VALUES (?,?, 'member', 0)",
             (member["id"], org_a))
    m.post("/api/auth/logout")
    assert m.post("/api/auth/login", json={"email": "member@a.example",
                                           "password": "correct horse battery"}).status_code == 200
    assert m.get("/api/org").json()["brand_accent"] == "#7a1f5c"
    assert m.put("/api/org", json={"brand_accent": "#123456"}).status_code == 403


def test_removed_membership_revokes_existing_session(app, two_tenants):
    a, _ = two_tenants
    org_a, user_a = ids(a)
    app.state.db._exec("DELETE FROM memberships WHERE user_id=? AND org_id=?", (user_a, org_a))
    assert a.get("/api/runs").status_code == 401


def test_per_org_active_run_cap(app, two_tenants):
    a, b = two_tenants
    org_a, user_a = ids(a)
    for _ in range(app.state.settings.max_active_runs_per_org):
        seed_run(app, org_a, user_a, status="running")
    body = {"target_url": "https://example.com/", "authorization_confirmed": True}
    r = a.post("/api/runs", json=body)
    assert r.status_code == 429 and "organization" in r.json()["detail"]
    # Another tenant is not blocked by A's usage (it reaches target validation instead).
    assert b.post("/api/runs", json=body | {"target_url": "http://127.0.0.1/"}).status_code == 400


def test_concurrent_tenants_never_see_each_others_data(app):
    """Several organizations read their own runs, evidence and preferences at the same time as they probe each
    other's. Every response must belong to the caller: no 200 for a foreign run, no foreign title or id in any body,
    and no cross-over of preferences while writes are happening."""
    import threading

    n = 6
    clients = [tenant_client(app, f"user{i}@t{i}.example", org=f"Org {i}") for i in range(n)]
    runs = []
    for i, c in enumerate(clients):
        org_id, user_id = ids(c)
        rid = seed_run(app, org_id, user_id)
        app.state.db.upsert_finding(rid, {"fingerprint": f"fp-{i}", "kind": "http_5xx", "severity": "high",
                                          "title": f"Tenant {i} only", "detail": f"belongs to org {i}"})
        runs.append(rid)
    langs = ["en", "ar"]
    errors: list[str] = []

    def work(i: int) -> None:
        c, own = clients[i], runs[i]
        try:
            for rnd in range(8):
                lang = langs[(i + rnd) % 2]
                assert c.put("/api/me/prefs", json={"lang": lang}).status_code == 200
                got = c.get(f"/api/runs/{own}")
                assert got.status_code == 200 and got.json()["id"] == own
                assert {f["title"] for f in got.json()["findings"]} == {"Secret tenant A finding", f"Tenant {i} only"}
                listed = [r["id"] for r in c.get("/api/runs").json()["runs"]]
                assert listed == [own], listed
                assert c.get(f"/api/runs/{own}/artifacts/step-001.jpg").status_code == 200
                report = c.get(f"/api/runs/{own}/report.json").text
                assert f"Tenant {i} only" in report
                for j, other in enumerate(runs):
                    if j == i:
                        continue
                    for url in (f"/api/runs/{other}", f"/api/runs/{other}/report.json",
                                f"/api/runs/{other}/artifacts/step-001.jpg", f"/api/runs/{other}/defense",
                                f"/api/runs/{own}/compare/{other}", f"/api/runs/{other}/compare/{own}"):
                        r = c.get(url)
                        assert r.status_code == 404, (i, url, r.status_code)
                        assert other not in r.text and f"Tenant {j} only" not in r.text
                    assert f"Tenant {j} only" not in report and other not in report
                dash = c.get("/api/dashboard").text
                assert own in dash and not any(other in dash for other in runs if other != own)
                assert c.get("/api/me/prefs").json()["prefs"]["lang"] == lang
        except AssertionError as exc:
            errors.append(f"tenant {i}: {exc!r}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"tenant {i}: {type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=work, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)
    assert not any(t.is_alive() for t in threads)
    assert errors == []
    # The overview totals stay per organization after the concurrent traffic.
    for c in clients:
        o = c.get("/api/overview").json()
        assert o["totals"]["runs"] == 1 and o["findings_by_severity"]["high"] == 2
