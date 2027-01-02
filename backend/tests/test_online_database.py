"""The optional online list against the real parts of Supabase in containers (tests/online_stack.py), and the real local program side.

Needs Docker, so it runs only when SITEVERIQ_TEST_ONLINE=1 is set (CI sets it in the job "online")."""

import json
import os
import time
import uuid

import pytest

from siteveriq.local.online import Online, Trouble

pytestmark = pytest.mark.skipif(os.environ.get("SITEVERIQ_TEST_ONLINE") != "1", reason="needs Docker")


@pytest.fixture(scope="module")
def cloud():
    from .online_stack import Stack
    s = Stack(f"iyeonline{os.getpid()}")
    yield s
    s.close()


@pytest.fixture
def person(cloud):
    """A new account each time, so that tests do not meet."""
    def new():
        cloud.fail = None
        return cloud.sign_up(f"{uuid.uuid4().hex}@example.test")
    return new


def computer(cloud, token, tmp_path, name="Desk"):
    from .online_stack import KEY
    o = Online(tmp_path / f"{uuid.uuid4().hex}.json", lambda id_: ("shop.example", ({"id": id_, "finished_at": time.time()}, {"score": 70, "coverage": 80, "areas": [1, 2]}, [{"severity": "high"}])))
    o.soon = lambda: None
    o.join(f"{cloud.url} {KEY} {code(cloud, token)}", name, {"shop.example": "Shop"})
    return o


def code(cloud, token) -> str:
    status, got = cloud.rpc("new_pairing", token=token)
    assert status == 200, got
    return got["code"]


def rows(cloud, token, table="summaries"):
    status, got = cloud.ask("GET", f"/rest/v1/{table}?select=*", token=token)
    assert status == 200, got
    return got


def item(**more):
    return {"id": str(uuid.uuid4()), "site": "Shop", "scanned_at": "2027-01-02T03:00:00Z", "score": 70, "checked": 80, "measured": 9, "high": 1, "medium": 2, "low": 3} | more


def test_two_people_never_see_or_touch_each_other(cloud, person, tmp_path):
    a, b = person(), person()
    one, two = computer(cloud, a, tmp_path, "A's desk"), computer(cloud, b, tmp_path, "B's desk")
    for o, run in ((one, "run-a"), (two, "run-b")):
        o.scanned(run)
        assert o.send() == ""
    for mine, name in ((a, "A's desk"), (b, "B's desk")):
        assert len(rows(cloud, mine)) == 1 and [d["name"] for d in rows(cloud, mine, "devices")] == [name]
    theirs, device = rows(cloud, b)[0], rows(cloud, b, "devices")[0]["id"]
    assert cloud.ask("GET", f"/rest/v1/summaries?user_id=eq.{theirs['user_id']}", token=a) == (200, [])
    assert cloud.rpc("remove_device", {"device": device}, a)[0] == 404
    cloud.ask("DELETE", f"/rest/v1/summaries?id=eq.{theirs['id']}", token=a)
    assert len(rows(cloud, b)) == 1
    # Nobody writes past the functions, not even into their own rows.
    me = rows(cloud, a)[0]
    assert cloud.ask("POST", "/rest/v1/summaries", me | {"id": str(uuid.uuid4())}, a)[0] == 403
    assert cloud.ask("PATCH", f"/rest/v1/summaries?id=eq.{me['id']}", {"score": 100}, a)[0] == 403
    assert cloud.ask("PATCH", f"/rest/v1/devices?id=eq.{me['device_id']}", {"user_id": theirs["user_id"]}, a)[0] == 403


def test_without_signing_in_there_is_nothing(cloud, person, tmp_path):
    computer(cloud, person(), tmp_path)
    for table in ("devices", "summaries"):
        assert cloud.ask("GET", f"/rest/v1/{table}")[0] == 401
    for name in ("new_pairing", "delete_account"):
        assert cloud.rpc(name)[0] == 401
    assert cloud.rpc("remove_device", {"device": str(uuid.uuid4())})[0] == 401
    for hidden in ("device_keys", "pairings", "users"):
        assert cloud.ask("GET", f"/rest/v1/{hidden}")[0] == 404
    for name in ("hashed", "refuse", "me"):
        assert cloud.rpc(name, {"secret": "x"})[0] == 404
    assert cloud.ask("GET", "/rest/v1/summaries", key=None)[0] == 401
    from .online_stack import jwt
    forged = jwt(role="authenticated", sub=str(uuid.uuid4()), exp=int(time.time()) + 60)[:-4] + "AAAA"
    assert cloud.ask("GET", "/rest/v1/summaries", token=forged)[0] == 401


def test_a_code_works_once_for_five_minutes_and_only_the_newest(cloud, person):
    a = person()
    first, second = code(cloud, a), code(cloud, a)
    assert cloud.rpc("pair", {"code": first, "name": "x"})[0] == 403
    nice = f"{second[:4]}-{second[4:8]}-{second[8:]}".lower()
    assert cloud.rpc("pair", {"code": nice, "name": "x"})[0] == 200 and cloud.rpc("pair", {"code": second, "name": "x"})[0] == 403
    late = code(cloud, a)
    assert cloud.sql("select round(extract(epoch from expires_at - made_at)) from private.pairings where used_at is null and expires_at > now() order by made_at desc limit 1") == "300"
    cloud.sql("update private.pairings set expires_at = now() - interval '1 second' where used_at is null")
    assert cloud.rpc("pair", {"code": late, "name": "x"})[1]["message"] == "bad_code"
    for wrong in ("", None, "000000000000"):
        assert cloud.rpc("pair", {"code": wrong, "name": "x"})[0] == 403
    code(cloud, a), code(cloud, a)
    assert cloud.rpc("new_pairing", token=a)[0] == 429


def test_the_same_twice_is_one_row_and_a_recorded_call_is_refused(cloud, person, tmp_path):
    a = person()
    o = computer(cloud, a, tmp_path)
    o.scanned("run-1")
    sent = list(o.d["waiting"])
    assert o.send() == ""
    call = {"token": o.d["token"], "seq": o.d["seq"], "items": sent}
    assert cloud.rpc("send", call) == (409, {"code": "PT409", "details": None, "hint": None, "message": "replayed"})
    assert cloud.rpc("send", call | {"seq": call["seq"] + 1}) == (200, {"received": 1, "added": 0}) and len(rows(cloud, a)) == 1
    o.d["seq"] = call["seq"] + 1
    o.scanned("run-1")  # the answer was lost: it goes again
    assert o.send() == "" and len(rows(cloud, a)) == 1


def test_a_removed_computer_is_out_at_once_and_can_leave_by_itself(cloud, person, tmp_path):
    a = person()
    o = computer(cloud, a, tmp_path)
    o.scanned("run-1")
    o.send()
    device = rows(cloud, a, "devices")[0]["id"]
    assert cloud.rpc("remove_device", {"device": device}, a)[0] in (200, 204)
    o.scanned("run-2")
    assert o.send() == "removed" and not o.on and len(rows(cloud, a)) == 1  # what it had sent stays until the person deletes it
    again = computer(cloud, a, tmp_path)
    again.scanned("run-3")
    again.send()
    assert again.leave(erase=True) and len(rows(cloud, a)) == 1 and len(rows(cloud, a, "devices")) == 1


def test_only_short_summaries_are_taken(cloud, person, tmp_path):
    a = person()
    o = computer(cloud, a, tmp_path)
    seq = o.d["seq"] + 1
    bad = [[], {}, None, "x", [1], [item()] * 51, [item(url="https://shop.example")], [item(score=101)], [item(site="x" * 41)], [item(site=None)], [item(scanned_at="soon")], [item(high=-1)],
           [item(id="1")], [{k: v for k, v in item().items() if k != "low"}], [item(high=10**12)]]
    for items in bad:
        status, got = cloud.rpc("send", {"token": o.d["token"], "seq": seq, "items": items})
        assert (status, got["message"]) == (400, "bad_items"), (items, got)
    assert rows(cloud, a) == []
    assert cloud.rpc("send", {"token": o.d["token"], "seq": seq, "items": [item(score=None)]})[0] == 200  # a bad call does not use up its number
    for n in range(3):
        assert cloud.rpc("send", {"token": o.d["token"], "seq": seq + 1 + n, "items": [item() for _ in range(50)]})[0] == 200
    assert cloud.rpc("send", {"token": o.d["token"], "seq": seq + 9, "items": [item() for _ in range(50)]})[1]["message"] == "too_many_today"
    assert cloud.rpc("send", {"token": "f" * 64, "seq": seq + 9, "items": [item()]})[1]["message"] == "removed"


def test_old_summaries_go_by_themselves(cloud, person, tmp_path):
    a = person()
    o = computer(cloud, a, tmp_path)
    cloud.rpc("send", {"token": o.d["token"], "seq": 1, "items": [item(scanned_at="2020-01-01T00:00:00Z"), item(scanned_at=time.strftime("%Y-%m-%dT%H:00:00Z", time.gmtime()))]})
    assert len(rows(cloud, a)) == 1


def test_an_outage_and_an_empty_quota_are_survived(cloud, person, tmp_path):
    a = person()
    o = computer(cloud, a, tmp_path)
    for n, (fail, why) in enumerate((((402, b'{"message":"exceed_egress_quota"}'), "quota"), ((503, b""), "away"))):
        cloud.fail = fail
        o.scanned(f"run-{n}")
        assert o.send() == why and o.on
    cloud.fail = None
    assert o.send() == "" and len(rows(cloud, a)) == 2


def test_an_account_that_is_deleted_leaves_nothing(cloud, person, tmp_path):
    a = person()
    o = computer(cloud, a, tmp_path)
    o.scanned("run-1")
    o.send()
    user = rows(cloud, a)[0]["user_id"]
    assert cloud.rpc("delete_account", token=a)[0] in (200, 204)
    left = cloud.sql(f"select (select count(*) from auth.users where id='{user}') + (select count(*) from public.devices where user_id='{user}') + "
                     f"(select count(*) from public.summaries where user_id='{user}') + (select count(*) from private.pairings where user_id='{user}')")
    assert left == "0" and o.send() == "" and rows(cloud, a) == []
    o.scanned("run-2")
    assert o.send() == "removed"


def test_secrets_are_not_kept_in_the_database(cloud, person, tmp_path):
    a = person()
    c = code(cloud, a)
    o = computer(cloud, a, tmp_path)
    dump = cloud.sql("select d::text from private.device_keys d union all select p::text from private.pairings p union all select d::text from public.devices d")
    assert o.d["token"] not in dump and c not in dump and json.dumps(o.state()).count(o.d["token"]) == 0


def test_every_table_is_locked(cloud):
    assert cloud.sql("select count(*) from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname in ('public','private') and c.relkind='r' and not c.relrowsecurity") == "0"
    open_ = cloud.sql("select string_agg(p.proname || ':' || r.rolname, ',' order by p.proname, r.rolname) from pg_proc p join pg_namespace n on n.oid=p.pronamespace "
                      "cross join (values ('anon'),('authenticated')) r(rolname) where n.nspname in ('public','private') and has_function_privilege(r.rolname, p.oid, 'execute')")
    assert open_ == "delete_account:authenticated,leave:anon,new_pairing:authenticated,pair:anon,remove_device:authenticated,send:anon"


def test_trouble_while_joining_leaves_it_off(cloud, person, tmp_path):
    o = Online(tmp_path / "o.json", lambda _: None)
    from .online_stack import KEY
    with pytest.raises(Trouble) as exc:
        o.join(f"{cloud.url} {KEY} AAAA-BBBB-CCCC", "", {})
    assert exc.value.code == "bad_code" and not o.on
