"""Passive monitoring: observations against real local servers, alert and recommendation lifecycles,
entitlements, tenancy and the guarantee that a check only ever requests "/"."""

import http.server
import json
import shutil
import ssl
import subprocess
import threading
import time
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from siteveriq import monitoring as mon
from siteveriq.api import create_app

from .conftest import CSRF, PASSWORD, mailed_token, tenant_client

NOW = 1_800_000_000.0


def http_obs(**kw):
    base = {"url": "https://shop.example/", "ok": True, "status": 200, "response_ms": 120, "error": None,
            "headers": {"strict-transport-security": "max-age=1", "content-security-policy": "default-src 'self'",
                        "x-content-type-options": "nosniff", "x-frame-options": "DENY",
                        "referrer-policy": "no-referrer", "server": "nginx"},
            "tls": {"not_after": NOW + 90 * 86400, "issuer": "Test CA"}}
    return base | kw


def keys(issues):
    return {i.key: i.severity for i in issues}


# ---------- evaluation rules ----------
def test_a_hardened_healthy_site_has_no_issues():
    assert mon.evaluate(http_obs(), {"a": ["1.1.1.1"], "spf": ["v=spf1 -all"], "dmarc": ["v=DMARC1; p=none"]},
                        {"a": ["1.1.1.1"]}, NOW) == []


def test_tls_expiry_thresholds_and_errors():
    soon = http_obs(tls={"not_after": NOW + 10 * 86400})
    assert keys(mon.evaluate(soon, None, None, NOW)) == {"tls_expiry": "warning"}
    sooner = http_obs(tls={"not_after": NOW + 3 * 86400})
    assert keys(mon.evaluate(sooner, None, None, NOW)) == {"tls_expiry": "critical"}
    broken = http_obs(ok=False, status=None, error="tls", tls={"error": "self-signed certificate"}, headers={})
    assert keys(mon.evaluate(broken, None, None, NOW)) == {"tls_error": "critical"}


def test_down_and_slow():
    assert keys(mon.evaluate(http_obs(ok=False, status=503), None, None, NOW)) == {"down": "critical"}
    unreachable = http_obs(ok=False, status=None, response_ms=None, error="connect: ConnectionRefusedError", tls=None)
    assert keys(mon.evaluate(unreachable, None, None, NOW)) == {"down": "critical"}
    assert keys(mon.evaluate(http_obs(response_ms=4500), None, None, NOW)) == {"slow": "warning"}


def test_header_rules():
    bare = http_obs(headers={"server": "Apache/2.4.1", "x-powered-by": "PHP/8.1"})
    found = mon.evaluate(bare, None, None, NOW)
    assert keys(found) == {"header:hsts": "warning", "header:csp": "warning", "header:nosniff": "info",
                           "header:frame": "warning", "header:referrer": "info", "disclosure:server": "info"}
    assert next(i for i in found if i.key == "disclosure:server").params["headers"] == {
        "server": "Apache/2.4.1", "x-powered-by": "PHP/8.1"}
    # CSP frame-ancestors protects against framing too; a report-only CSP counts as a CSP in place.
    h = {"content-security-policy": "frame-ancestors 'none'", "x-content-type-options": "nosniff",
         "referrer-policy": "no-referrer"}
    assert keys(mon.evaluate(http_obs(url="http://x/", headers=h, tls=None), None, None, NOW)) == {}
    h2 = h | {"content-security-policy-report-only": "default-src 'self'"}
    del h2["content-security-policy"]
    assert keys(mon.evaluate(http_obs(url="http://x/", headers=h2, tls=None), None, None, NOW)) == {
        "header:frame": "warning"}
    # HSTS is only expected over HTTPS.
    assert "header:hsts" not in keys(mon.evaluate(http_obs(url="http://x/", headers={}, tls=None), None, None, NOW))


def test_dns_rules_and_drift():
    dns = {"a": ["1.1.1.1"], "aaaa": [], "ns": ["ns1.x."], "mx": [], "spf": [], "dmarc": []}
    assert keys(mon.evaluate(http_obs(), dns, dict(dns), NOW)) == {"dns:spf": "warning", "dns:dmarc": "warning"}
    moved = dns | {"a": ["6.6.6.6"], "spf": ["v=spf1 -all"], "dmarc": ["v=DMARC1; p=none"]}
    drift = mon.evaluate(http_obs(), moved, dns, NOW)
    assert keys(drift) == {"dns_drift": "warning"}
    assert drift[0].params == {"changed": {"a": {"was": ["1.1.1.1"], "now": ["6.6.6.6"]}}}
    # A failed lookup is not reported as a change.
    failed = moved | {"a": ["<lookup failed>"]}
    assert keys(mon.evaluate(http_obs(), failed, dns, NOW)) == {}


def test_every_recommendation_has_a_change_a_rollback_and_a_note():
    for key, rec in mon.RECOMMENDATIONS.items():
        assert rec["change"] and rec["rollback"] and rec["note"], key


# ---------- real probes ----------
def test_probe_of_the_local_fixture_records_status_headers_and_timing(fixture_settings, shop_url):
    obs = mon.http_probe(shop_url + "/", fixture_settings)
    assert obs["ok"] and obs["status"] == 200 and obs["error"] is None and obs["tls"] is None
    assert obs["response_ms"] >= 0 and "content-type" in obs["headers"]


def test_probe_obeys_ssrf_rules(settings):
    obs = mon.http_probe("http://127.0.0.1/", settings)
    assert not obs["ok"] and obs["error"].startswith("refused:") and "non-public" in obs["error"]
    obs = mon.http_probe("http://10.0.0.1/", settings)
    assert not obs["ok"] and obs["error"].startswith("refused:")


@pytest.fixture(scope="module")
def tls_server(tmp_path_factory):
    """A local HTTPS server with a 5-day certificate for 127.0.0.1, issued by a throwaway test CA."""
    if not shutil.which("openssl"):
        pytest.skip("openssl not available")
    d = tmp_path_factory.mktemp("tls")

    def run(*args):
        subprocess.run(["openssl", *args], check=True, capture_output=True, cwd=d)

    run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "30",
        "-subj", "/CN=SiteVeriq Test CA", "-addext", "basicConstraints=critical,CA:TRUE",
        "-addext", "keyUsage=critical,keyCertSign,cRLSign")
    run("req", "-newkey", "rsa:2048", "-nodes", "-keyout", "srv.key", "-out", "srv.csr", "-subj", "/CN=127.0.0.1")
    (d / "ext.cnf").write_text("subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
    run("x509", "-req", "-in", "srv.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out", "srv.pem",
        "-days", "5", "-extfile", "ext.cnf")

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Strict-Transport-Security", "max-age=60")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(d / "srv.pem", d / "srv.key")
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"127.0.0.1:{srv.server_address[1]}", str(d / "ca.pem")
    srv.shutdown()


def test_probe_reads_a_real_certificate_and_flags_its_expiry(settings, tls_server):
    hostport, ca = tls_server
    s = replace(settings, allowed_private_targets=[hostport])
    obs = mon.http_probe(f"https://{hostport}/", s, cafile=ca)
    assert obs["ok"] and obs["status"] == 200, obs
    days = (obs["tls"]["not_after"] - time.time()) / 86400
    assert 4 < days <= 5 and obs["tls"]["version"].startswith("TLS")
    assert keys(mon.evaluate(obs, None, None)) == {"tls_expiry": "critical", "header:csp": "warning",
                                                   "header:nosniff": "info", "header:frame": "warning",
                                                   "header:referrer": "info", "disclosure:server": "info"}


def test_probe_refuses_an_untrusted_certificate(settings, tls_server):
    hostport, _ = tls_server
    s = replace(settings, allowed_private_targets=[hostport])
    obs = mon.http_probe(f"https://{hostport}/", s)  # system trust store: the test CA is unknown
    assert not obs["ok"] and obs["error"] == "tls" and obs["tls"]["error"]
    assert keys(mon.evaluate(obs, None, None)) == {"tls_error": "critical"}


# ---------- API, lifecycles, tenancy ----------
@pytest.fixture
def shop_control(shop_url):
    def set_(status=None, headers=None):
        httpx.post(f"{shop_url}/__fixture/monitoring", json={"status": status, "headers": headers or {}})

    set_()
    yield set_
    set_()
    httpx.post(f"{shop_url}/__fixture/verification", content=b"")


@pytest.fixture
def mapp(fixture_settings):
    return create_app(fixture_settings)


def verified_client(app, shop_url, email="owner@a.test", org="A Org"):
    c = tenant_client(app, email, org)
    d = c.post("/api/domains", json={"domain": shop_url}).json()
    httpx.post(f"{shop_url}/__fixture/verification", content=d["instructions"]["http"]["body"].encode())
    assert c.post(f"/api/domains/{d['id']}/verify", json={"method": "http"}).json()["status"] == "verified"
    return c, d


def due(app, m):
    """Run the scheduler as if the monitor's next check were due now."""
    mid = m["monitor"]["id"] if "monitor" in m else m["id"]
    row = next(x for x in app.state.db.due_monitors(time.time() + 10**7, 100) if x["id"] == mid)
    app.state.db.update_monitor(row["org_id"], mid, next_check_at=0, last_check_at=time.time() - 3600)
    assert app.state.monitoring.tick() >= 1


def hit_total(shop_url) -> int:
    return httpx.get(f"{shop_url}/__fixture/hits").json()["total"]


def site_hits_since(shop_url, total_before: int) -> list[str]:
    """Requests the fixture shop received since `total_before`, without the test's own fixture-control calls."""
    data = httpx.get(f"{shop_url}/__fixture/hits").json()
    new = data["hits"][len(data["hits"]) - (data["total"] - total_before):]
    return [h for h in new if not h.startswith("/__fixture")]


def recs(detail):
    return {r["key"]: r for r in detail["recommendations"]}


def test_only_verified_domains_can_be_monitored(mapp, shop_url, shop_control):
    c = tenant_client(mapp, "owner@a.test", "A Org")
    r = c.post("/api/monitors", json={"domain": "127.0.0.1"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "domain_not_verified"
    assert c.post("/api/monitors", json={"domain": "example.com"}).status_code == 403
    c, _ = verified_client(mapp, shop_url, "owner2@a.test", "B Org")
    assert c.post("/api/monitors", json={"domain": "127.0.0.1", "interval_min": 7}).status_code == 422


def test_first_check_is_passive_and_proposes_hardening(mapp, shop_url, shop_control):
    c, _ = verified_client(mapp, shop_url)
    before = hit_total(shop_url)
    r = c.post("/api/monitors", json={"domain": "127.0.0.1", "interval_min": 15})
    assert r.status_code == 201, r.text
    hits = site_hits_since(shop_url, before)
    assert hits == ["/"], hits  # one GET of "/", nothing else
    d = r.json()
    assert d["monitor"]["status"] == "up" and d["monitor"]["http_status"] == 200
    assert d["monitor"]["baseline"]["a"] == ["127.0.0.1"] and d["monitor"]["baseline"]["avg_response_ms"] >= 0
    assert set(recs(d)) == {"header:csp", "header:nosniff", "header:frame", "header:referrer"}
    assert all(x["status"] == "proposed" and x["proposal"]["rollback"] for x in d["recommendations"])
    assert d["alerts"] == []
    # Manual checks are rate limited.
    assert c.post(f"/api/monitors/{d['monitor']['id']}/check").status_code == 429


def test_outage_opens_an_alert_mails_admins_and_recovers(mapp, shop_url, shop_control):
    c, _ = verified_client(mapp, shop_url)
    d = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    mid = d["monitor"]["id"]
    shop_control(status=503)
    due(mapp, d)
    d = c.get(f"/api/monitors/{mid}").json()
    assert d["monitor"]["status"] == "down" and d["monitor"]["worst"] == "critical"
    (alert,) = [a for a in d["alerts"] if a["resolved_at"] is None]
    assert alert["key"] == "down" and alert["params"]["status"] == 503
    mails = [m for m in mapp.state.db.outbox("owner@a.test") if m["kind"] == "monitor"]
    assert len(mails) == 1 and "not responding" in mails[0]["subject"] and f"/monitoring/{mid}" in mails[0]["body"]
    # Still down: the alert stays open, no second mail.
    due(mapp, d)
    assert len([m for m in mapp.state.db.outbox("owner@a.test") if m["kind"] == "monitor"]) == 1
    shop_control()
    due(mapp, d)
    d = c.get(f"/api/monitors/{mid}").json()
    assert d["monitor"]["status"] == "up" and all(a["resolved_at"] for a in d["alerts"])
    assert "is back" in mapp.state.db.outbox("owner@a.test")[0]["subject"]
    assert [x["status"] for x in d["checks"]] == ["up", "down", "down", "up"]


def test_recommendation_approval_verification_regression_and_rollback(mapp, shop_url, shop_control):
    c, _ = verified_client(mapp, shop_url)
    d = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    csp = recs(d)["header:csp"]["id"]
    nosniff = recs(d)["header:nosniff"]["id"]
    r = c.post(f"/api/recommendations/{csp}/approve", json={"note": "Ship in report-only first"})
    assert r.status_code == 200
    rec = recs(r.json())["header:csp"]
    assert rec["status"] == "approved"
    assert rec["events"][-1] | {"at": 0} == {"action": "approve", "from_status": "proposed", "to_status": "approved",
                                             "actor_user_id": rec["events"][-1]["actor_user_id"],
                                             "actor_name": "Test User", "note": "Ship in report-only first", "at": 0}
    # Not every transition is allowed.
    assert c.post(f"/api/recommendations/{csp}/dismiss", json={}).status_code == 409
    assert c.post(f"/api/recommendations/{nosniff}/rollback", json={}).status_code == 409
    assert c.post(f"/api/recommendations/{csp}/explode", json={}).status_code == 404

    # The site owner applies the change; only a later check can mark it verified.
    shop_control(headers={"Content-Security-Policy-Report-Only": "default-src 'self'",
                          "X-Content-Type-Options": "nosniff"})
    due(mapp, d)
    d = c.get(f"/api/monitors/{d['monitor']['id']}").json()
    assert recs(d)["header:csp"]["status"] == "verified"
    assert recs(d)["header:csp"]["events"][-1]["actor_name"] == "IronEye"
    assert recs(d)["header:nosniff"]["status"] == "verified"  # fixed without approval: still confirmed by a check
    assert recs(d)["header:frame"]["status"] == "proposed"

    # The change is reverted on the site: the recommendation regresses to proposed.
    shop_control()
    due(mapp, d)
    d = c.get(f"/api/monitors/{d['monitor']['id']}").json()
    assert recs(d)["header:csp"]["status"] == "proposed"
    assert recs(d)["header:csp"]["events"][-1]["action"] == "regressed"

    # Approve, then record a rollback; re-approval is allowed afterwards.
    c.post(f"/api/recommendations/{csp}/approve", json={})
    r = c.post(f"/api/recommendations/{csp}/rollback", json={"note": "Broke the payment widget"})
    assert recs(r.json())["header:csp"]["status"] == "rolled_back"
    assert c.post(f"/api/recommendations/{csp}/approve", json={}).status_code == 200
    actions = [e["action"] for e in recs(c.get(f"/api/monitors/{d['monitor']['id']}").json())["header:csp"]["events"]]
    assert actions == ["proposed", "approve", "verified", "regressed", "approve", "rollback", "approve"]


def test_dns_drift_alerts_and_can_be_accepted(mapp, shop_url, shop_control):
    c, _ = verified_client(mapp, shop_url)
    d = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    real_dns = mapp.state.monitoring.probes.dns
    mapp.state.monitoring.probes.dns = lambda domain, s: {"a": ["127.0.0.2"]}
    try:
        due(mapp, d)
    finally:
        mapp.state.monitoring.probes.dns = real_dns
    mid = d["monitor"]["id"]
    d = c.get(f"/api/monitors/{mid}").json()
    (a,) = [x for x in d["alerts"] if x["resolved_at"] is None]
    assert a["key"] == "dns_drift" and a["params"]["changed"]["a"] == {"was": ["127.0.0.1"], "now": ["127.0.0.2"]}
    assert "DNS records changed" in mapp.state.db.outbox("owner@a.test")[0]["subject"]
    d = c.post(f"/api/monitors/{mid}/baseline").json()
    assert d["monitor"]["baseline"] == {"a": ["127.0.0.2"]} and all(x["resolved_at"] for x in d["alerts"])


def test_plan_limits_monitoring(mapp, shop_url, shop_control):
    c, _ = verified_client(mapp, shop_url)
    lst = c.get("/api/monitors").json()
    assert lst["allowed"] == 1 and lst["used"] == 0  # the trial includes one monitored domain
    d = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    r = c.post("/api/monitors", json={"domain": "127.0.0.1"})
    assert r.status_code == 402 and r.json()["detail"]["code"] == "monitor_limit"
    # When the trial ends, checks stop (nothing is requested from the site).
    org_id = c.get("/api/auth/me").json()["org"]["id"]
    mapp.state.db.update_subscription(org_id, status="trialing", period_end=time.time() - 1)
    before = hit_total(shop_url)
    due(mapp, d)
    assert site_hits_since(shop_url, before) == []
    assert c.get(f"/api/monitors/{d['monitor']['id']}").json()["monitor"]["status"] == "over_limit"


def test_pause_interval_and_delete(mapp, shop_url, shop_control):
    c, _ = verified_client(mapp, shop_url)
    mid = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()["monitor"]["id"]
    d = c.put(f"/api/monitors/{mid}", json={"enabled": False, "interval_min": 1440}).json()
    assert d["monitor"]["enabled"] is False and d["monitor"]["status"] == "paused" and d["monitor"]["interval_min"] == 1440
    assert mapp.state.monitoring.tick(time.time() + 10**6) == 0  # paused monitors are never due
    assert c.put(f"/api/monitors/{mid}", json={"interval_min": 5}).status_code == 422
    assert c.delete(f"/api/monitors/{mid}").status_code == 204
    assert c.get(f"/api/monitors/{mid}").status_code == 404


def test_removing_the_domain_stops_monitoring(mapp, shop_url, shop_control):
    c, dom = verified_client(mapp, shop_url)
    c.post("/api/monitors", json={"domain": "127.0.0.1"})
    assert c.delete(f"/api/domains/{dom['id']}").status_code == 200
    assert c.get("/api/monitors").json()["monitors"] == []


def test_monitoring_is_tenant_scoped_and_role_gated(mapp, shop_url, shop_control):
    a, _ = verified_client(mapp, shop_url)
    d = a.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    mid, rid = d["monitor"]["id"], d["recommendations"][0]["id"]
    b = tenant_client(mapp, "other@b.test", "B Org")
    assert b.get("/api/monitors").json()["monitors"] == []
    assert b.get(f"/api/monitors/{mid}").status_code == 404
    assert b.post(f"/api/monitors/{mid}/check").status_code == 404
    assert b.put(f"/api/monitors/{mid}", json={"enabled": False}).status_code == 404
    assert b.delete(f"/api/monitors/{mid}").status_code == 404
    assert b.post(f"/api/recommendations/{rid}/approve", json={}).status_code == 404
    # Members can read but not act.
    a.post("/api/org/invitations", json={"email": "member@a.test", "role": "member"})
    m = TestClient(mapp, headers=CSRF)
    m.post("/api/invitations/accept", json={"token": mailed_token(mapp, "member@a.test", "invite"),
                                            "display_name": "Mem", "password": PASSWORD})
    assert m.get(f"/api/monitors/{mid}").status_code == 200
    assert m.post(f"/api/recommendations/{rid}/approve", json={}).status_code == 403
    assert m.post(f"/api/monitors/{mid}/check").status_code == 403
    assert m.post("/api/monitors", json={"domain": "127.0.0.1"}).status_code == 403
    # Anonymous: nothing.
    anon = TestClient(mapp, headers=CSRF)
    assert anon.get("/api/monitors").status_code == 401
    # Members do not receive alert mail.
    assert mapp.state.db.alert_recipients(a.get("/api/auth/me").json()["org"]["id"]) == ["owner@a.test"]


def test_stored_observations_are_json(mapp, shop_url, shop_control):
    c, _ = verified_client(mapp, shop_url)
    d = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    latest = c.get(f"/api/monitors/{d['monitor']['id']}").json()["latest"]
    assert latest["http"]["status"] == 200 and json.loads(json.dumps(latest)) == latest


def test_checks_stop_if_the_domain_is_no_longer_verified(mapp, shop_url, shop_control):
    # Defence in depth: even if a monitor outlives its domain record, a check makes no request.
    c, dom = verified_client(mapp, shop_url)
    d = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    org_id = c.get("/api/auth/me").json()["org"]["id"]
    mapp.state.db.delete_domain(org_id, dom["id"])  # bypasses the API, which would also delete the monitor
    before = hit_total(shop_url)
    due(mapp, d)
    assert site_hits_since(shop_url, before) == []
    assert c.get(f"/api/monitors/{d['monitor']['id']}").json()["monitor"]["status"] == "unverified"
