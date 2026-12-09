"""Domain ownership verification: parsing, DNS and HTTP checks, and enforcement on run creation."""

from dataclasses import replace
import time

import httpx
import pytest

from siteveriq import domains as dom
from siteveriq.api import create_app
from siteveriq.scope import ScopeError

from .conftest import tenant_client

OK_RUN = {"max_steps": 10, "max_seconds": 60, "authorization_confirmed": True}


# ---------- parsing ----------
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Example.COM", "example.com"),
        ("https://shop.example.com/path?q=1", "shop.example.com"),
        ("shop.example.com.", "shop.example.com"),
        ("bücher.de", "xn--bcher-kva.de"),
    ],
)
def test_normalize_domain_accepts(settings, raw, expected):
    assert dom.normalize_domain(raw, settings) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "   ", "localhost", "intranet", "93.184.215.14", "[::1]", "printer.local", "db.internal", "a..com",
     "-bad.com", "x" * 64 + ".com", "site.test", "foo.example"],
)
def test_normalize_domain_rejects(settings, raw):
    with pytest.raises(dom.DomainError):
        dom.normalize_domain(raw, settings)


def test_approved_fixture_host_can_be_listed(fixture_settings, shop_url):
    assert dom.normalize_domain(shop_url, fixture_settings) == "127.0.0.1"


def test_coverage_is_the_exact_canonical_hostname_only():
    v = ["example.com"]
    assert dom.covers(v, "example.com") and dom.covers(v, "EXAMPLE.com.") and dom.covers(v, " example.com ")
    # Neither subdomains nor parents nor look-alikes: each hostname needs its own proof.
    for host in ("www.example.com", "a.b.example.com", "com", "notexample.com", "example.com.evil.net",
                 "example.co", "xample.com", "", "."):
        assert not dom.covers(v, host), host
    assert not dom.covers(["www.example.com"], "example.com")
    assert not dom.covers([], "example.com")
    # Internationalized names compare in their canonical (IDNA) form.
    assert dom.covers(["xn--bcher-kva.de"], "BÜCHER.de.")
    assert not dom.covers(["xn--bcher-kva.de"], "bucher.de")


@pytest.mark.parametrize("raw", ["Example.COM", "https://example.com:443/a?b#c", "example.com.",
                                 "HTTP://EXAMPLE.COM"])
def test_equivalent_spellings_canonicalize_to_one_hostname(settings, raw):
    assert dom.normalize_domain(raw, settings) == "example.com"


# ---------- DNS ----------
def test_dns_check_matches_exact_value_only():
    token = "tok123"
    seen = []

    def resolver(name):
        seen.append(name)
        return ["v=spf1 -all", "siteveriq-verify=tok123"]

    assert dom.check_dns("example.com", token, resolver).ok
    assert seen == ["_siteveriq.example.com"]
    assert not dom.check_dns("example.com", token, lambda n: ["siteveriq-verify=other"]).ok
    assert not dom.check_dns("example.com", token, lambda n: ["siteveriq-verify=tok1234"]).ok
    missing = dom.check_dns("example.com", token, lambda n: [])
    assert not missing.ok and "No TXT record" in missing.detail

    def failing(name):
        raise dom.DomainError("The DNS lookup failed. Try again in a few minutes.")

    assert not dom.check_dns("example.com", token, failing).ok


# ---------- HTTP ----------
def test_http_check_against_real_local_server(fixture_settings, shop_url):
    host = "127.0.0.1"
    httpx.post(f"{shop_url}/__fixture/verification", content=b"")
    assert not dom.check_http(host, "tok-abc", fixture_settings).ok  # 404: no file yet
    httpx.post(f"{shop_url}/__fixture/verification", content=b"tok-wrong")
    r = dom.check_http(host, "tok-abc", fixture_settings)
    assert not r.ok and "expected token" in r.detail
    httpx.post(f"{shop_url}/__fixture/verification", content=b"tok-abc\n")
    assert dom.check_http(host, "tok-abc", fixture_settings).ok
    httpx.post(f"{shop_url}/__fixture/verification", content=b"")


def test_http_check_obeys_ssrf_rules(settings):
    # A private address that is not an approved fixture is refused before any connection is made.
    with pytest.raises(ScopeError):
        dom.fetch_pinned("http://127.0.0.1/.well-known/siteveriq-verify.txt", settings)
    r = dom.check_http("127.0.0.1", "tok", settings)
    assert not r.ok and "non-public" in r.detail


def test_http_check_does_not_follow_redirects(settings):
    calls = []

    def fetch(url, s):
        calls.append(url)
        return 302, b""

    r = dom.check_http("example.com", "tok", settings, fetch)
    assert not r.ok and "redirects are not followed" in r.detail
    assert calls == ["https://example.com/.well-known/siteveriq-verify.txt",
                     "http://example.com/.well-known/siteveriq-verify.txt"]


def test_http_check_rejects_oversized_body(settings):
    r = dom.check_http("example.com", "tok", settings, lambda u, s: (200, b"tok" + b" " * 600))
    assert not r.ok


# ---------- API ----------
@pytest.fixture
def fake_checks(app):
    """Replace network checks: a TXT record exists only for names listed in `published`."""
    published: dict[str, str] = {}

    def check_dns(domain, token):
        return dom.check_dns(domain, token, lambda name: [published[name]] if name in published else [])

    app.state.check_dns = check_dns
    return published


def test_domain_lifecycle_and_run_gate(app, fake_checks, monkeypatch):
    a = tenant_client(app, "owner@a.test", "A Org")
    # Unverified public hostnames are refused before any DNS lookup.
    import socket

    def no_dns(*args, **kwargs):
        raise AssertionError("DNS must not be resolved for an unverified host")

    monkeypatch.setattr(socket, "getaddrinfo", no_dns)
    r = a.post("/api/runs", json=OK_RUN | {"target_url": "https://shop.acme-store.com/"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "domain_not_verified"

    r = a.post("/api/domains", json={"domain": "https://Acme-Store.com/"})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["hostname"] == "acme-store.com" and d["status"] == "pending"
    assert d["instructions"]["dns"]["name"] == "_siteveriq.acme-store.com"
    assert a.post("/api/domains", json={"domain": "acme-store.com"}).status_code == 409

    # Wrong record: stays pending, with the reason recorded.
    fake_checks["_siteveriq.acme-store.com"] = "siteveriq-verify=nope"
    r = a.post(f"/api/domains/{d['id']}/verify", json={"method": "dns"})
    assert r.status_code == 200 and r.json()["status"] == "pending" and r.json()["last_result"]
    # Checks are rate limited per domain.
    assert a.post(f"/api/domains/{d['id']}/verify", json={"method": "dns"}).status_code == 429

    app.state.db._exec("UPDATE domains SET last_checked_at=0")
    fake_checks["_siteveriq.acme-store.com"] = d["instructions"]["dns"]["value"]
    r = a.post(f"/api/domains/{d['id']}/verify", json={"method": "dns"})
    assert r.json()["status"] == "verified" and r.json()["method"] == "dns"

    # Now exactly that hostname passes the ownership gate (the budget error proves we got past it).
    for url in ("https://acme-store.com/", "https://ACME-store.com./x"):
        r = a.post("/api/runs", json=OK_RUN | {"target_url": url, "max_steps": 10_000})
        assert r.status_code == 400 and "max_steps" in r.json()["detail"], r.text
    # Subdomains and look-alikes are not covered by the parent's proof.
    for url in ("https://shop.acme-store.com/", "https://acme-store.com.evil.net/"):
        r = a.post("/api/runs", json=OK_RUN | {"target_url": url})
        assert r.status_code == 403, url

    assert a.delete(f"/api/domains/{d['id']}").status_code == 200
    r = a.post("/api/runs", json=OK_RUN | {"target_url": "https://acme-store.com/"})
    assert r.status_code == 403


def test_domains_are_tenant_scoped(app, fake_checks):
    a = tenant_client(app, "owner@a.test", "A Org")
    b = tenant_client(app, "owner@b.test", "B Org")
    d = a.post("/api/domains", json={"domain": "acme-store.com"}).json()
    fake_checks["_siteveriq.acme-store.com"] = d["instructions"]["dns"]["value"]

    assert b.get("/api/domains").json()["domains"] == []
    assert b.post(f"/api/domains/{d['id']}/verify", json={"method": "dns"}).status_code == 404
    assert b.delete(f"/api/domains/{d['id']}").status_code == 404
    # B cannot verify the same name with A's token, and A's verification does not cover B.
    db_ = b.post("/api/domains", json={"domain": "acme-store.com"}).json()
    assert db_["instructions"]["dns"]["value"] != d["instructions"]["dns"]["value"]
    assert a.post(f"/api/domains/{d['id']}/verify", json={"method": "dns"}).json()["status"] == "verified"
    assert b.post(f"/api/domains/{db_['id']}/verify", json={"method": "dns"}).json()["status"] == "pending"
    r = b.post("/api/runs", json=OK_RUN | {"target_url": "https://acme-store.com/"})
    assert r.status_code == 403
    assert a.get("/api/domains").json()["domains"][0]["status"] == "verified"
    # Unknown and malformed ids look the same.
    assert a.post("/api/domains/not-an-id/verify", json={"method": "dns"}).status_code == 404


def test_anonymous_cannot_use_domains(app):
    from fastapi.testclient import TestClient

    c = TestClient(app, headers={"X-Requested-With": "siteveriq"})
    assert c.get("/api/domains").status_code == 401
    assert c.post("/api/domains", json={"domain": "example.com"}).status_code == 401


def test_ip_literals_cannot_bypass_verification(app):
    a = tenant_client(app, "owner@a.test", "A Org")
    r = a.post("/api/runs", json=OK_RUN | {"target_url": "http://93.184.215.14/"})
    assert r.status_code == 403
    # Private IPs are still refused by the SSRF rules with their own reason.
    r = a.post("/api/runs", json=OK_RUN | {"target_url": "http://169.254.169.254/"})
    assert r.status_code == 400 and "non-public" in r.json()["detail"]


def test_verification_can_be_disabled_by_operator(settings):
    app = create_app(replace(settings, require_domain_verification=False))
    a = tenant_client(app, "owner@a.test", "A Org")
    r = a.post("/api/runs", json=OK_RUN | {"target_url": "https://acme-store.com/", "max_steps": 10_000})
    assert r.status_code == 400 and "max_steps" in r.json()["detail"]


def test_fixture_http_verification_end_to_end(fixture_settings, shop_url):
    app = create_app(fixture_settings)
    a = tenant_client(app, "owner@a.test", "A Org")
    d = a.post("/api/domains", json={"domain": shop_url}).json()
    assert d["approved_local_fixture"] and d["instructions"]["http"]["url"].startswith(shop_url)
    httpx.post(f"{shop_url}/__fixture/verification", content=d["instructions"]["http"]["body"].encode())
    try:
        r = a.post(f"/api/domains/{d['id']}/verify", json={"method": "http"})
        assert r.json()["status"] == "verified", r.text
    finally:
        httpx.post(f"{shop_url}/__fixture/verification", content=b"")


# ---------- expiry, re-checks and revocation of queued and running work ----------
PUBLIC_IP = "93.184.215.14"


@pytest.fixture
def public_dns(monkeypatch):
    """Resolve every name to one public address, so run creation passes SSRF checks without a network."""
    import socket

    def fake(host, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, 443))]

    monkeypatch.setattr(socket, "getaddrinfo", fake)


@pytest.fixture
def captured(app, monkeypatch):
    """Keep submitted runs queued (not executed) so the test controls dispatch."""
    runs = []
    monkeypatch.setattr(app.state.runner, "submit", runs.append)
    return runs


def verified_domain(app, client, fake_checks, host="acme-store.com"):
    d = client.post("/api/domains", json={"domain": host}).json()
    fake_checks[f"_siteveriq.{host}"] = d["instructions"]["dns"]["value"]
    r = client.post(f"/api/domains/{d['id']}/verify", json={"method": "dns"}).json()
    assert r["status"] == "verified" and r["proof_expires_at"] > time.time() + 29 * 86400
    return d


def test_proof_expires_and_can_be_renewed(app, fake_checks, public_dns, captured):
    a = tenant_client(app, "owner@a.test", "A Org")
    d = verified_domain(app, a, fake_checks)
    assert a.post("/api/runs", json=OK_RUN | {"target_url": "https://acme-store.com/"}).status_code == 201

    app.state.db._exec("UPDATE domains SET proof_expires_at=?", (time.time() - 1,))
    assert a.get("/api/domains").json()["domains"][0]["status"] == "expired"
    r = a.post("/api/runs", json=OK_RUN | {"target_url": "https://acme-store.com/"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "domain_not_verified"

    # A fresh check renews the proof.
    app.state.db._exec("UPDATE domains SET last_checked_at=0")
    assert a.post(f"/api/domains/{d['id']}/verify", json={"method": "dns"}).json()["status"] == "verified"
    assert a.post("/api/runs", json=OK_RUN | {"target_url": "https://acme-store.com/"}).status_code == 201


def test_failed_recheck_revokes_a_verified_domain(app, fake_checks, public_dns, captured):
    a = tenant_client(app, "owner@a.test", "A Org")
    d = verified_domain(app, a, fake_checks)
    del fake_checks["_siteveriq.acme-store.com"]  # the owner removed the TXT record
    app.state.db._exec("UPDATE domains SET last_checked_at=0")
    r = a.post(f"/api/domains/{d['id']}/verify", json={"method": "dns"}).json()
    assert r["status"] == "pending" and r["proof_expires_at"] is None
    assert a.post("/api/runs", json=OK_RUN | {"target_url": "https://acme-store.com/"}).status_code == 403


@pytest.mark.parametrize("revoke", ["delete", "expire", "failed_recheck"])
def test_queued_run_never_starts_after_revocation(app, fake_checks, public_dns, captured, revoke):
    a = tenant_client(app, "owner@a.test", "A Org")
    d = verified_domain(app, a, fake_checks)
    run_id = a.post("/api/runs", json=OK_RUN | {"target_url": "https://acme-store.com/"}).json()["id"]
    (ctx,) = captured
    assert ctx.authorize is not None and ctx.authorize() is None

    if revoke == "delete":
        assert a.delete(f"/api/domains/{d['id']}").status_code == 200
    elif revoke == "expire":
        app.state.db._exec("UPDATE domains SET proof_expires_at=?", (time.time() - 1,))
    else:
        del fake_checks["_siteveriq.acme-store.com"]
        app.state.db._exec("UPDATE domains SET last_checked_at=0")
        a.post(f"/api/domains/{d['id']}/verify", json={"method": "dns"})
    assert "no longer verified" in ctx.authorize()

    # Dispatch through the real runner: it must refuse before starting a worker or touching the network.
    started = []
    ctx.run = lambda: started.append(True)
    from siteveriq.api import Runner

    Runner.submit(app.state.runner, ctx)
    app.state.runner.pool.shutdown(wait=True)
    run = a.get(f"/api/runs/{run_id}").json()
    assert started == []
    assert run["status"] == "cancelled" and run["stop_reason"] == "authorization_revoked"
    assert any(e["message"].startswith("Run not started: ownership") for e in run["events"])


def test_another_orgs_proof_never_authorizes_this_org(app, fake_checks, public_dns, captured):
    a = tenant_client(app, "owner@a.test", "A Org")
    b = tenant_client(app, "owner@b.test", "B Org")
    verified_domain(app, a, fake_checks)
    # B lists the same hostname; A's published record (A's token) must not verify B, even replayed via HTTP.
    db_ = b.post("/api/domains", json={"domain": "acme-store.com"}).json()
    a_token = app.state.db.list_domains(app.state.db._exec("SELECT org_id FROM domains WHERE status='verified'")
                                        .fetchone()[0])[0]["token"]
    app.state.check_http = lambda host, token, settings: dom.CheckResult(token == a_token, "replayed body")
    for method in ("dns", "http"):
        app.state.db._exec("UPDATE domains SET last_checked_at=0")
        assert b.post(f"/api/domains/{db_['id']}/verify", json={"method": method}).json()["status"] == "pending"
    assert b.post("/api/runs", json=OK_RUN | {"target_url": "https://acme-store.com/"}).status_code == 403
    assert len(captured) == 0
