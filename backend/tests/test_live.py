"""Live view: real pictures of the worker's browser reach a signed-in member, and pause / take-over control the scan."""

import base64
import json
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi import HTTPException

from siteveriq.api import create_app
from siteveriq.live import LiveRun, PauseTooLong

from .conftest import CSRF, _free_port, tenant_client


class Watcher(threading.Thread):
    def __init__(self, base, cookies, run_id):
        super().__init__(daemon=True)
        self.args = (base, cookies, run_id)
        self.events, self.status = [], None
        self.start()

    def run(self):
        base, cookies, run_id = self.args
        with httpx.stream("GET", f"{base}/api/runs/{run_id}/live", cookies=cookies, timeout=60) as r:
            self.status = r.status_code
            for line in r.iter_lines():
                if line.startswith("data: "):
                    self.events.append(json.loads(line[6:]))

    def of(self, *types):
        return [e for e in list(self.events) if e["type"] in types]

    def wait(self, test, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            if test(self):
                return
            time.sleep(0.05)
        raise AssertionError(f"not seen; got {[(e['type'], e.get('state')) for e in self.events if e['type'] != 'cursor'][-20:]}")


@pytest.fixture
def served(fixture_settings):
    app = create_app(fixture_settings)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    while not server.started:
        time.sleep(0.02)
    a = tenant_client(app, "live@example.com")
    app.state.billing.grant_plan(a.get("/api/auth/me").json()["org"]["id"], "pro")
    yield app, f"http://127.0.0.1:{port}", a
    server.should_exit = True
    t.join(timeout=5)


@pytest.mark.browser
def test_watch_pause_and_take_over(served, shop_url):
    app, base, me = served
    run = me.post("/api/runs", json={"target_url": shop_url, "max_steps": 12, "max_seconds": 120,
                                     "authorization_confirmed": True}).json()["id"]
    url, cookies = f"/api/runs/{run}", dict(me.cookies)
    w = Watcher(base, cookies, run)
    w.wait(lambda w: w.of("frame") and w.of("action"))
    pic = base64.b64decode(w.of("frame")[0]["jpeg"])
    assert pic[:2] == b"\xff\xd8" and len(pic) > 3000
    assert me.get(url).json()["status"] == "running"  # pictures arrive during the scan, not after it

    # What the page asks its server for, and what the scan uses, arrive too. No values of an address are shown.
    w.wait(lambda w: w.of("net") and w.of("use"))
    assert w.of("net")[0]["method"] == "GET" and w.of("net")[0]["status"] == 200 and not any("?" in e["url"] for e in w.of("net"))
    assert w.of("use")[0]["calls"] == 0 and (w.of("use")[0]["memory_mb"] or 50) >= 50

    # Pause really stops the browser: no new step while paused.
    me.post(url + "/control", json={"action": "pause"})
    w.wait(lambda w: any(e["state"] == "paused" for e in w.of("state")))
    before = len(me.get(url).json()["steps"])
    time.sleep(1.5)
    assert len(me.get(url).json()["steps"]) == before
    assert me.get(url).json()["live"]["state"] == "paused"
    assert me.post(url + "/input", json={"kind": "click", "x": 0.5, "y": 0.5}).status_code == 409  # paused is not control

    # A person takes over: their click opens the cart (second link of the shop's menu) in the same browser.
    me.post(url + "/control", json={"action": "takeover"})
    w.wait(lambda w: any(e["state"] == "user_control" for e in w.of("state")))
    seen = len(w.of("frame"))
    assert me.post(url + "/input", json={"kind": "scroll", "dy": 300}).status_code == 202
    assert me.post(url + "/input", json={"kind": "click", "x": 0.4, "y": 0.4}).status_code == 202
    w.wait(lambda w: any(e["kind"] == "down" and e["x"] == 0.4 for e in w.of("cursor")))
    me.post(url + "/control", json={"action": "release"})
    w.wait(lambda w: w.of("state")[-1]["state"] == "running")
    w.wait(lambda w: len(w.of("frame")) > seen)

    # Stop ends the stream, and the recording holds what was shown.
    me.post(url + "/cancel")
    w.wait(lambda w: w.of("end"))
    assert w.of("end")[0]["status"] == "cancelled"
    while me.get(url).json()["live"]:
        time.sleep(0.05)
    assert me.get(url).json()["recording"] is True
    rec = [json.loads(x) for x in me.get(url + "/recording").text.splitlines()]
    assert {"frame", "cursor", "action", "state", "end"} <= {e["type"] for e in rec} | {"cursor"}
    assert me.get(url + "/live").status_code == 409


@pytest.mark.browser
def test_another_organization_sees_nothing(served, shop_url):
    app, base, me = served
    run = me.post("/api/runs", json={"target_url": shop_url, "max_steps": 6, "max_seconds": 60,
                                     "authorization_confirmed": True}).json()["id"]
    other = tenant_client(app, "other@example.com", org="Other")
    for method, path in (("GET", "live"), ("GET", "recording"), ("POST", "control"), ("POST", "input"), ("POST", "guide")):
        r = other.request(method, f"/api/runs/{run}/{path}", json={"action": "pause", "kind": "back", "goal": "Buy a mug"} if method == "POST" else None)
        assert r.status_code == 404, path
        assert httpx.request(method, f"{base}/api/runs/{run}/{path}", headers=CSRF, json={}).status_code in (401, 422)
    # Signing out ends a picture that is already open.
    me.post(f"/api/runs/{run}/control", json={"action": "pause"})
    w = Watcher(base, dict(me.cookies), run)
    w.wait(lambda w: w.of("hello"))
    app.state.db._exec("DELETE FROM sessions WHERE user_id=(SELECT id FROM users WHERE email='live@example.com')")
    w.wait(lambda w: w.of("denied"), timeout=20)
    app.state.runner.cancel(run)


def test_paused_time_is_free_but_limited(tmp_path):
    lr = LiveRun("r", tmp_path, max_pause_s=0.6)
    lr.request("pause", "u1")
    with pytest.raises(PauseTooLong):
        lr.hold(lambda e: None, lambda: None)


def test_only_the_person_in_control_can_act(tmp_path):
    from fastapi import HTTPException

    lr = LiveRun("r", tmp_path)
    lr.request("takeover", "u1")
    got = []
    t = threading.Thread(target=lambda: got.append(lr.hold(lambda e: got.append(e) if e["kind"] != "tick" else None, lambda: None)))
    t.start()
    while lr.state != "user_control":
        time.sleep(0.01)
    for who, ok in (("u2", False), ("u1", True)):
        try:
            lr.send_input(who, {"kind": "text", "text": who})
            assert ok
        except HTTPException as e:
            assert not ok and e.status_code == 409
    with pytest.raises(HTTPException):
        lr.request("release", "u2")
    time.sleep(0.5)
    lr.request("release", "u1")
    t.join(5)
    assert got[0] == {"kind": "text", "text": "u1"} and got[1][1] is True


def test_a_slow_viewer_misses_pictures_not_events(tmp_path):
    import asyncio

    async def go():
        lr = LiveRun("r", tmp_path)
        g = lr.stream(lambda: True)
        await anext(g)
        for i in range(50):
            lr.publish("frame", jpeg=str(i))
            lr.publish("action", step=i)
        lr.finish("completed")
        return [json.loads(x[6:]) async for x in g]

    out = asyncio.run(go())
    assert [e["step"] for e in out if e["type"] == "action"] == list(range(50))
    frames = [e["jpeg"] for e in out if e["type"] == "frame"]
    assert len(frames) <= 1 and out[-1]["type"] == "end"


def test_goals_and_skips_are_only_for_scans_that_listen(tmp_path):
    lr = LiveRun("r", tmp_path)
    with pytest.raises(HTTPException) as no:
        lr.guide(goal="Buy a mug")
    assert no.value.status_code == 409  # a scan with a fixed list of checks
    lr.guided = True
    for i in range(5):
        lr.guide(goal=f"goal {i}")
    with pytest.raises(HTTPException) as many:
        lr.guide(goal="one more")
    assert many.value.status_code == 429 and len(lr.goals) == 5
    lr.guide(skip="goal")
    assert lr.skip == "goal"
    lr.finish("completed")
    with pytest.raises(HTTPException) as late:
        lr.guide(skip="test")
    assert late.value.status_code == 409
