"""Public prices, data export and account deletion."""

import json

import pytest

from siteveriq.api import create_app
from siteveriq.budget import BudgetLimits

from .conftest import PASSWORD, tenant_client


@pytest.fixture
def app(settings):
    return create_app(settings)


def seed_run(app, client) -> str:
    me = client.get("/api/auth/me").json()
    db = app.state.db
    run = db.create_run(org_id=me["org"]["id"], created_by=db.user_by_email(me["user"]["email"])["id"], target_url="https://shop.example/",
                        origin="https://shop.example", planner="deterministic", limits=BudgetLimits(max_steps=5, max_seconds=60, max_ai_cost_usd=0))
    run_id = run["id"] if isinstance(run, dict) else run
    folder = app.state.settings.data_dir / "artifacts" / run_id
    folder.mkdir(parents=True)
    (folder / "step-001.jpg").write_bytes(b"x")
    return run_id


def count(app, table: str, where: str = "1=1", params=()) -> int:
    return app.state.db._exec(f"SELECT COUNT(*) AS n FROM {table} WHERE {where}", params).fetchone()["n"]


def test_prices_are_public_and_hide_operator_costs(app):
    from fastapi.testclient import TestClient

    body = TestClient(app).get("/api/public/plans").json()
    plans = {p["code"]: p for p in body["plans"]}
    assert plans["starter"]["price_cents"] == 1900 and plans["trial"]["runs"] == 10
    assert "cost" not in json.dumps(body) and "margin" not in json.dumps(body)


def test_export_is_for_owners_and_holds_no_secrets(app):
    a, b = tenant_client(app, "a@one.test"), tenant_client(app, "b@two.test", org="Other")
    run_id = seed_run(app, a)
    r = a.get("/api/org/export")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert [x["id"] for x in r.json()["runs"]] == [run_id]
    assert "scrypt" not in r.text and "token" not in r.text
    assert b.get("/api/org/export").json()["runs"] == []
    app.state.db._exec("UPDATE memberships SET role='admin'")
    assert a.get("/api/org/export").status_code == 403


def test_delete_needs_the_password_and_no_active_scan(app):
    c = tenant_client(app, "a@one.test")
    run_id = seed_run(app, c)
    assert c.post("/api/me/delete", json={"password": "wrong password"}).status_code == 403
    assert c.post("/api/me/delete", json={"password": PASSWORD}).status_code == 409  # queued run
    assert c.get("/api/auth/me").status_code == 200 and app.state.db.get_run(run_id)


def test_delete_removes_own_data_only(app):
    a, b = tenant_client(app, "a@one.test"), tenant_client(app, "b@two.test", org="Other")
    ra, rb = seed_run(app, a), seed_run(app, b)
    app.state.db._exec("UPDATE runs SET status='completed'")
    assert a.post("/api/domains", json={"domain": "acme-store.com"}).status_code == 201
    r = a.post("/api/me/delete", json={"password": PASSWORD})
    assert r.status_code == 200 and r.json()["organizations"] == 1
    assert a.get("/api/auth/me").status_code == 401
    art = app.state.settings.data_dir / "artifacts"
    assert not (art / ra).exists() and (art / rb).exists()
    assert [count(app, t) for t in ("users", "orgs", "memberships", "runs", "domains")] == [1, 1, 1, 1, 0]
    assert count(app, "outbox", "to_addr=?", ("a@one.test",)) == 0
    assert b.get(f"/api/runs/{rb}").status_code == 200
    tenant_client(app, "a@one.test")  # the address is free again


def test_the_only_owner_of_a_shared_organization_must_hand_it_over(app):
    a, b = tenant_client(app, "a@one.test"), tenant_client(app, "b@two.test", org="Other")
    org, uid = a.get("/api/auth/me").json()["org"]["id"], app.state.db.user_by_email("b@two.test")["id"]
    app.state.db._exec("INSERT INTO memberships (user_id,org_id,role,created_at) VALUES (?,?,'member',0)", (uid, org))
    assert a.post("/api/me/delete", json={"password": PASSWORD}).status_code == 409
    app.state.db._exec("UPDATE memberships SET role='owner' WHERE user_id=? AND org_id=?", (uid, org))
    assert a.post("/api/me/delete", json={"password": PASSWORD}).json()["organizations"] == 0
    assert b.get("/api/org/members").status_code == 200 and count(app, "orgs") == 2
