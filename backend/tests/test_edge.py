"""Auto defense against a local stand-in for Cloudflare (labs/edge.py) that sits before a real site.
Everything goes through real HTTP: the API calls, the site and the check from outside."""

import json
import logging
import threading
import time
from dataclasses import replace

import pytest
import uvicorn

from labs.edge import TOKEN, create_app as stand_in
from siteveriq.api import create_app

from .conftest import _free_port, tenant_client


@pytest.fixture
def cf(shop_url):
    app = stand_in(shop_url)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    while not server.started:
        time.sleep(0.02)
    app.state.hostport = f"127.0.0.1:{port}"
    yield app.state
    server.should_exit = True
    t.join(5)


@pytest.fixture
def app(settings, cf):
    a = create_app(replace(settings, allowed_private_targets=[cf.hostport], cloudflare_api=f"http://{cf.hostport}/client/v4"))
    a.state.edge.wait_s = 0.5
    return a


H = "/api/edge/127.0.0.1"


def prove(app, client):
    org = client.get("/api/auth/me").json()["org"]["id"]
    d = client.post("/api/domains", json={"domain": "127.0.0.1"})
    assert d.status_code in (200, 201), d.text
    did = app.state.db._exec("SELECT id FROM domains WHERE org_id=?", (org,)).fetchall()[0][0]
    app.state.db.record_domain_check(org, did, True, "http", "test")
    return org, did


@pytest.fixture
def owner(app):
    c = tenant_client(app, "owner@acme.example")
    c.org, c.domain = prove(app, c)
    return c


def connect(c):
    r = c.post(f"{H}/connect", json={"token": TOKEN})
    assert r.status_code == 200, r.text
    return r.json()


def apply(c, *keys, approved=True):
    return c.post(f"{H}/apply", json={"measures": list(keys), "approved": approved})


def states(view):
    return {m["key"]: m["state"] for m in view["measures"]}


def test_a_protection_is_applied_seen_from_outside_and_taken_back(owner, cf):
    v = connect(owner)
    assert v["zone"] == "127.0.0.1" and states(v)["nosniff"] == "possible" and states(v)["hsts"] == "needs_https"
    v = apply(owner, "nosniff", "referrer").json()
    assert v["change"]["status"] == "active", v["change"]
    assert v["change"]["before"]["headers"].get("x-content-type-options") is None
    assert v["change"]["after"]["headers"]["x-content-type-options"] == "nosniff" and states(v)["nosniff"] == "active"
    assert len(cf.ruleset["rules"]) == 1
    v = owner.post(f"/api/edge/changes/{v['change']['id']}/rollback").json()
    assert v["change"]["status"] == "rolled_back" and cf.ruleset["rules"] == [] and states(v)["nosniff"] == "possible"
    assert "x-content-type-options" not in v["seen"]["headers"]
    assert {"edge.connected", "edge.applied", "edge.rolled_back"} <= {e["action"] for e in owner.get("/api/audit").json()["events"]}


def test_rules_of_the_customer_are_left_alone_and_the_change_is_checked_first(owner, cf):
    connect(owner)
    theirs = {"id": "a" * 32, "ref": "theirs", "expression": "true", "action": "rewrite", "enabled": True, "action_parameters": {"headers": {"x-mine": {"operation": "set", "value": "1"}}}}
    cf.ruleset = {"id": "b" * 32, "version": "1", "name": "mine", "kind": "zone", "phase": "http_response_headers_transform", "rules": [theirs]}
    v = apply(owner, "frame").json()
    assert v["change"]["status"] == "active" and cf.ruleset["rules"][0] == theirs and len(cf.ruleset["rules"]) == 2
    posts = [q for m, p, q in cf.log if m == "POST"]
    assert posts == ["dry_run=true", ""]
    owner.post(f"/api/edge/changes/{v['change']['id']}/rollback")
    assert cf.ruleset["rules"] == [theirs]


@pytest.mark.parametrize("trouble, words", [("break_site", "instead of 200"), ("ignore_rules", "not visible from outside")])
def test_a_change_that_breaks_the_site_or_does_nothing_is_taken_back_at_once(owner, cf, trouble, words):
    connect(owner)
    setattr(cf, trouble, True)
    v = apply(owner, "nosniff").json()
    assert v["change"]["status"] == "rolled_back" and words in v["change"]["reason"], v["change"]
    assert cf.ruleset["rules"] == [] and v["seen"]["status"] == 200


def test_attack_mode_is_restored_to_what_it_was_unless_someone_changed_it_since(owner, cf):
    cf.settings["security_level"] = "high"
    connect(owner)
    v = apply(owner, "attack_mode").json()
    assert v["change"]["status"] == "active" and cf.settings["security_level"] == "under_attack"
    owner.post(f"/api/edge/changes/{v['change']['id']}/rollback")
    assert cf.settings["security_level"] == "high"
    v = apply(owner, "attack_mode").json()
    cf.settings["security_level"] = "low"  # the customer, on Cloudflare itself
    owner.post(f"/api/edge/changes/{v['change']['id']}/rollback")
    assert cf.settings["security_level"] == "low"


def test_nothing_happens_without_approval_ownership_role_or_token(app, owner, cf):
    assert apply(owner, "nosniff").json()["detail"]["code"] == "not_connected"
    assert owner.post(f"{H}/connect", json={"token": "wrong-token-wrong-token"}).json()["detail"]["code"] == "provider_refused"
    connect(owner)
    assert apply(owner, "nosniff", approved=False).status_code == 422
    assert apply(owner, "hsts").json()["detail"]["code"] == "not_possible"  # the site has no HTTPS here
    assert apply(owner, "anything").json()["detail"]["code"] == "not_possible"
    other = tenant_client(app, "other@else.example", org="Else")
    for r in (other.get(H), other.post(f"{H}/connect", json={"token": TOKEN}), apply(other, "nosniff")):
        assert r.status_code == 403 and r.json()["detail"]["code"] == "not_verified"
    app.state.db._exec("UPDATE memberships SET role='member' WHERE org_id=?", (owner.org,))
    assert apply(owner, "nosniff").status_code == 403
    app.state.db._exec("UPDATE memberships SET role='owner' WHERE org_id=?", (owner.org,))
    ch = apply(owner, "nosniff").json()["change"]
    prove(app, other)  # even with the same hostname proven, another organization cannot see or undo the change
    connect(other)
    assert other.post(f"/api/edge/changes/{ch['id']}/rollback").status_code == 404 and other.get(H).json()["changes"] == []
    app.state.db._exec("UPDATE domains SET proof_expires_at=1 WHERE org_id=?", (owner.org,))
    before = len(cf.log)
    assert apply(owner, "frame").json()["detail"]["code"] == "not_verified" and len(cf.log) == before


def test_the_token_is_kept_in_memory_only(app, owner, cf, settings, caplog):
    caplog.set_level(logging.DEBUG)
    v = connect(owner)
    cid = apply(owner, "nosniff").json()["change"]["id"]
    assert TOKEN not in json.dumps(v) and TOKEN not in json.dumps(owner.get(H).json()) and TOKEN not in caplog.text
    assert TOKEN not in repr(app.state.edge.connection(owner.org, "127.0.0.1"))
    app.state.db._exec("PRAGMA wal_checkpoint(FULL)")
    assert not [f for f in settings.data_dir.rglob("*") if f.is_file() and TOKEN.encode() in f.read_bytes()]
    owner.delete(f"{H}/connect")
    assert owner.post(f"/api/edge/changes/{cid}/rollback").json()["detail"]["code"] == "not_connected"


def test_a_change_interrupted_by_a_restart_can_still_be_undone(app, owner, cf):
    from siteveriq.edge import Edge

    connect(owner)
    cid = apply(owner, "nosniff").json()["change"]["id"]
    row = app.state.db._exec("SELECT undo_json FROM edge_changes WHERE id=?", (cid,)).fetchall()[0][0]
    app.state.db._exec("UPDATE edge_changes SET status='applying', undo_json=? WHERE id=?", (json.dumps(json.loads(row) | {"rule": None}), cid))
    Edge(app.state.db, app.state.edge.settings)  # what a start does
    v = owner.get(H).json()
    assert v["changes"][0]["status"] == "failed" and v["changes"][0]["reason"] == "interrupted"
    assert owner.post(f"/api/edge/changes/{cid}/rollback").json()["change"]["status"] == "rolled_back" and cf.ruleset["rules"] == []
