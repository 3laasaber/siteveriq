"""The integrated report on one synthetic bilingual shop, end to end with a real browser.

First only the address, read-only. Then the same build with everything that the owner can connect, as a local copy where forms may be
sent. Then the repaired build. What was not connected has to stay unknown, and a repair counts only when the same check ran again."""

import json
import time
import urllib.request

import pytest

from .test_e2e import api, start, wait  # noqa: F401

pytestmark = pytest.mark.browser


def repair(shop_url, fixed):
    urllib.request.urlopen(urllib.request.Request(shop_url + "/__fixture/repair", json.dumps({"fixed": fixed}).encode(), {"content-type": "application/json"}), timeout=10).close()


def report(c, rid):
    r = c.get(f"/api/runs/{rid}/report")
    assert r.status_code == 200, r.text
    return r.json(), {a["id"]: a for a in r.json()["areas"]}


def connect(c, host):
    now = time.time()
    for kind, data in {
        "api": {"endpoints": [{"path": "/about", "status": 200}, {"path": "/no-such-address", "status": 200}]},
        "database": {"at": now, "connections_used": 12, "connections_max": 100, "disk_percent": 91, "last_backup_at": now - 7200},
        "funnel": {"at": now, "from_at": now - 7 * 86400, "consent": True, "device": "all",
                   "steps": [{"name": "Product", "visitors": 1000}, {"name": "Cart", "visitors": 300}, {"name": "Order", "visitors": 120}]},
    }.items():
        r = c.put(f"/api/sites/{host}/sources/{kind}", json=data)
        assert r.status_code == 200, r.text


def test_address_only_then_connected_then_repaired(api, shop_url):  # noqa: F811
    c, _ = api
    host = shop_url.split("//")[1].split(":")[0]

    first = wait(c, start(c, shop_url + "/", read_only=True))
    assert first["status"] == "completed", first["error"]
    assert not any(s["action"]["type"] == "fill_submit" for s in first["steps"])
    alone, areas = report(c, first["id"])
    assert len(alone["areas"]) == 16 and alone["scope"]["read_only"] is True
    for name in ("api", "database", "infrastructure", "conversion", "competitors", "monitoring", "defender", "workflows"):
        assert areas[name]["state"] == "connect" and areas[name]["score"] is None, name
    assert {c_["why"] for c_ in areas["workflows"]["checks"]} == {"read_only"}
    assert areas["navigation"]["score"] <= 59  # a broken link and a script error were seen
    assert next(x for x in areas["devices"]["checks"] if x["id"] == "safari")["result"] == "not_run"
    assert alone["overall"]["score"] is not None and "workflows" not in alone["overall"]["areas"]

    connect(c, host)
    second = wait(c, start(c, shop_url + "/"))
    full, areas = report(c, second["id"])
    assert areas["workflows"]["score"] is not None and any(x["id"] == "totals" and x["result"] == "failed" for x in areas["workflows"]["checks"])
    assert [x["result"] for x in areas["api"]["checks"]] == ["passed", "failed"]
    db = {x["id"]: x["result"] for x in areas["database"]["checks"]}
    assert db == {"backup": "passed", "connections": "passed", "disk": "failed", "cache": "not_run", "slow": "not_run", "lag": "not_run"}
    assert [n.get("lost_percent") for n in areas["conversion"]["numbers"][:3]] == [None, 70.0, 60.0] and areas["conversion"]["score"] is None
    assert areas["infrastructure"]["state"] == "connect"  # never connected, so still unknown
    assert not full["change"]["comparable"]  # the first scan only read

    repair(shop_url, True)
    try:
        third = wait(c, start(c, shop_url + "/"))
    finally:
        repair(shop_url, False)
    after, areas = report(c, third["id"])
    change = after["change"]
    fixed = {f["kind"] for f in change["fixed"]}
    assert {"business_logic_subtotal", "broken_link", "js_error", "a11y_img_alt"} <= fixed
    assert not {"business_logic_subtotal", "broken_link"} & {f["kind"] for f in change["still"] + change["not_checked"]}
    assert next(x for x in areas["workflows"]["checks"] if x["id"] == "totals")["result"] == "passed"
    assert areas["navigation"]["score"] > next(a for a in full["areas"] if a["id"] == "navigation")["score"]
    for lang, word in (("en", "The 16 areas"), ("ar", "الأقسام الستة عشر")):
        page = c.get(f"/api/runs/{third['id']}/report-pro.html?lang={lang}").text
        assert word in page and "<script" not in page
