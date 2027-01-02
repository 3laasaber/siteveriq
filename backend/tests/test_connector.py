"""The connector on a customer's server, against a real dashboard, a real small site and the stand-in for Cloudflare, all over HTTP.

Time is the only thing that is not real: every look happens one minute after the one before."""

import json
import threading
import time
from dataclasses import replace

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from labs.edge import TOKEN, create_app as stand_in
from siteveriq import connector_api
from siteveriq.api import create_app
from siteveriq.connector.agent import Agent
from siteveriq.connector.config import ConfigError, load
from siteveriq.connector.link import Refused
from siteveriq.connector.store import Store

from .conftest import _free_port, tenant_client
from .test_edge import prove

HEAD = {"X-Requested-With": "siteveriq"}


def site():
    """A small site whose owner can lose a header, lose the application, or have it fail."""
    app = FastAPI(docs_url=None)
    s = app.state
    s.headers, s.up, s.requests, s.errors = {"x-frame-options": "SAMEORIGIN", "x-content-type-options": "nosniff"}, True, 0, 0

    @app.get("/health")
    def health():
        return JSONResponse({"requests": s.requests, "errors": s.errors, "secret": "must never leave"}, 200 if s.up else 503)

    @app.get("/{path:path}")
    def page(path: str):
        return JSONResponse({"page": path, "private": "customer data"}, 200 if s.up else 503, headers=s.headers)
    return app


class Served:
    def __init__(self, app, port=None):
        self.app, self.port = app, port or _free_port()
        self.start()

    def start(self):
        self.server = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="error", lifespan="off", timeout_graceful_shutdown=1))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        while not self.server.started:
            time.sleep(0.01)

    def stop(self):
        self.server.should_exit = True
        self.thread.join(5)


@pytest.fixture
def world(settings, tmp_path):
    w = type("World", (), {})()
    origin = Served(site())
    edge = Served(stand_in(f"http://127.0.0.1:{origin.port}"))
    w.origin, w.edge, w.shop = origin.app.state, edge.app.state, f"http://127.0.0.1:{edge.port}"
    w.app = create_app(replace(settings, allowed_private_targets=[f"127.0.0.1:{edge.port}"]))
    w.dash = Served(w.app)
    w.owner = tenant_client(w.app, "owner@acme.example")
    w.org, w.domain = prove(w.app, w.owner)
    (tmp_path / "token").write_text(TOKEN)
    w.clock = time.time()
    w.env = {"IRONEYE_SERVER": f"http://127.0.0.1:{w.dash.port}", "IRONEYE_SITE": w.shop + "/", "IRONEYE_HEALTH": f"http://127.0.0.1:{origin.port}/health", "IRONEYE_JOURNEYS": "/cart,/checkout",
             "IRONEYE_MODE": "guard", "IRONEYE_ALLOW": "frame,nosniff", "IRONEYE_PROVIDER_API": f"http://127.0.0.1:{edge.port}/client/v4", "IRONEYE_PROVIDER_TOKEN_FILE": str(tmp_path / "token")}

    def agent(name="one", code=True, **env):
        cfg = load({**w.env, "IRONEYE_STATE": str(tmp_path / name), **env})
        a = Agent(cfg, Store(cfg.state), now=lambda: w.clock)
        if code:
            a.enrol(w.owner.post("/api/connectors/codes", json={"host": "127.0.0.1"}).json()["code"])
        return a

    def go(a, looks=1, every=60):
        for _ in range(looks):
            w.clock += every
            a.tick()
        return a

    def shown(a):
        return w.owner.get(f"/api/connectors/{a.store.data['identity']['id']}").json()
    w.agent, w.go, w.shown = agent, go, shown
    w.mails = lambda: [r[0] for r in w.app.state.db._exec("SELECT subject FROM outbox WHERE kind='monitor' ORDER BY id").fetchall()]
    w.news = lambda a: [(e["kind"], e["key"]) for e in reversed(w.shown(a)["events"]) if e["kind"] != "change"]
    w.rules = lambda: (w.edge.ruleset or {}).get("rules", [])
    yield w
    for x in (w.dash, edge, origin):
        x.stop()


def state(w, a, key):
    return next(k["state"] for k in w.shown(a)["keys"] if k["key"] == key)


def approve(w, a, measure="frame"):
    r = w.owner.post(f"/api/connectors/{a.store.data['identity']['id']}/changes", json={"measure": measure})
    assert r.status_code == 201, r.text
    return r.json()["changes"][0]["id"]


def phase(a, id_=None):
    ops = a.store.data["ops"]
    return (ops[id_] if id_ else list(ops.values())[-1])["phase"]


def test_the_whole_way_from_a_lost_header_to_a_change_that_is_taken_back(world):
    w = world
    a = w.go(w.agent(), 2)
    s = w.shown(a)
    assert (s["monitor"], s["provider"], s["policy"], s["proposals"]) == ("running", "connected", "none", [])
    del w.origin.headers["x-frame-options"]
    w.go(a, 2)
    assert w.news(a) == []  # twice is not yet lasting
    w.go(a, 4)
    assert w.news(a) == [("opened", "header:x-frame-options")] and len(w.mails()) == 1
    offer = w.shown(a)["proposals"]
    assert offer == [{"measure": "frame", "header": "x-frame-options", "value": "SAMEORIGIN", "possible": True}] and w.rules() == []
    id_ = approve(w, a)
    assert w.shown(a)["policy"] == "waiting" and w.rules() == []  # nothing happens before the connector has asked
    w.go(a)
    assert w.shown(a)["changes"][0]["phase"] == "waiting" or phase(a, id_) == "queued"
    w.go(a, 4)
    assert phase(a, id_) == "active" and [r["ref"] for r in w.rules()] == [f"ironeye-{id_}"]
    w.go(a, 2)
    s = w.shown(a)
    assert s["policy"] == "verified" and s["changes"][0]["phase"] == "active" and w.news(a)[-1] == ("recovered", "header:x-frame-options")
    assert w.owner.delete(f"/api/connectors/{s['id']}/changes/{id_}").status_code == 200
    w.go(a, 2)
    assert phase(a, id_) == "undone" and w.rules() == [] and w.shown(a)["policy"] == "none"


def test_a_change_that_breaks_the_site_is_taken_back_without_being_told(world):
    w = world
    a = w.go(w.agent(), 1)
    del w.origin.headers["x-frame-options"]
    w.go(a, 4)
    w.edge.break_site = True
    id_ = approve(w, a)
    w.go(a, 5)
    op = a.store.data["ops"][id_]
    assert (op["phase"], op["why"]) == ("undone", "site_changed") and w.rules() == []
    assert w.shown(a)["changes"][0]["why"] == "site_changed" and state(w, a, "site") == "well"


def test_a_change_without_effect_is_taken_back(world):
    w = world
    a = w.go(w.agent(), 1)
    del w.origin.headers["x-frame-options"]
    w.go(a, 4)
    w.edge.ignore_rules = True
    approve(w, a)
    w.go(a, 8)
    assert list(a.store.data["ops"].values())[0]["why"] == "no_effect" and phase(a) == "undone" and w.rules() == []


def test_a_restart_in_the_middle_goes_on_from_what_is_there(world):
    w = world
    a = w.go(w.agent(), 1)
    del w.origin.headers["x-frame-options"]
    w.go(a, 4)
    id_ = approve(w, a)
    w.go(a)
    real = a.guard.applying
    a.guard.applying = lambda *_: (_ for _ in ()).throw(KeyboardInterrupt)  # the program dies right after the call
    with pytest.raises(KeyboardInterrupt):
        w.go(a)
    assert real and len(w.rules()) == 1
    b = w.agent(code=False)
    assert phase(b, id_) == "applying"
    w.go(b, 4)
    assert phase(b, id_) == "active" and len(w.rules()) == 1  # not added a second time


def test_an_answer_that_is_lost_is_looked_up_and_a_late_arrival_is_removed(world, monkeypatch):
    from siteveriq.connector.provider import Provider, ProviderError
    w = world
    a = w.go(w.agent(), 1)
    del w.origin.headers["x-frame-options"]
    w.go(a, 4)
    real = Provider.add

    def lost(self, zone, rule):
        real(self, zone, rule)
        raise ProviderError("unreachable", "no answer")
    monkeypatch.setattr(Provider, "add", lost)
    approve(w, a)
    w.go(a, 4)
    assert phase(a) == "active" and len(w.rules()) == 1
    w.owner.delete(f"/api/connectors/{a.store.data['identity']['id']}/changes/{list(a.store.data['ops'])[0]}")
    w.go(a, 6)
    assert phase(a) == "undone"
    late = []
    monkeypatch.setattr(Provider, "add", lambda self, zone, rule: late.append((self, zone, rule)) or (_ for _ in ()).throw(ProviderError("unreachable", "no answer")))
    w.go(a, 16)
    approve(w, a)
    w.go(a, 5)
    assert phase(a) == "not_applied"
    real(*late[0])
    w.go(a, 3)
    assert phase(a) == "undone" and w.rules() == []


def test_when_taking_back_fails_it_stays_open_and_is_told(world):
    w = world
    a = w.go(w.agent(), 1)
    del w.origin.headers["x-frame-options"]
    w.go(a, 4)
    id_ = approve(w, a)
    w.go(a, 5)
    assert phase(a, id_) == "active"
    token = a.cfg.provider_token_file
    open(token, "w").write("another-token-that-is-not-right-1")
    w.owner.delete(f"/api/connectors/{a.store.data['identity']['id']}/changes/{id_}")
    w.go(a, 6)
    assert phase(a, id_) == "undoing" and w.shown(a)["policy"] == "undoing" and len(w.rules()) == 1
    assert sum("could not be taken back" in m for m in w.mails()) == 1  # once, not at every look
    w.go(a, 11)
    assert w.shown(a)["provider"] == "refused"
    open(token, "w").write(TOKEN)
    w.go(a, 3)
    assert phase(a, id_) == "undone" and w.rules() == []


def test_what_somebody_else_changed_is_left_alone(world):
    w = world
    a = w.go(w.agent(), 1)
    del w.origin.headers["x-frame-options"]
    w.go(a, 4)
    id_ = approve(w, a)
    w.go(a, 5)
    w.edge.ruleset["rules"][0]["action_parameters"]["headers"]["x-frame-options"]["value"] = "DENY"
    w.owner.delete(f"/api/connectors/{a.store.data['identity']['id']}/changes/{id_}")
    w.go(a, 2)
    assert phase(a, id_) == "changed" and len(w.rules()) == 1 and w.shown(a)["changes"][0]["why"] == "edited_by_other"


def test_a_customers_own_rule_is_never_overruled(world):
    w = world
    a = w.go(w.agent(), 1)
    del w.origin.headers["x-frame-options"]
    w.go(a, 4)
    theirs = {"id": "1" * 32, "ref": "theirs", "action": "rewrite", "action_parameters": {"headers": {"X-Frame-Options": {"operation": "set", "value": "SAMEORIGIN"}}}, "expression": "(other)", "enabled": False, "description": ""}
    w.edge.ruleset = {"id": "2" * 32, "rules": [theirs]}
    approve(w, a)
    w.go(a, 3)
    assert phase(a) == "refused" and w.shown(a)["changes"][0]["why"] == "customer_rule" and w.rules() == [theirs]


def test_a_clean_site_gives_no_news_and_no_change(world):
    w = world
    a = w.go(w.agent(IRONEYE_AUTO="frame,nosniff"), 1)
    for _ in range(40):
        w.origin.requests += 100
        w.go(a)
    assert w.news(a) == [] and w.mails() == [] and a.store.data["ops"] == {}
    assert not [x for x in w.edge.log if x[0] != "GET"]
    assert {k["key"]: k["state"] for k in w.shown(a)["keys"]} == {"site": "well", "certificate": "unknown", "health": "well", "errors": "well", "header:x-frame-options": "well", "header:x-content-type-options": "well"}


def test_health_errors_and_an_outage_are_told_once_and_again_when_over(world):
    w = world
    a = w.go(w.agent(), 1)
    w.origin.requests, w.origin.errors = 30, 30
    w.go(a, 4)
    assert w.news(a) == [] and state(w, a, "errors") == "unknown"  # too few requests say nothing
    for _ in range(5):
        w.origin.requests += 100
        w.origin.errors += 20
        w.go(a)
    assert w.news(a) == [("opened", "errors")]
    w.origin.up = False
    w.go(a, 8)
    assert w.news(a)[1:] == [("opened", "site"), ("opened", "health")]
    w.origin.up = True
    for _ in range(3):
        w.origin.requests += 100
        w.go(a)
    assert sorted(w.news(a)[3:]) == [("recovered", "errors"), ("recovered", "health"), ("recovered", "site")]
    assert len(w.mails()) == 4


def test_it_goes_on_watching_while_the_dashboard_is_gone_and_tells_everything_once(world):
    w = world
    a = w.go(w.agent(), 1)
    w.dash.stop()
    w.origin.up = False
    w.go(a, 5)
    w.origin.up = True
    w.go(a, 3)
    assert len(a.store.data["events"]) == 4
    a = w.agent(code=False)  # started again, still without the dashboard
    w.go(a, 2)
    w.dash.start()
    w.go(a, 2)
    assert w.news(a) == [("opened", "site"), ("opened", "health"), ("recovered", "site"), ("recovered", "health")] and a.store.data["events"] == []


def test_alone_it_watches_and_keeps_the_history_without_any_server(world, capsys, monkeypatch):
    """No dashboard, no account and nobody that it talks to: what happened stays on the customer's machine, also after a restart."""
    from siteveriq.connector import __main__ as program
    w = world
    w.dash.stop()
    alone = {"IRONEYE_SERVER": "", "IRONEYE_MODE": "monitor", "IRONEYE_ALLOW": "", "IRONEYE_PROVIDER_API": "", "IRONEYE_PROVIDER_TOKEN_FILE": ""}

    def agent():
        a = w.agent(code=False, **alone)
        monkeypatch.setattr(a.link, "post", lambda *x, **k: pytest.fail("it called a server"))
        a.bound()
        return a
    a = w.go(agent(), 2)
    w.origin.up = False
    w.go(a, 4)
    a = w.go(agent(), 2)  # started again during the outage: it is not told twice
    w.origin.up = True
    w.go(a, 3)
    happened = [(e["kind"], e["key"]) for e in a.store.data["history"]]
    assert happened == [("opened", "site"), ("opened", "health"), ("recovered", "site"), ("recovered", "health")] and a.store.data["events"] == []
    for k, v in {**w.env, **alone, "IRONEYE_STATE": str(a.cfg.state)}.items():
        monkeypatch.setenv(k, v)
    capsys.readouterr()
    assert program.main(["history"]) == 0 and program.main(["status"]) == 0
    said = capsys.readouterr().out
    assert said.count("opened: ") == 2 and "no, it works alone" in said and "customer data" not in said
    with pytest.raises(Refused):
        a.enrol("code")
    w.dash.start()  # later it can join, and keeps its history
    joined = w.go(w.agent(**{**alone, "IRONEYE_SERVER": w.env["IRONEYE_SERVER"]}), 1)
    assert state(w, joined, "site") == "well" and len(joined.store.data["history"]) == 4


def test_silence_is_never_shown_as_well(world, monkeypatch):
    w = world
    a = w.go(w.agent(), 2)
    assert state(w, a, "site") == "well"
    now = time.time()
    monkeypatch.setattr(connector_api.time, "time", lambda: now + 241)
    s = w.app.state.connectors.status(w.app.state.connectors.row(a.store.data["identity"]["id"]), now + 241)
    assert s["monitor"] == "silent" and {k["state"] for k in s["keys"]} == {"unknown"} and s["provider"] == "unknown" and s["proposals"] == []
    c = w.app.state.connectors
    assert [c.find_silent(now + 241), c.find_silent(now + 300)] == [1, 0] and any("silent" in m for m in w.mails())


def test_removed_in_the_dashboard_it_takes_its_changes_back_and_ends(world):
    w = world
    a = w.go(w.agent(), 1)
    del w.origin.headers["x-frame-options"]
    w.go(a, 4)
    approve(w, a)
    w.go(a, 5)
    assert len(w.rules()) == 1
    assert w.owner.delete(f"/api/connectors/{a.store.data['identity']['id']}").status_code == 200
    w.go(a, 2)
    assert a.store.data["identity"]["revoked"] and w.rules() == [] and phase(a) == "undone"
    assert w.owner.get("/api/connectors").json()["connectors"] == []


def test_orders_outside_the_local_rules_are_refused_here(world):
    w = world
    a = w.go(w.agent("watch", IRONEYE_MODE="propose", IRONEYE_ALLOW=""), 1)
    for h in list(w.origin.headers):
        del w.origin.headers[h]
    w.go(a, 4)
    s = w.shown(a)
    assert [p["possible"] for p in s["proposals"]] == [False, False]
    assert w.owner.post(f"/api/connectors/{s['id']}/changes", json={"measure": "frame"}).status_code == 409
    a.take({"approved": [{"id": "x1", "measure": "frame", "until": w.clock + 99}, {"id": "../x", "measure": "frame", "until": 9e9}, {"id": "x2", "measure": "shell", "until": 9e9}, 7],
            "settings": {"interval_s": 1}, "withdrawn": ["nothing"]}, w.clock)  # as if the dashboard were in the wrong hands
    assert {k: (o["phase"], o["why"]) for k, o in a.store.data["ops"].items()} == {"x1": ("refused", "not_allowed_here"), "x2": ("refused", "not_allowed_here")}
    assert a.settings.interval_s == 60
    b = w.go(w.agent("guard"), 1)
    b.cfg.flag("STOP").touch()
    b.take({"approved": [{"id": "x3", "measure": "nosniff", "until": w.clock + 999}, {"id": "x4", "measure": "frame", "until": w.clock - 1}]}, w.clock)
    w.go(b, 1)
    assert {phase(b, "x3"), phase(b, "x4")} == {"refused"} and w.rules() == []


def test_within_its_configuration_it_may_put_a_header_back_by_itself(world):
    w = world
    a = w.go(w.agent(IRONEYE_AUTO="nosniff"), 1)
    w.origin.headers.clear()
    w.go(a, 8)
    assert [r["action_parameters"]["headers"] for r in w.rules()] == [{"x-content-type-options": {"operation": "set", "value": "nosniff"}}]
    s = w.shown(a)
    assert [(c["measure"], c["phase"], c["approved_by"]) for c in s["changes"]] == [("nosniff", "active", None)]
    a.cfg.flag("UNDO").touch()
    w.go(a, 2)
    assert w.rules() == []


def test_codes_work_once_for_one_site_and_one_organization(world):
    w = world
    made = w.owner.post("/api/connectors/codes", json={"host": "127.0.0.1"}).json()["code"]
    body = {"protocol": 1, "version": "0", "code": made, "host": "other.example", "mode": "monitor", "allow": []}
    assert w.owner.post("/api/connector/enrol", json=body).status_code == 404
    got = w.owner.post("/api/connector/enrol", json=body | {"host": "127.0.0.1"})
    assert got.status_code == 201
    assert w.owner.post("/api/connector/enrol", json=body | {"host": "127.0.0.1"}).status_code == 404
    kept = json.dumps([[dict(r) for r in w.app.state.db._exec(f"SELECT * FROM {t}").fetchall()] for t in ("connectors", "connector_codes")])
    assert got.json()["token"] not in kept and made.replace("-", "") not in kept
    assert w.owner.post("/api/connectors/codes", json={"host": "not-mine.example"}).status_code == 403
    other, id_ = tenant_client(w.app, "b@example.com"), got.json()["id"]
    for r in (other.get(f"/api/connectors/{id_}"), other.delete(f"/api/connectors/{id_}"), other.post(f"/api/connectors/{id_}/changes", json={"measure": "frame"}), other.put(f"/api/connectors/{id_}/settings", json={})):
        assert r.status_code == 404
    assert other.get("/api/connectors").json()["connectors"] == []
    old = w.owner.post("/api/connectors/codes", json={"host": "127.0.0.1"}).json()["code"]
    w.app.state.db._exec("UPDATE connector_codes SET expires_at=1")
    assert w.owner.post("/api/connector/enrol", json=body | {"code": old, "host": "127.0.0.1"}).status_code == 404
    w.app.state.db._exec("UPDATE memberships SET role='member' WHERE org_id=?", (w.org,))
    assert w.owner.post("/api/connectors/codes", json={"host": "127.0.0.1"}).status_code == 403 and w.owner.delete(f"/api/connectors/{id_}").status_code == 403


def test_guessing_codes_and_flooding_are_stopped(world):
    w = world
    a = w.agent()
    head = {**HEAD, "Authorization": f"Bearer {a.store.data['identity']['token']}"}
    assert [w.owner.post("/api/connector/sync", json={}, headers=head).status_code for _ in range(61)][-1] == 429
    body = {"protocol": 1, "version": "0", "code": "AAAA-AAAA", "host": "127.0.0.1", "mode": "monitor", "allow": []}
    assert [w.owner.post("/api/connector/enrol", json=body).status_code for _ in range(11)] == [404] * 10 + [429]


def test_a_message_counts_once_and_secrets_change(world):
    w = world
    a = w.agent()
    sent = []
    real = a.link.post
    a.link.post = lambda path, body, token=None: sent.append((path, body, token)) or real(path, body, token)
    w.go(a)
    with pytest.raises(Refused) as e:
        real(*sent[-1])
    assert e.value.code == "replayed"
    for bad in ("x" * 40, "short", None):
        with pytest.raises(Refused):
            real("/api/connector/sync", sent[-1][1], bad)
    with pytest.raises(Refused):
        real("/api/connector/sync", {**sent[-1][1], "seq": 99, "command": "rm -rf /"}, sent[-1][2])
    first = a.store.data["identity"]["token"]
    w.app.state.db._exec("UPDATE connectors SET token_at=1")
    w.go(a)
    assert a.store.data["identity"]["next"]
    w.go(a)
    now = a.store.data["identity"]
    assert now["token"] != first and "next" not in now
    with pytest.raises(Refused) as e:
        real("/api/connector/sync", {**sent[-1][1], "seq": 99}, first)
    assert e.value.code == "bad_token"


def test_nothing_private_leaves_and_nothing_secret_is_kept_open(world, capsys):
    w = world
    a = w.agent()
    sent = []
    real = a.link.post
    a.link.post = lambda path, body, token=None: sent.append(json.dumps(body)) or real(path, body, token)
    w.go(a, 3)
    all_ = "".join(sent)
    assert "customer data" not in all_ and "must never leave" not in all_ and TOKEN not in all_ and a.store.data["identity"]["token"] not in all_
    out = capsys.readouterr()
    assert TOKEN not in out.out + out.err and a.store.data["identity"]["token"] not in out.out + out.err
    assert a.store.path.stat().st_mode & 0o077 == 0 and TOKEN not in a.store.path.read_text()


def test_without_proof_of_ownership_it_may_watch_but_not_change(world, monkeypatch):
    w = world
    a = w.go(w.agent(), 1)
    del w.origin.headers["x-frame-options"]
    w.go(a, 4)
    approve(w, a)
    monkeypatch.setattr(w.app.state.connectors, "owned", lambda *_: False)
    w.go(a, 3)
    assert a.store.data["ops"] == {} and w.shown(a)["monitor"] == "running"
    assert w.owner.post(f"/api/connectors/{a.store.data['identity']['id']}/changes", json={"measure": "nosniff"}).status_code == 403


def test_settings_keep_to_the_limits_and_a_header_can_be_given_up(world):
    w = world
    a = w.go(w.agent(), 1)
    id_ = a.store.data["identity"]["id"]
    assert w.owner.put(f"/api/connectors/{id_}/settings", json={"interval_s": 1}).status_code == 422
    assert w.owner.put(f"/api/connectors/{id_}/settings", json={"fail_after": 2, "interval_s": 120}).status_code == 200
    w.go(a)
    assert a.settings.fail_after == 2 and a.settings.interval_s == 120
    del w.origin.headers["x-frame-options"]
    w.go(a, 2)
    assert w.news(a) == [("opened", "header:x-frame-options")]
    assert w.owner.post(f"/api/connectors/{id_}/accept", json={"header": "x-frame-options"}).status_code == 200
    w.go(a, 3)
    assert w.news(a)[-1] == ("recovered", "header:x-frame-options") and "header:x-frame-options" not in [k["key"] for k in w.shown(a)["keys"]]


def test_an_account_that_is_deleted_takes_its_connectors_along(world):
    w = world
    a = w.go(w.agent(), 1)
    from siteveriq.privacy_api import delete_account, export_org
    got = export_org(w.app.state.db, w.org)
    assert got["connectors"][0]["host"] == "127.0.0.1" and "token" not in json.dumps(got["connectors"])
    delete_account(w.app.state.db, a.cfg.state, w.app.state.db._exec("SELECT id FROM users").fetchone()[0])
    assert not w.app.state.db._exec("SELECT 1 FROM connectors").fetchall() and not w.app.state.db._exec("SELECT 1 FROM connector_events").fetchall()


@pytest.mark.parametrize("env", [{"IRONEYE_MODE": "root"}, {"IRONEYE_ALLOW": "csp"}, {"IRONEYE_MODE": "monitor", "IRONEYE_AUTO": "frame"}, {"IRONEYE_AUTO": "hsts"}, {"IRONEYE_SERVER": "http://dashboard.example"}, {"IRONEYE_SERVER": ""}])
def test_a_wrong_configuration_does_not_start(world, tmp_path, env):
    with pytest.raises(ConfigError):
        load({**world.env, "IRONEYE_STATE": str(tmp_path), **env})
