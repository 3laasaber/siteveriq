"""Tests for Phase 4 API rate limiter."""
from siteveriq.rate_limit import RateLimiter


def test_allows_under_limit():
    rl = RateLimiter(requests_per_minute=5, requests_per_hour=100)
    for _ in range(5):
        ok, info = rl.check("org1")
        assert ok


def test_blocks_over_minute_limit():
    rl = RateLimiter(requests_per_minute=3, requests_per_hour=100)
    for _ in range(3):
        ok, _ = rl.check("org1")
        assert ok
    ok, info = rl.check("org1")
    assert not ok
    assert info["limit"] == "per_minute"
    assert "retry_after" in info


def test_separate_orgs():
    rl = RateLimiter(requests_per_minute=2, requests_per_hour=100)
    rl.check("org1")
    rl.check("org1")
    ok, _ = rl.check("org1")
    assert not ok
    ok, _ = rl.check("org2")
    assert ok


def test_reset():
    rl = RateLimiter(requests_per_minute=1, requests_per_hour=100)
    rl.check("org1")
    ok, _ = rl.check("org1")
    assert not ok
    rl.reset("org1")
    ok, _ = rl.check("org1")
    assert ok


# ---------- the limit on the real API ----------
def limited_app(settings, monkeypatch, **env):
    from dataclasses import replace

    from siteveriq.api import create_app
    from siteveriq.config import load_settings

    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    app = create_app(replace(load_settings(), dev_outbox=True))
    app.state.runner.submit = lambda ctx: None
    return app


def test_the_default_limits_are_the_documented_ones(monkeypatch):
    from siteveriq.config import load_settings

    for k in ("SITEVERIQ_API_RATE_PER_MINUTE", "SITEVERIQ_API_RATE_PER_HOUR", "SITEVERIQ_API_PROGRESS_PER_MINUTE"):
        monkeypatch.delenv(k, raising=False)
    s = load_settings()
    assert (s.api_rate_per_minute, s.api_rate_per_hour, s.api_progress_per_minute) == (60, 600, 600)


def test_a_normal_route_answers_429_per_organization(settings, monkeypatch):
    from .conftest import tenant_client

    app = limited_app(settings, monkeypatch, SITEVERIQ_API_RATE_PER_MINUTE=5)
    a, b = tenant_client(app, "a@example.com"), tenant_client(app, "b@example.com")
    codes = [a.get(p).status_code for p in ("/api/billing", "/api/monitors", "/api/domains", "/api/config", "/api/org")]
    assert codes == [200] * 5  # routes of different modules share one count
    r = a.get("/api/domains")
    assert r.status_code == 429 and 1 <= int(r.headers["Retry-After"]) <= 60
    assert "Too many requests" in r.json()["detail"]
    assert a.post("/api/runs", json={"target_url": "https://x.example", "authorization_confirmed": True}).status_code == 429
    assert b.get("/api/domains").status_code == 200  # another organization is not affected
    assert a.get("/api/health").status_code == 200 and a.post("/api/auth/logout").status_code == 200


def test_live_progress_and_stopping_work_when_the_normal_allowance_is_used_up(settings, monkeypatch):
    from .conftest import tenant_client
    from .test_product_api import CSP, make_run

    app = limited_app(settings, monkeypatch, SITEVERIQ_API_RATE_PER_MINUTE=5, SITEVERIQ_API_PROGRESS_PER_MINUTE=100)
    c = tenant_client(app, "a@example.com")
    rid = make_run(app, c, [CSP])
    app.state.db.update_run(rid, status="running")
    assert [c.get("/api/org").status_code for _ in range(6)][-1] == 429
    # A minute of the run page: one poll every 1.5 s, and its screenshots.
    assert {c.get(f"/api/runs/{rid}").status_code for _ in range(40)} == {200}
    assert {c.get(f"/api/runs/{rid}/artifacts/step-{i:03d}.jpg").status_code for i in range(1, 21)} == {404}  # none stored
    assert c.get("/api/overview").status_code == 200 and c.get("/api/runs").status_code == 200
    assert c.post(f"/api/runs/{rid}/cancel").status_code == 200
    # The progress allowance is generous, not endless.
    codes = [c.get(f"/api/runs/{rid}").status_code for _ in range(60)]
    assert codes[-1] == 429


def test_every_signed_in_route_goes_through_the_limiter(app):
    def calls(dep):
        return {getattr(dep.call, "__name__", "")} | {c for d in dep.dependencies for c in calls(d)}

    public = {"/api/health", "/api/auth/options", "/api/auth/register", "/api/auth/login", "/api/auth/logout",
              "/api/auth/verify-email", "/api/auth/password-reset", "/api/auth/password-reset/confirm",
              "/api/invitations/lookup", "/api/invitations/accept", "/api/billing/webhook/{provider_name}",
              "/api/public/plans", "/api/dev/outbox",
              "/api/auth/session", "/api/showcase", "/api/showcase/artifacts/{name}", "/api/shared/{token}",
              # A paired computer has a token of its own and a limit of its own (device_api.py).
              "/api/runner/pair", "/api/runner/next", "/api/runner/runs/{run_id}/sync", "/api/runner/runs/{run_id}/files/{name}",
              # So has a connector, and wrong codes are counted by address (connector_api.py).
              "/api/connector/enrol", "/api/connector/sync", "/api/connector/leave"}
    missing = {r.path for r in app.routes if getattr(r, "dependant", None) and r.path.startswith("/api/")
               and "current" not in calls(r.dependant)}
    assert missing == public
