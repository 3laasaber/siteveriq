"""Scans on a customer's own computer: pairing, what it may send, who may see it, and one real scan from end to end."""
import json
import threading
import time
from dataclasses import replace

import httpx
import pytest
import uvicorn

from siteveriq import companion, device_api
from siteveriq.api import create_app
from siteveriq.companion import Companion, Home, Outbox, Server, checked_server, private_address

from .conftest import _free_port, tenant_client

SHOP = "http://shop.local:3000/"
INFO = {"allow": ["shop.local:3000"], "modes": ["none"], "problem": "not_running"}
HEAD = {"X-Requested-With": "siteveriq"}


@pytest.fixture
def world(settings, monkeypatch):
    monkeypatch.setattr(device_api, "POLL_S", 0.0)
    app = create_app(settings)
    a, b = tenant_client(app, "a@example.com"), tenant_client(app, "b@example.com")

    def pair(c, name="Laptop", info=INFO):
        code = c.post("/api/devices/codes").json()["code"]
        r = c.post("/api/runner/pair", json={"code": code, "name": name, "protocol": 1, "version": "0", "info": info})
        assert r.status_code == 201, r.text
        return r.json()["device_id"], {**HEAD, "Authorization": f"Bearer {r.json()['token']}"}

    def ask(c, head, info=INFO):
        return c.post("/api/runner/next", json={"protocol": 1, "version": "0", "info": info}, headers=head)

    def start(c, device, url=SHOP, **more):
        return c.post("/api/runs", json={"target_url": url, "device": device, "authorization_confirmed": True, "max_steps": 5, "max_seconds": 60, **more})
    return type("World", (), {"app": app, "a": a, "b": b, "db": app.state.db, "devices": app.state.devices, "pair": staticmethod(pair), "ask": staticmethod(ask), "start": staticmethod(start)})


def test_a_code_pairs_one_computer_once(world):
    a = world.a
    code = a.post("/api/devices/codes").json()["code"]
    body = {"code": code.lower().replace("-", " "), "name": "Laptop", "protocol": 1, "version": "0"}
    got = a.post("/api/runner/pair", json=body)
    assert got.status_code == 201 and got.json()["organization"]
    assert a.post("/api/runner/pair", json=body).status_code == 404
    assert got.json()["token"] not in json.dumps([dict(r) for r in world.db._exec("SELECT * FROM devices")])  # only its hash
    assert code not in json.dumps([dict(r) for r in world.db._exec("SELECT * FROM device_codes")])
    old = a.post("/api/devices/codes").json()["code"]
    a.post("/api/devices/codes")  # a new code ends the one before
    assert a.post("/api/runner/pair", json={**body, "code": old}).status_code == 404
    late = a.post("/api/devices/codes").json()["code"]
    world.db._exec("UPDATE device_codes SET expires_at=?", (time.time() - 1,))
    assert a.post("/api/runner/pair", json={**body, "code": late}).status_code == 404


def test_guessing_codes_and_old_programs_are_stopped(world):
    body = {"code": "AAAA-AAAA", "name": "x", "protocol": 1, "version": "0"}
    assert world.a.post("/api/runner/pair", json={**body, "protocol": 0}).status_code == 426
    assert [world.a.post("/api/runner/pair", json=body).status_code for _ in range(11)] == [404] * 10 + [429]


def test_only_administrators_pair_and_remove_and_only_their_own(world):
    d, head = world.pair(world.a)
    assert [x["id"] for x in world.a.get("/api/devices").json()["devices"]] == [d] and world.b.get("/api/devices").json()["devices"] == []
    assert world.b.delete(f"/api/devices/{d}").status_code == 404
    assert world.start(world.b, d).status_code == 404
    world.db._exec("UPDATE memberships SET role='member' WHERE org_id=?", (world.a.get("/api/auth/me").json()["org"]["id"],))
    assert world.a.post("/api/devices/codes").status_code == 403 and world.a.delete(f"/api/devices/{d}").status_code == 403


def test_a_removed_computer_is_shut_out_and_its_scan_ends(world):
    d, head = world.pair(world.a)
    rid = world.start(world.a, d).json()["id"]
    assert world.ask(world.a, head).json()["job"]["id"] == rid
    assert world.a.delete(f"/api/devices/{d}").status_code == 200
    assert world.ask(world.a, head).status_code == 401
    assert world.a.post(f"/api/runner/runs/{rid}/sync", json={"n": 1}, headers=head).status_code == 401
    run = world.a.get(f"/api/runs/{rid}").json()
    assert (run["status"], run["stop_reason"]) == ("cancelled", "device_removed")


def test_what_may_be_tested_is_decided_before_and_on_the_computer(world, tmp_path):
    d, head = world.pair(world.a)
    assert world.start(world.a, d, "http://other.local:3000/").status_code == 400  # not opened there
    r = world.start(world.a, d, "https://example.com/")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "domain_not_verified"  # the same rule as for the server's own browser
    assert world.start(world.a, d, planner="agent", max_seconds=60).status_code == 409  # no model there
    assert world.start(world.a, d, planner="agent", mode="cloud").status_code == 409
    rid = world.start(world.a, d).json()["id"]
    job = world.ask(world.a, head).json()["job"]
    home = Home(tmp_path / "home")
    c = Companion(home, Server("", client=world.a))  # it opened nothing: the server's word is not enough
    c.server.head = head
    assert companion.Job(c.server, c.settings, c.db, job, c.machine).run() == "refused"
    run = world.a.get(f"/api/runs/{rid}").json()
    assert (run["status"], run["stop_reason"]) == ("failed", "device_refused")


def test_a_public_website_cannot_be_opened_for_changes(monkeypatch):
    monkeypatch.setattr(companion, "resolve", lambda host, port: ("93.184.215.14",) if host == "example.com" else ("192.168.1.5",))
    with pytest.raises(SystemExit):
        private_address("https://example.com")
    assert private_address("nas.home:8080") == "nas.home:8080" and private_address("http://[::1]:3000/x") == "[::1]:3000"
    for bad in ("http://example.com", "ftp://localhost", "https://a:b@example.com", "https://x.com/?a=1"):
        with pytest.raises(SystemExit):
            checked_server(bad)
    assert checked_server("https://a.example/") == "https://a.example" and checked_server("http://localhost:8000") == "http://localhost:8000"


def test_an_address_that_became_public_is_not_tested(tmp_path, monkeypatch):
    home = Home(tmp_path)
    home.save(allow=["shop.local:3000"])
    monkeypatch.setattr("siteveriq.scope.resolve", lambda h, p: ("93.184.215.14",))
    monkeypatch.setattr(companion, "validate_target", lambda url, s: device_target(url, s))
    from siteveriq.scope import validate_target
    device_target = lambda url, s: validate_target(url, s, lambda h, p: ("93.184.215.14",))  # noqa: E731
    c = Companion(home, Server("", client=httpx.Client()))
    with pytest.raises(ValueError, match="public one"):
        companion.Job(c.server, c.settings, c.db, {"id": "x", "target_url": SHOP, "origin": "http://shop.local:3000", "local": True}, c.machine).target()


STEP = {"idx": 1, "action": {"type": "visit"}, "planner": "agent", "outcome": {}, "started_at": 1, "duration_ms": 1, "screenshot": "step-001.jpg"}
FIND = {"fingerprint": "f1", "kind": "js_error", "severity": "high", "title": "t", "detail": "d", "evidence": {}}


def test_a_computer_fills_only_its_own_scan_and_only_in_the_agreed_form(world):
    a = world.a
    d, head = world.pair(a)
    _, other = world.pair(a, "Other")
    _, foreign = world.pair(world.b)
    rid = world.start(a, d).json()["id"]
    world.ask(a, head)
    at = f"/api/runner/runs/{rid}"
    for wrong in (other, foreign):
        assert a.post(f"{at}/sync", json={"n": 1}, headers=wrong).status_code == 409
    assert a.post(f"{at}/sync", json={"n": 1}, headers=HEAD).status_code == 401
    send = lambda n, rows=(), **k: a.post(f"{at}/sync", json={"n": n, "rows": rows, **k}, headers=head)  # noqa: E731
    assert send(1, [["update_run", {"status": "running"}], ["add_step", STEP], ["upsert_finding", FIND]]).status_code == 200
    assert send(1, [["upsert_finding", FIND]]).status_code == 200  # sent twice, counted once
    run = a.get(f"/api/runs/{rid}").json()
    assert run["status"] == "running" and [f["occurrences"] for f in run["findings"]] == [1] and len(run["steps"]) == 1
    for bad in (["upsert_finding", {**FIND, "severity": "terrible"}], ["add_step", {**STEP, "idx": 2, "screenshot": "../../x.jpg"}], ["drop_table", {}], ["update_run", {"status": "queued"}]):
        assert send(2, [bad]).status_code == 422, bad
    send(2, [["update_run", {"org_id": "someone", "target_url": "https://x.example", "usage": {"steps": 1}}]])
    got = world.db.get_run(rid)
    assert got["target_url"] == SHOP and got["org_id"] != "someone" and got["usage"] == {"steps": 1}
    up = lambda name, data: a.put(f"{at}/files/{name}", content=data, headers=head).status_code  # noqa: E731
    assert up("step-001.jpg", b"\xff\xd8\xff" + b"0" * 50) == 200 and up("step-002.jpg", b"<svg onload=alert(1)>") == 415 and up("live.ndjson", b"\xff\xd8\xff") == 400
    assert a.get(f"/api/runs/{rid}/artifacts/step-001.jpg").status_code == 200 and world.b.get(f"/api/runs/{rid}/artifacts/step-001.jpg").status_code == 404
    assert send(3, [["update_run", {"status": "completed", "stop_reason": "no_more_actions"}]]).status_code == 200
    assert a.get(f"/api/runs/{rid}").json()["status"] == "running"  # not before everything has arrived
    send(4, done=True)
    assert a.get(f"/api/runs/{rid}").json()["status"] == "completed" and send(5).status_code == 409


def test_what_people_ask_for_reaches_the_computer_once(world):
    a = world.a
    d, head = world.pair(a)
    rid = world.start(a, d).json()["id"]
    world.ask(a, head)
    n = iter(range(1, 99))
    sync = lambda *live: a.post(f"/api/runner/runs/{rid}/sync", json={"n": next(n), "live": list(live)}, headers=head).json()  # noqa: E731
    assert sync()["wanted"] == "running"
    assert a.post(f"/api/runs/{rid}/control", json={"action": "takeover"}).json()["mine"]
    assert (got := sync())["wanted"] == "user_control" and got["turn"] == 1
    assert a.post(f"/api/runs/{rid}/input", json={"kind": "click", "x": 0.5, "y": 0.5}).status_code == 409  # its browser is not free yet
    sync({"type": "state", "state": "user_control"})
    assert a.post(f"/api/runs/{rid}/input", json={"kind": "click", "x": 0.5, "y": 0.5}).status_code == 202
    assert [i["kind"] for i in sync()["inputs"]] == ["click"] and sync()["inputs"] == []
    sync({"type": "note", "text": "control_limit"})  # the computer ended it
    assert sync()["wanted"] == "running"
    a.post(f"/api/runs/{rid}/cancel")
    assert sync()["stop"] == "cancelled"


def test_a_silent_computer_does_not_leave_a_scan_open(world, monkeypatch):
    a = world.a
    d, head = world.pair(a)
    never, begun = (world.start(a, d).json()["id"] for _ in range(2))
    monkeypatch.setattr(device_api, "WAIT_S", 0.0)
    monkeypatch.setattr(device_api, "LEASE_S", 0.0)
    ctx = {c.run_id: c for c in world.devices.running()}
    ctx[begun].heard_at = time.monotonic() - 1
    world.devices.tidy()
    why = {rid: a.get(f"/api/runs/{rid}").json()["stop_reason"] for rid in (never, begun)}
    assert why == {never: "device_offline", begun: "device_lost"} and world.devices.running() == []


def test_a_restarted_program_does_not_go_on_with_a_half_scan(world):
    a = world.a
    d, head = world.pair(a)
    rid = world.start(a, d).json()["id"]
    assert world.ask(a, head).json()["job"]["id"] == rid == world.ask(a, head).json()["job"]["id"]  # the answer may have been lost
    a.post(f"/api/runner/runs/{rid}/sync", json={"n": 1}, headers=head)
    assert world.ask(a, head).json()["job"] is None
    assert a.get(f"/api/runs/{rid}").json()["stop_reason"] == "device_lost"


def test_the_outbox_keeps_results_and_drops_old_pictures():
    out = Outbox()
    for i in range(5):
        out.event({"type": "frame", "data": i})
    out.event({"type": "action", "n": 1})
    out.event({"type": "secret", "n": 1})
    out.row("update_run", {"usage": {"steps": 1}})
    out.row("update_run", {"usage": {"steps": 2}, "status": "running"})
    got = out.take()
    assert [e["type"] for e in got["live"]] == ["frame", "action"] and got["live"][0]["data"] == 4
    assert got["rows"] == [("update_run", {"usage": {"steps": 2}, "status": "running"})] and out.empty() and out.take() is None


@pytest.mark.browser
def test_a_real_scan_on_another_computer_from_end_to_end(fixture_settings, shop_url, tmp_path, monkeypatch):
    """A server in one place, the runner in another, HTTP between them, and a connection that breaks in the middle."""
    port = _free_port()
    app = create_app(replace(fixture_settings, allowed_private_targets=[]))  # this server itself may not reach the shop
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    threading.Thread(target=server.run, daemon=True).start()
    c = tenant_client(app, "a@example.com")
    home = Home(tmp_path / "home")
    companion.pair(home, f"http://127.0.0.1:{port}", c.post("/api/devices/codes").json()["code"], "Laptop")
    if companion.os.name == "posix":
        assert (home.file.stat().st_mode & 0o777) == 0o600
    home.save(allow=[private_address(shop_url)])
    said: list[str] = []
    runner = Companion(home, say=said.append)
    broken = {"n": 0}
    call = runner.server.http.request

    def shaky(method, path, **kw):
        got = call(method, path, **kw)
        if path.endswith("/sync") and 3 <= (broken.__setitem__("n", broken["n"] + 1) or broken["n"]) <= 5:
            raise httpx.ReadError("the answer was lost")  # the server has the data, the runner does not know it
        return got
    monkeypatch.setattr(runner.server.http, "request", shaky)
    threading.Thread(target=runner.run, daemon=True).start()

    def until(what, seconds=150):
        end = time.time() + seconds
        while time.time() < end:
            if got := what():
                return got
            time.sleep(0.2)
        raise AssertionError(f"not reached; the runner said {said}")
    device = until(lambda: (d := c.get("/api/devices").json()["devices"]) and d[0]["info"]["allow"] and d[0])
    r = c.post("/api/runs", json={"target_url": shop_url + "/", "device": device["id"], "authorization_confirmed": True, "max_steps": 12, "max_seconds": 120})
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    until(lambda: (r := app.state.runner.active.get(rid)) and r.live.last_frame)
    live = app.state.runner.active[rid].live
    seen_before_the_end = c.get(f"/api/runs/{rid}").json()["status"]
    c.post(f"/api/runs/{rid}/control", json={"action": "pause"})
    until(lambda: live.state == "paused", 40)  # said by the other computer, not by this server
    steps = len(c.get(f"/api/runs/{rid}").json()["steps"])
    time.sleep(2)
    assert len(c.get(f"/api/runs/{rid}").json()["steps"]) <= steps + 1
    c.post(f"/api/runs/{rid}/control", json={"action": "resume"})
    run = until(lambda: (d := c.get(f"/api/runs/{rid}").json())["status"] not in ("queued", "running") and d)
    runner.stop()
    server.should_exit = True
    assert seen_before_the_end == "running" and run["status"] == "completed", (run["error"], said)
    assert broken["n"] > 5 and [s["idx"] for s in run["steps"]] == sorted({s["idx"] for s in run["steps"]})
    assert {"broken_link", "a11y_img_alt"} <= {f["kind"] for f in run["findings"]}
    report = c.get(f"/api/runs/{rid}/report.json").json()
    assert report["artifacts"] and all(x["intact"] for x in report["artifacts"] if x["sha256_recorded"])  # every picture arrived as it was made
    assert run["recording"] and c.get(f"/api/runs/{rid}/recording").status_code == 200


@pytest.mark.browser
def test_the_browser_is_limited_and_ends_with_its_program(tmp_path):
    """On every system the runner supports: Linux by process group and rlimits, Windows by a job object."""
    from siteveriq.machine import memory
    from siteveriq.worker_client import WorkerProcess
    total, free = memory()
    assert total > 1000 and 0 < free <= total
    w = WorkerProcess(memory_mb=6000 if companion.platform.system() == "Windows" else 0)
    try:
        assert w.call({"cmd": "init", "config": {"origin": "http://127.0.0.1:1", "host_resolver_rules": "MAP * ~NOTFOUND", "artifact_dir": str(tmp_path)}}, 60)["ok"]
        if w.job:
            assert 20 < w.job.peak_mb() < 6000
            w.job.close()  # as if this program had ended
        else:
            w.kill()
        assert w.proc.wait(10) is not None
    finally:
        w.kill()
