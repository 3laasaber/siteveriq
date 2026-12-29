"""Report links for people without an account: they open one report, and stop when they should."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from .test_standing import world  # noqa: F401


@pytest.fixture
def shared(world):  # noqa: F811
    rid = world.scan([("Broken basket", "/cart")])
    made = world.c.post(f"/api/runs/{rid}/shares", json={"days": 7, "lang": "ar"})
    assert made.status_code == 201, made.text
    return rid, made.json(), TestClient(world.c.app)


def test_a_link_opens_one_report_without_an_account(world, shared):  # noqa: F811
    rid, made, guest = shared
    got = guest.get(made["path"])
    assert got.status_code == 200 and "Broken basket" in got.text and 'dir="rtl"' in got.text
    assert "/api/runs/" not in got.text  # the pictures are inside: the link gives no way to anything else
    assert "noindex" in got.headers["x-robots-tag"] and got.headers["cache-control"] == "private, no-store" and "script" not in got.headers["content-security-policy"]
    assert guest.get(f"/api/runs/{rid}").status_code == 401
    [link] = world.c.get(f"/api/runs/{rid}/shares").json()["shares"]
    assert link["opened"] == 1 and round((link["expires_at"] - link["created_at"]) / 86400) == 7
    token = made["path"].rsplit("/", 1)[-1]
    assert token not in world.c.get(f"/api/runs/{rid}/shares").text
    assert not any(token in str(tuple(r)) for r in world.db._exec("SELECT * FROM report_shares").fetchall())  # only its hash is kept


def test_stopped_expired_and_invented_links_look_the_same(world, shared):  # noqa: F811
    rid, made, guest = shared
    other = world.c.post(f"/api/runs/{rid}/shares").json()
    assert world.c.delete(f"/api/runs/{rid}/shares/{made['share']['id']}").status_code == 200
    world.db._exec("UPDATE report_shares SET expires_at=? WHERE id=?", (time.time() - 1, other["share"]["id"]))
    answers = [guest.get(x) for x in (made["path"], other["path"], "/api/shared/" + "x" * 43, "/api/shared/short")]
    assert {(a.status_code, a.text) for a in answers} == {(404, answers[0].text)} and "Broken basket" not in answers[0].text
    assert world.c.get(f"/api/runs/{rid}/shares").json()["shares"] == []


def test_only_an_administrator_of_the_same_organization_shares(world, shared):  # noqa: F811
    rid, made, guest = shared
    sid = made["share"]["id"]
    for c, code in ((world.other, 404), (guest, 401)):
        assert c.get(f"/api/runs/{rid}/shares").status_code == code
        assert c.post(f"/api/runs/{rid}/shares", headers={"X-Requested-With": "siteveriq"}).status_code in (code, 403)
        assert c.delete(f"/api/runs/{rid}/shares/{sid}", headers={"X-Requested-With": "siteveriq"}).status_code in (code, 403)
    world.db._exec("UPDATE memberships SET role='member' WHERE org_id=?", (world.org,))
    assert world.c.post(f"/api/runs/{rid}/shares").status_code == 403
    assert world.c.delete(f"/api/runs/{rid}/shares/{sid}").status_code == 403
    assert guest.get(made["path"]).status_code == 200


def test_limits(world, shared):  # noqa: F811
    rid, made, guest = shared
    assert world.c.post(f"/api/runs/{rid}/shares", json={"days": 91}).status_code == 422
    assert [world.c.post(f"/api/runs/{rid}/shares").status_code for _ in range(20)] == [201] * 19 + [409]
    world.db.update_run(rid, status="running")
    assert world.c.post(f"/api/runs/{rid}/shares").status_code == 409 and guest.get(made["path"]).status_code == 404
    assert guest.get(made["path"]).status_code == 404 and [guest.get("/api/shared/" + "y" * 43).status_code for _ in range(40)][-1] == 429
