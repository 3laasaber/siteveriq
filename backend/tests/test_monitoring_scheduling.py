"""Bounded probes and safe scheduling: overall HTTP/DNS deadlines, exactly-once claims across duplicate
schedulers, recovery of abandoned claims, global and per-organization caps, and no request after a proof
lapses."""

import socket
import threading
import time
from dataclasses import replace

import httpx
import pytest

from siteveriq import monitoring as mon
from siteveriq.monitoring_api import Monitoring

from .test_monitoring import due, hit_total, site_hits_since, verified_client  # noqa: F401
from .test_monitoring import mapp, shop_control  # noqa: F401  (fixtures)


# ---------- deadlines ----------
@pytest.fixture
def drip_server():
    """A raw TCP server that never finishes: it starts a response and then sends one byte every 100 ms."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(8)
    stop = threading.Event()

    def serve(conn):
        try:
            conn.recv(4096)
            conn.sendall(b"HTTP/1.1 200 OK\r\nX-Slow: ")
            while not stop.is_set():
                conn.sendall(b"a")
                time.sleep(0.1)
        except OSError:
            pass
        finally:
            conn.close()

    def accept():
        while not stop.is_set():
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=serve, args=(conn,), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    yield f"127.0.0.1:{srv.getsockname()[1]}"
    stop.set()
    srv.close()


def test_a_drip_feeding_server_cannot_hold_a_check_past_its_deadline(settings, drip_server):
    s = replace(settings, allowed_private_targets=[drip_server])
    started = time.monotonic()
    obs = mon.http_probe(f"http://{drip_server}/", s, timeout=5.0, deadline_s=1.0)
    elapsed = time.monotonic() - started
    assert obs["error"] == "deadline" and not obs["ok"] and obs["status"] is None, obs
    assert elapsed < 2.5, elapsed  # each byte would reset a per-read timeout; the overall deadline does not


def test_a_silent_tls_handshake_is_bounded_too(settings):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)  # accepts at the kernel level, never answers the ClientHello
    hostport = f"127.0.0.1:{srv.getsockname()[1]}"
    try:
        started = time.monotonic()
        obs = mon.http_probe(f"https://{hostport}/", replace(settings, allowed_private_targets=[hostport]),
                             timeout=5.0, deadline_s=1.0)
        assert not obs["ok"] and time.monotonic() - started < 2.5, obs
    finally:
        srv.close()


def test_dns_lookups_share_one_deadline(settings, monkeypatch):
    import dns.exception
    import dns.resolver

    calls = []

    def slow_resolve(name, rtype, lifetime):
        calls.append((name, rtype, lifetime))
        time.sleep(min(lifetime, 0.4))
        raise dns.exception.Timeout()

    monkeypatch.setattr(dns.resolver, "resolve", slow_resolve)
    started = time.monotonic()
    obs = mon.dns_observe("slow.example", settings, deadline_s=1.0)
    assert time.monotonic() - started < 1.6
    assert all(lifetime <= 1.0 for *_, lifetime in calls)
    flat = [v for vals in obs.values() for v in vals]
    assert "<lookup skipped: deadline>" in obs["a"] + obs["aaaa"] + obs["ns"] + obs["mx"]
    assert len(calls) < 6 and set(flat) <= {"<lookup failed>", "<lookup skipped: deadline>"}


# ---------- claims, restarts, duplicate schedulers ----------
def test_two_schedulers_ticking_at_once_check_a_due_monitor_once(mapp, shop_url, shop_control):
    c, _ = verified_client(mapp, shop_url)
    d = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    mid = d["monitor"]["id"]
    org_id = c.get("/api/auth/me").json()["org"]["id"]
    db = mapp.state.db
    first = mapp.state.monitoring
    # A second process (or a new one starting before the old one stopped) sharing the same database.
    second = Monitoring(db, first.settings, first.billing, first.mailer)
    db.update_monitor(org_id, mid, next_check_at=0, last_check_at=time.time() - 3600)
    checks_before = len(db.monitor_checks(org_id, mid, 100))
    before = hit_total(shop_url)
    now = time.time()
    barrier = threading.Barrier(4)
    done = []

    def run(svc):
        barrier.wait()
        done.append(svc.tick(now))

    threads = [threading.Thread(target=run, args=(svc,)) for svc in (first, second, first, second)]
    [t.start() for t in threads]
    [t.join(10) for t in threads]
    assert sorted(done) == [0, 0, 0, 1]
    assert len(db.monitor_checks(org_id, mid, 100)) == checks_before + 1
    assert site_hits_since(shop_url, before) == ["/"]


def test_an_abandoned_claim_becomes_due_again_after_its_lease(mapp, shop_url, shop_control):
    c, _ = verified_client(mapp, shop_url)
    d = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    mid = d["monitor"]["id"]
    org_id = c.get("/api/auth/me").json()["org"]["id"]
    db, svc = mapp.state.db, mapp.state.monitoring
    now = time.time()
    db.update_monitor(org_id, mid, next_check_at=now - 1)
    # A scheduler claims the check and then dies before running it (crash, deploy, OOM).
    assert db.claim_monitor(mid, now - 1, now, svc.settings.monitor_claim_lease_s)
    assert not db.claim_monitor(mid, now - 1, now, svc.settings.monitor_claim_lease_s)  # nobody else wins it
    checks_before = len(db.monitor_checks(org_id, mid, 100))
    assert svc.tick(now + 1) == 0  # still leased: not checked twice
    later = now + svc.settings.monitor_claim_lease_s + 1
    assert svc.tick(later) == 1  # the lease ran out: the check is picked up again
    assert len(db.monitor_checks(org_id, mid, 100)) == checks_before + 1


def test_a_lapsed_proof_means_no_request_at_all(mapp, shop_url, shop_control):
    c, dom = verified_client(mapp, shop_url)
    d = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    db = mapp.state.db
    db._exec("UPDATE domains SET proof_expires_at=? WHERE id=?", (time.time() - 1, dom["id"]))
    before = hit_total(shop_url)
    due(mapp, d)
    assert site_hits_since(shop_url, before) == []
    assert c.get(f"/api/monitors/{d['monitor']['id']}").json()["monitor"]["status"] == "unverified"
    assert c.post(f"/api/monitors/{d['monitor']['id']}/check").json()["monitor"]["status"] == "unverified"
    assert site_hits_since(shop_url, before) == []


# ---------- caps ----------
def test_concurrency_slots_cap_the_process_and_each_organization(fixture_settings):
    s = replace(fixture_settings, monitor_max_concurrent=3, monitor_max_concurrent_per_org=2)
    svc = Monitoring(None, s, None, None)
    assert svc.try_slot("a") and svc.try_slot("a")
    assert not svc.try_slot("a")  # per-organization cap
    assert svc.try_slot("b")
    assert not svc.try_slot("c")  # process-wide cap
    svc.release_slot("a")
    assert svc.try_slot("a")  # released slots are reusable
    assert not svc.try_slot("c")
    svc.release_slot("b")
    assert svc.try_slot("c")


def test_a_busy_organization_gets_429_for_a_manual_check(mapp, shop_url, shop_control):
    c, _ = verified_client(mapp, shop_url)
    d = c.post("/api/monitors", json={"domain": "127.0.0.1"}).json()
    org_id = c.get("/api/auth/me").json()["org"]["id"]
    svc = mapp.state.monitoring
    mapp.state.db.update_monitor(org_id, d["monitor"]["id"], last_check_at=time.time() - 3600)
    held = [svc.try_slot(org_id) for _ in range(svc.settings.monitor_max_concurrent_per_org)]
    assert all(held)
    try:
        r = c.post(f"/api/monitors/{d['monitor']['id']}/check")
        assert r.status_code == 429 and "Too many checks" in r.json()["detail"]
    finally:
        for _ in held:
            svc.release_slot(org_id)
    assert c.post(f"/api/monitors/{d['monitor']['id']}/check").status_code == 200


def test_one_organization_cannot_take_a_whole_scheduler_pass(fixture_settings, tmp_path):
    from siteveriq.db import Database

    db = Database(tmp_path / "fair.db")
    s = replace(fixture_settings, monitor_per_org_per_tick=2)
    svc = Monitoring(db, s, None, None)
    for i in range(6):
        db.add_monitor("org-big", f"big{i}.example", 60, "u")
    db.add_monitor("org-small", "small.example", 60, "u")
    db._exec("UPDATE monitors SET next_check_at=1")  # all due, the big organization's first
    db._exec("UPDATE monitors SET next_check_at=2 WHERE org_id='org-small'")
    seen = []
    svc.check = lambda m, trigger, now=None: seen.append(m["org_id"])  # scheduling policy only
    assert svc.tick(now=100.0, limit=3) == 3
    assert seen.count("org-big") == 2 and seen.count("org-small") == 1
