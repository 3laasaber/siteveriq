"""Authorized load tests against a real local server whose capacity is known."""

import threading
import time
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi import HTTPException

from siteveriq.api import create_app
from siteveriq.load import percentile, trouble, verdict

from .conftest import tenant_client


@pytest.fixture
def site():
    """Answers at once for up to `state["room"]` requests at a time, and with 503 above that."""
    state = {"room": 1000, "delay": 0.02, "now": 0, "most": 0, "seen": []}
    lock = threading.Lock()

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            with lock:
                state["now"] += 1
                state["most"] = max(state["most"], state["now"])
                full = state["now"] > state["room"]
                state["seen"].append((self.path, self.headers["User-Agent"]))
            time.sleep(state["delay"])
            with lock:
                state["now"] -= 1
            self.send_response(503 if full else 200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            pass

    class Server(ThreadingHTTPServer):
        daemon_threads, request_queue_size = True, 128
    srv = Server(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    state["hostport"] = f"127.0.0.1:{srv.server_port}"
    yield state
    srv.shutdown()


@pytest.fixture
def app(settings, site):
    return create_app(replace(settings, allowed_private_targets=[site["hostport"]]))


@pytest.fixture
def owner(app):
    c = tenant_client(app, "owner@acme.example")
    c.org = c.get("/api/auth/me").json()["org"]["id"]
    c.post("/api/domains", json={"domain": "127.0.0.1"})
    did = app.state.db._exec("SELECT id FROM domains WHERE org_id=?", (c.org,)).fetchall()[0][0]
    app.state.db.record_domain_check(c.org, did, True, "http", "test")
    return c


def run(app, org, visitors, seconds, pages=()):
    t = app.state.load.start(org, "u", "Mona", "127.0.0.1", list(pages), visitors, seconds)
    return lambda: app.state.load.get(org, t["id"])


def wait(get, limit=40):
    end = time.time() + limit
    while (t := get())["status"] == "running" and time.time() < end:
        time.sleep(0.1)
    return t


def test_measures_growing_groups_and_says_how_many_were_served(app, owner, site):
    t = wait(run(app, owner.org, 8, 6, ["/", "/shop?q=mug"]))
    assert t["status"] == "finished", t
    assert [s["visitors"] for s in t["stages"]] == [1, 2, 4, 8] and all(s["errors"] == 0 and s["requests"] for s in t["stages"])
    assert t["verdict"] == {"served": 8, "limit": None, "why": None} and t["stages"][-1]["p95"] >= 20
    assert {p for p, _ in site["seen"]} == {"/", "/shop?q=mug"} and all("authorized" in a for _, a in site["seen"])
    assert site["most"] <= 8 and len(site["seen"]) == sum(s["requests"] for s in t["stages"])


def test_stops_by_itself_when_the_site_is_in_trouble(app, owner, site):
    site.update(room=3, delay=0.6)
    began = time.time()
    t = wait(run(app, owner.org, 24, 40))
    assert t["status"] == "stopped" and t["reason"] == "errors" and time.time() - began < 38, t
    assert t["verdict"]["why"] in ("errors", "slow") and t["verdict"]["limit"] in (6, 12, 24)
    time.sleep(1)
    n = len(site["seen"])
    time.sleep(1.5)
    assert len(site["seen"]) == n  # really silent afterwards


def test_the_stop_button_and_a_lost_proof_end_it(app, owner, site):
    get = run(app, owner.org, 4, 60)
    with pytest.raises(HTTPException) as e:
        run(app, owner.org, 1, 5)
    assert e.value.detail["code"] == "busy"
    time.sleep(1)
    assert owner.post(f"/api/load/{get()['id']}/stop").status_code == 200
    assert wait(get, 5)["reason"] == "by_person"
    get = run(app, owner.org, 4, 60)
    app.state.db._exec("UPDATE domains SET proof_expires_at=1 WHERE org_id=?", (owner.org,))
    assert wait(get, 12)["reason"] == "not_verified"


def test_who_may_start_what(app, owner, site):
    ask = lambda c, **k: c.post("/api/load", json={"host": "127.0.0.1", "visitors": 2, "seconds": 20, "authorization_confirmed": True} | k)  # noqa: E731
    assert ask(owner, authorization_confirmed=False).status_code == 400
    assert ask(owner, visitors=51).json()["detail"]["code"] == "too_much" and ask(owner, seconds=121).status_code == 422
    for page in ("http://other.example/", "/logout", "/delete?id=1", "/a b"):
        assert ask(owner, pages=[page]).json()["detail"]["code"] == "bad_page", page
    other = tenant_client(app, "other@else.example", org="Else")
    assert ask(other).status_code == 403
    app.state.db._exec("UPDATE memberships SET role='member' WHERE org_id=?", (owner.org,))
    assert ask(owner).status_code == 403
    assert not [p for p, _ in site["seen"] if "logout" in p or "delete" in p]


def test_the_arithmetic():
    assert percentile([], 0.5) is None and percentile([5, 1, 3], 0.5) == 3 and percentile(list(range(1, 101)), 0.95) == 96
    assert trouble([(0, 10, True)] * 4) is None and trouble([(0, 10, True)] * 8 + [(0, 10, False)] * 2) == "errors" and trouble([(0, 9000, True)] * 5) == "very_slow"
    s = lambda v, p95, errors=0: {"visitors": v, "requests": 100, "errors": errors, "p95": p95}  # noqa: E731
    assert verdict([s(1, 300), s(10, 500), s(20, 1500)]) == {"served": 10, "limit": 20, "why": "slow"}
    assert verdict([s(1, 900), s(10, 1500)])["limit"] is None and verdict([s(1, 100, 5)]) == {"served": None, "limit": 1, "why": "errors"}
