"""Fixture-only preview mode: nothing leaves the machine except requests to the approved demo shop, DNS
verification is off, sign-up can be closed, and the health check reports the mode."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from siteveriq.api import create_app
from siteveriq.scope import ScopeError, validate_target

from .conftest import CSRF, PASSWORD, tenant_client


def no_lookup(host, port):
    raise AssertionError(f"DNS lookup attempted for {host}")


def test_fixture_only_refuses_public_targets_before_any_lookup(settings):
    s = replace(settings, fixture_only=True, allowed_private_targets=["127.0.0.1:8100"])
    for url in ("https://example.com/", "http://93.184.215.14/", "https://shop.example.com:443/"):
        with pytest.raises(ScopeError, match="only reaches its built-in demo shop"):
            validate_target(url, s, resolver=no_lookup)
    assert validate_target("http://127.0.0.1:8100/", s).private_allowed


@pytest.fixture
def preview_app(fixture_settings):
    return create_app(replace(fixture_settings, fixture_only=True))


def test_runs_against_public_sites_are_refused_in_a_preview(preview_app):
    c = tenant_client(preview_app, "owner@p.test", "P Org")
    r = c.post("/api/runs", json={"target_url": "https://example.com/", "authorization_confirmed": True})
    assert r.status_code == 400 and "built-in demo shop" in r.json()["detail"]


def test_domain_checks_make_no_outside_request_in_a_preview(preview_app):
    calls = []
    preview_app.state.check_dns = lambda *a: calls.append(a)
    c = tenant_client(preview_app, "owner@p.test", "P Org")
    d = c.post("/api/domains", json={"domain": "shop.example.com"}).json()
    r = c.post(f"/api/domains/{d['id']}/verify", json={"method": "dns"})
    assert r.status_code == 409 and "turned off in this preview" in r.json()["detail"] and calls == []
    # HTTP verification of a public host is refused by the scope rules, before any lookup or connection.
    v = c.post(f"/api/domains/{d['id']}/verify", json={"method": "http"}).json()
    assert v["status"] == "pending" and "built-in demo shop" in v["last_result"]


def test_health_reports_the_preview_mode(fixture_settings):
    closed = create_app(replace(fixture_settings, fixture_only=True, allow_signup=False))
    h = TestClient(closed).get("/api/health").json()
    assert h["fixture_only"] is True and h["signup"] is False and h["ai"] is False
    r = TestClient(closed, headers=CSRF).post("/api/auth/register", json={
        "email": "new@p.test", "password": PASSWORD, "display_name": "N", "org_name": "N"})
    assert r.status_code == 403
    assert TestClient(create_app(fixture_settings)).get("/api/health").json()["fixture_only"] is False


START = Path(__file__).resolve().parents[2] / "deploy/preview/start.sh"
SECRETS = ("ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_FILE", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET",
           "SITEVERIQ_SMTP_PASSWORD")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="reads /proc/<pid>/environ, as in the container")
@pytest.mark.parametrize("injected", [SECRETS, ("STRIPE_SECRET_KEY",), ()])
def test_start_script_drops_injected_keys_from_its_own_process(tmp_path, injected):
    """`unset` alone leaves a key readable in /proc/1/environ: the script must run itself again without them."""
    dump = tmp_path / "environ"
    hook = tmp_path / "hook.sh"  # bash sources it at every start, so the file ends up with the last process image
    hook.write_text(f'cat "/proc/$$/environ" > "{dump}"\n')
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "BASH_ENV": str(hook), "KEPT": "yes",
           **{name: f"injected-{name}" for name in injected}}
    r = subprocess.run(["bash", str(START)], env=env, capture_output=True, text=True, timeout=30)
    # No gate password: the script stops there, after the keys are gone and before it starts any service.
    assert r.returncode == 64 and "SITEVERIQ_PREVIEW_PASSWORD" in r.stderr
    seen = dump.read_bytes().decode()
    assert "KEPT=yes" in seen
    assert "injected-" not in seen and not any(f"{name}=" in seen for name in SECRETS)
