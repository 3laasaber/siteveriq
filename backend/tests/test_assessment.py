"""The authorized security assessment, against a small local site that has every fault or none."""

import html
import sqlite3
import threading
import time
import traceback
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

import pytest

from siteveriq.api import create_app
from siteveriq.assessment import TESTS, Assessment, Halted
from siteveriq.scope import validate_target

from .conftest import tenant_client

LINKS = ('<a href="/">Home</a><a href="/shop?q=mug">Shop</a><a href="/item?id=1">Item</a><a href="/go?next=/shop">Go</a><a href="/logout">Sign out</a>'
         '<a href="/item?id=1&delete=1">Remove</a><a href="http://other.example/x?q=1">Partner</a><script src="/static/js/app.js"></script>'
         '<form action="/shop"><input name="q"><input type="password" name="p"></form><form method="post" action="/order"><input name="qty"></form>')


@pytest.fixture
def site():
    state = {"faulty": True, "delay": 0.0, "seen": [], "down": False}

    class H(BaseHTTPRequestHandler):
        def answer(self, status, body, **headers):
            data = body.encode()
            self.send_response(status)
            for k, v in ({"Content-Type": "text/html; charset=utf-8", "Content-Length": str(len(data))} | {k.replace("_", "-"): v for k, v in headers.items()}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            state["seen"].append((self.command, self.path, time.monotonic()))
            time.sleep(state["delay"])
            if state["down"]:
                return self.answer(503, "busy")
            p, faulty = urlsplit(self.path), state["faulty"]
            q = {k: v[0] for k, v in parse_qs(p.query, keep_blank_values=True).items()}
            cors = {"Access_Control_Allow_Origin": self.headers["Origin"], "Access_Control_Allow_Credentials": "true"} if faulty and self.headers["Origin"] else {}
            if p.path == "/":
                host = self.headers["X-Forwarded-Host"] if faulty and self.headers["X-Forwarded-Host"] else self.headers["Host"]
                return self.answer(200, f'<h1>Shop</h1><a href="http://{host}/account">Account</a>{LINKS}', **cors)
            if p.path == "/shop":
                term = q.get("q", "")
                return self.answer(200, f"<h1>Results for {term if faulty else html.escape(term)}</h1>{LINKS}", **cors)
            if p.path == "/item":
                db = sqlite3.connect(":memory:")
                db.execute("CREATE TABLE items (id INTEGER, name TEXT)")
                db.execute("INSERT INTO items VALUES (1, 'Mug')")
                try:
                    row = (db.execute(f"SELECT name FROM items WHERE id='{q.get('id')}'") if faulty else db.execute("SELECT name FROM items WHERE id=?", (q.get("id"),))).fetchone()
                except sqlite3.Error:
                    return self.answer(500, "<pre>" + html.escape(traceback.format_exc(), quote=False) + "</pre>")
                return self.answer(200 if row else 404, f"<h1>{row[0] if row else 'Not found'}</h1>")
            if p.path == "/go":
                to = q.get("next", "/")
                return self.answer(302, "", Location=to if faulty or to.startswith("/") and not to.startswith("//") else "/")
            if p.path == "/static/js/" and faulty:
                return self.answer(200, "<title>Index of /static/js/</title><a href='app.js'>app.js</a>")
            return self.answer(404, f"<h1>No page {quote(p.path)}</h1>")

        def do_TRACE(self):
            state["seen"].append(("TRACE", self.path, time.monotonic()))
            if state["faulty"]:
                return self.answer(200, f"TRACE / HTTP/1.1\r\n{self.headers}", Content_Type="message/http")
            return self.answer(405, "")

        def do_POST(self):
            state["seen"].append(("POST", self.path, time.monotonic()))
            self.answer(200, "")

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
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
    prove(app, c, "127.0.0.1")
    return c


def prove(app, c, host):
    assert c.post("/api/domains", json={"domain": host}).status_code == 201
    did = app.state.db._exec("SELECT id FROM domains WHERE org_id=? AND hostname=?", (c.org, host)).fetchall()[0][0]
    app.state.db.record_domain_check(c.org, did, True, "http", "test")


def ask(c, **k):
    return c.post("/api/assessments", json={"host": "127.0.0.1", "authorization_confirmed": True} | k)


def wait(c, aid, limit=60):
    end = time.time() + limit
    while (a := c.get(f"/api/assessments/{aid}").json())["status"] == "running" and time.time() < end:
        time.sleep(0.1)
    return a


def test_every_fault_is_found_twice_and_nothing_is_changed(owner, site):
    a = wait(owner, ask(owner).json()["id"])
    assert (a["status"], a["reason"]) == ("finished", "finished"), a
    r = a["result"]
    assert sorted(f["kind"] for f in r["findings"]) == sorted(TESTS), r["findings"]
    by = {f["kind"]: f for f in r["findings"]}
    assert (by["markup"]["path"], by["markup"]["field"]) == ("/shop", "q") and "<iye" in by["markup"]["observed"]
    assert (by["sql_error"]["path"], by["sql_error"]["field"]) == ("/item", "id")
    assert (by["open_redirect"]["path"], by["open_redirect"]["field"]) == ("/go", "next") and ".invalid/" in by["open_redirect"]["observed"]
    assert by["cors"]["request"]["headers"]["Origin"].endswith(".invalid") and by["listing"]["path"] == "/static/js/"
    assert all(t["state"] == "done" and t["places"] for t in r["tests"].values()) and r["requests"] == len(site["seen"])
    assert {m for m, _, _ in site["seen"]} == {"GET", "TRACE"}
    assert not [p for _, p, _ in site["seen"] if "logout" in p or "delete" in p or "other" in p]
    times = [t for _, _, t in site["seen"]]
    assert max(sum(1 for t in times if s <= t < s + 1) for s in times) <= 12  # ten a second, and the clock of another thread


def test_the_repaired_site_has_no_finding(owner, site):
    site["faulty"] = False
    a = wait(owner, ask(owner).json()["id"])
    assert a["status"] == "finished" and a["result"]["findings"] == [] and all(t["places"] for t in a["result"]["tests"].values()), a


def test_only_a_proven_local_copy_and_only_an_admin(app, owner, site, monkeypatch):
    assert ask(owner, authorization_confirmed=False).status_code == 400
    prove(app, owner, "example.com")  # control is proven, but it is a live site
    monkeypatch.setattr("siteveriq.assessment.validate_target", lambda url, s: validate_target(url, s, resolver=lambda h, p: ("93.184.216.34",)))
    r = ask(owner, host="example.com")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "local_copy_only"
    assert owner.get("/api/assessments").json()["hosts"] == ["127.0.0.1"]
    other = tenant_client(app, "other@else.example", org="Else")
    assert ask(other).json()["detail"]["code"] == "domain_not_verified"
    app.state.db._exec("UPDATE memberships SET role='member' WHERE org_id=?", (owner.org,))
    assert ask(owner).status_code == 403
    assert not site["seen"]


def test_stop_and_a_lost_proof_end_it_and_other_organizations_see_nothing(app, owner, site):
    site["delay"] = 0.3
    aid = ask(owner).json()["id"]
    assert ask(owner).json()["detail"]["code"] == "busy"
    other = tenant_client(app, "other@else.example", org="Else")
    assert other.get(f"/api/assessments/{aid}").status_code == 404 and other.post(f"/api/assessments/{aid}/stop").status_code == 404
    assert other.get("/api/assessments").json()["assessments"] == []
    time.sleep(0.7)
    assert owner.post(f"/api/assessments/{aid}/stop").status_code == 200
    a = wait(owner, aid, 5)
    assert (a["status"], a["reason"]) == ("stopped", "by_person") and {t["state"] for t in a["result"]["tests"].values()} == {"not_finished"}
    n = len(site["seen"])
    time.sleep(1)
    assert len(site["seen"]) == n
    aid = ask(owner).json()["id"]
    app.state.db._exec("UPDATE domains SET proof_expires_at=1 WHERE org_id=?", (owner.org,))
    assert wait(owner, aid, 15)["reason"] == "not_verified"


def test_a_site_in_trouble_and_the_limits_end_it(settings, site):
    target = validate_target(f"http://{site['hostport']}/", replace(settings, allowed_private_targets=[site["hostport"]]))
    make = lambda: Assessment("x", target, lambda: True, lambda r: None)  # noqa: E731
    site["down"] = True
    job = make()
    with pytest.raises(Halted):
        for _ in range(9):
            job.ask("/")
    assert job.why == "errors" and len(site["seen"]) == 5
    site.update(down=False, seen=[])
    job = make()
    job.max_requests = 12
    why, result = job.run()
    assert why == "requests" and result["requests"] == len(site["seen"]) == 12 and "not_finished" in {t["state"] for t in result["tests"].values()}
    job = make()
    job.max_seconds = 0.5
    assert job.run()[0] == "time"
    for bad in (("/delete?id=1", "GET"), ("/", "POST")):
        with pytest.raises(ValueError):
            make().ask(bad[0], method=bad[1])
