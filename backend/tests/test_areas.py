"""The report must never turn missing evidence into a pass, and anyone must be able to recalculate its scores."""

import copy
import re
import time

import pytest

from siteveriq import areas
from siteveriq.messages import MESSAGES
from siteveriq.report_pdf import generate_report_html, hide

GROUPS = ["page", "quality", "axe", "keyboard", "headers", "security", "performance", "layout"]
NOW = 1_800_000_000.0


def page(path="/", ran=GROUPS, role="", **facts):
    search = {"title": "A shop for lamps", "parts": {"images": 1, "forms": 1, "links": 4, "media": 0}, "words": 200, "shared": True, "h1": ["Lamps"], "jsonld": {"blocks": 0, "broken": 0}, "alternates": []}
    return {"url": "https://shop.example" + path, "role": role, "step": 1, "ran": list(ran), "facts": {"fields": 1, "no_alt": 0, "lang": "en", "title": "Lamps", "search": search, "forms": [], "headings": ["Lamps"], **facts}}


def examined(pages=None, known=4, site=("tls", "paths", "robots", "sitemap"), read_only=True, **more):
    return {"data": {"examined": {"version": 1, "read_only": read_only, "pages": [page(p) for p in ("/", "/a", "/b", "/c")] if pages is None else pages, "known": known, "site": list(site),
                                  "links": {"known": 9, "answered": 9, "silent": 0}, "browser": {}, **more}}}


def run(**more):
    return {"id": "r1", "origin": "https://shop.example", "target_url": "https://shop.example/", "status": "completed", "planner": "agent", "started_at": NOW, "created_at": NOW} | more


def finding(kind, severity="medium", url="https://shop.example/", standing="confirmed", key=None):
    return {"fingerprint": key or kind, "kind": kind, "severity": severity, "title": kind, "detail": "d", "url": url, "standing": standing, "evidence": {}}


def made(findings=(), events=None, steps=(), not_run=(), watch=None, **r):
    out = areas.evaluate(run(**r), list(findings), list(steps), [examined()] if events is None else events, list(not_run), watch, NOW)
    return out, {a["id"]: a for a in out["areas"]}


def step(kind, **outcome):
    return {"action": {"type": kind}, "outcome": outcome}


def check(a, name):
    return next(c for c in a["checks"] if c["id"] == name)


def test_sixteen_areas_with_texts_in_both_languages():
    assert len(areas.AREAS) == 16 and len({a.id for a in areas.AREAS}) == 16
    assert len(areas.CHECKS) == sum(len(a.checks) for a in areas.AREAS)
    for en, ar in [(x.en, x.ar) for a in areas.AREAS for x in (a, *a.checks)] + list(areas.WHY.values()) + list(areas.STATES.values()) + list(areas.ADVICE.values()):
        assert en and re.search("[؀-ۿ]", ar), en


def test_every_kind_of_finding_belongs_to_exactly_one_check():
    for kind in {k.split(".")[0] for k in MESSAGES} - areas.IGNORED:
        exact = [i for i, (_, c) in areas.CHECKS.items() if kind in c.kinds]
        loose = [i for i, (_, c) in areas.CHECKS.items() if any(k.endswith("*") and kind.startswith(k[:-1]) for k in c.kinds)]
        assert len(exact) == 1 or (not exact and len(loose) == 1), (kind, exact, loose)
        assert areas.area_of(kind)[1].id == (exact or loose)[0].split("@")[0]


def test_a_clean_and_complete_visit_has_a_score():
    out, a = made()
    assert out["overall"]["score"] == 100 and out["overall"]["withheld"] == []
    assert a["search"]["score"] == 100 and a["search"]["state"] == "measured"
    assert a["devices"]["state"] == "partial"  # two browsers were not used, and the report says so
    assert [x["id"] for x in a["devices"]["reasons"]] == ["one_browser"]


@pytest.mark.parametrize("group", GROUPS)
def test_what_did_not_run_never_passes(group):
    pages = [page(p, [g for g in GROUPS if g != group]) for p in ("/", "/a", "/b", "/c")]
    _, a = made(events=[examined(pages)])
    hit = [(x, c) for x in areas.AREAS for c in x.checks if c.group == group]
    assert hit
    for x, c in hit:
        assert check(a[x.id], c.id)["result"] in ("not_run", "not_applicable"), (x.id, c.id)


def test_no_connection_and_no_visit_mean_unknown():
    out, a = made()
    for name in ("workflows", "api", "database", "infrastructure", "conversion", "competitors", "monitoring", "defender"):
        assert a[name]["state"] == "connect" and a[name]["score"] is None and a[name]["reasons"], name
    assert not set(out["overall"]["areas"]) & {"workflows", "api", "database", "infrastructure"}
    out, a = made(events=[])  # a scan from before this report
    assert out["overall"]["score"] is None and out["overall"]["withheld"][0]["id"] == "no_record"
    assert all(x["score"] is None for x in a.values()) and a["security"]["state"] == "unavailable"
    out, _ = made(events=[examined([], 0, [])])
    assert out["overall"]["score"] is None and out["counts"]["passed"] == 0


def test_the_overall_score_is_withheld():
    assert made(status="failed")[0]["overall"]["withheld"][0]["id"] == "unfinished"
    out, _ = made(events=[examined(known=40)])  # 4 of 40 pages
    assert out["overall"]["score"] is None and [w["id"] for w in out["overall"]["withheld"]] == ["pages"]
    assert "4 of 40" in out["overall"]["withheld"][0]["text"]["en"]
    many = [page(f"/{i}") for i in range(20)]
    assert made(events=[examined(many, known=500)])[0]["overall"]["score"] == 100
    out, _ = made(events=[examined([page(p, ["page", "quality", "headers", "security", "layout"]) for p in ("/", "/a")])])
    assert out["overall"]["score"] is None
    assert "Speed in our test browser" in next(w for w in out["overall"]["withheld"] if w["id"] == "area")["text"]["en"]


def test_scores_can_be_recalculated_by_hand():
    out, a = made([finding("broken_link")])
    nav = a["navigation"]
    ran = [c for c in nav["checks"] if c["result"] in ("passed", "failed")]
    assert nav["score"] == round(89 * sum(c["weight"] for c in ran if c["result"] == "passed") / sum(c["weight"] for c in ran)) == 64  # a medium problem is open
    assert nav["coverage"] == round(100 * 18 / 21)
    total = sum(x["score"] * x["weight"] for x in out["areas"] if x["score"] is not None and x["weight"])
    assert out["overall"]["score"] == min(100, round(total / sum(out["overall"]["weights"].values())))


@pytest.mark.parametrize("severity", ["critical", "high", "medium", "low"])
def test_one_grave_problem_is_not_hidden_by_a_good_mean(severity):
    out, a = made([finding("seo_language_link", severity)], events=[examined([page(p) | {"facts": page(p)["facts"] | {"search": page()["facts"]["search"] | {"alternates": ["x"]}}} for p in ("/", "/a", "/b", "/c")])])
    assert a["search"]["score"] <= areas.CAPS[severity]
    assert out["overall"]["score"] <= areas.OVERALL_CAPS.get(severity, 100)


def test_every_repair_moves_the_score():
    two = made([finding("missing_csp", "high"), finding("missing_hsts", "high")])[1]["security"]["score"]
    one = made([finding("missing_csp", "high")])[1]["security"]["score"]
    assert two < one < areas.CAPS["high"]


def test_opinions_notes_and_marked_findings():
    _, a = made([finding("broken_link", standing="suspected")])
    assert check(a["navigation"], "links")["result"] == "unclear" and a["navigation"]["score"] == 100  # said by a model only: neither good nor bad
    assert a["navigation"]["coverage"] < made()[1]["navigation"]["coverage"]
    for standing in ("false_positive", "fixed"):  # decided after the scan: shown, but nobody can mark a better score
        out, a = made([finding("broken_link", standing=standing)])
        c = check(a["navigation"], "links")
        assert (c["result"], c["why"]) == ("failed", "settled") and out["plan"] == []
    _, a = made([finding("seo_description", "info"), finding("server_version_disclosure", "info")])
    assert check(a["search"], "description")["result"] == "failed" and check(a["security"], "versions")["result"] == "passed"
    out, _ = made([finding("seo_description", "info"), finding("broken_link", standing="suspected"), finding("js_error")])
    assert [p["fingerprint"] for p in out["plan"]] == ["js_error", "broken_link"]  # proved before suspected, notes not at all


def test_most_pages_without_an_answer_is_unclear():
    pages = [page("/"), *(page(f"/{i}", ["page"]) for i in range(3))]
    _, a = made(events=[examined(pages)])
    c = check(a["security"], "headers")
    assert (c["result"], c["pages"], c["of"], c["why"]) == ("unclear", 1, 4, "missed_pages")
    _, a = made(not_run=[{"check": "robots", "reason": "failed"}], events=[examined(site=["tls", "paths"])])
    assert (check(a["search"], "robots")["result"], check(a["search"], "robots")["why"]) == ("not_run", "failed")


def test_functions_count_only_when_they_were_really_tried():
    steps = [step("form"), step("bad"), step("filter"), step("visit")]
    _, a = made(events=[examined(read_only=False)], steps=steps)
    got = {c["id"]: c["result"] for c in a["workflows"]["checks"]}
    assert got == {"totals": "not_run", "accepts": "passed", "refuses": "passed", "finding": "passed", "keeping": "not_run"}
    assert a["workflows"]["score"] is None and a["workflows"]["coverage"] == 55  # too little for a score
    _, a = made(events=[examined(read_only=False)], steps=[*steps, step("calc")])
    assert a["workflows"]["score"] == 100
    _, a = made(events=[examined(read_only=False)], steps=[step("goto"), step("fill_submit")])
    assert check(a["navigation"], "controls")["result"] == "not_run"  # sending a form does not show that buttons work


def used(**kinds):
    return [{"data": {"connected": {k: {"data": v, "updated_at": NOW} for k, v in kinds.items()}}}]


def test_connected_numbers():
    d = {"at": NOW - 60, "last_backup_at": NOW - 7200, "connections_used": 90, "connections_max": 100, "disk_percent": 50}
    _, a = made(events=[*used(database=d), examined()])
    got = {c["id"]: c["result"] for c in a["database"]["checks"]}
    assert got == {"backup": "passed", "connections": "failed", "disk": "passed", "cache": "not_run", "slow": "not_run", "lag": "not_run"}
    assert a["database"]["score"] == 65 and a["database"]["state"] == "partial"
    plan = made([finding("js_error")], events=[*used(database=d), examined()])[0]["plan"]
    assert [(p["check"], p["fingerprint"]) for p in plan] == [("scripts", "js_error"), ("connections", None)] and plan[1]["value"] == 90.0
    _, a = made(events=[*used(database=d | {"at": NOW - 90000}), examined()])
    assert a["database"]["state"] == "unavailable" and a["database"]["reasons"][0]["id"] == "stale" and a["database"]["score"] is None
    _, a = made(events=[*used(api={"endpoints": []}), examined()])
    assert a["api"]["state"] == "unavailable"  # connected, but never called
    calls = [{"path": "/api/items", "status": 200, "ms": 20, "missing": [], "well": True}, {"path": "/api/x", "status": None, "ms": 0, "missing": [], "well": None}]
    _, a = made(events=[*used(api={"endpoints": []}), examined(api=calls)])
    assert [c["result"] for c in a["api"]["checks"]] == ["passed", "not_run"] and a["api"]["score"] is None


def test_visitors_and_competitors_have_numbers_but_no_score():
    f = {"at": NOW, "from_at": NOW - 9, "consent": True, "device": "all", "steps": [{"name": "Cart", "visitors": 200}, {"name": "Order", "visitors": 50}]}
    _, a = made(events=[*used(funnel=f), examined()])
    assert a["conversion"]["numbers"][1]["lost_percent"] == 75 and a["conversion"]["score"] is None and a["conversion"]["weight"] == 0
    f["steps"][0]["visitors"] = 60
    _, a = made(events=[*used(funnel=f), examined()])
    assert a["conversion"]["numbers"][1]["lost_percent"] is None and a["conversion"]["state"] == "partial"
    o = {"url": "https://other.example/", "device": "phone", "loads": 5, "at": NOW, "lcp_ms": 900}
    _, a = made(events=[*used(competitors={"observations": [o]}), examined([page("/", speed={"lcp_ms": 1200, "cls": 0, "bytes": 90000})])])
    assert a["competitors"]["numbers"][0]["lcp_ms"] == 1200 and a["competitors"]["numbers"][1]["comparable"] is False  # a phone against a computer


def test_monitoring_and_defender_show_their_own_state():
    m = {"enabled": True, "status": "ok", "last_check_at": NOW - 60, "interval_min": 5, "checks": 10, "up_percent": 100.0, "open_alerts": 0}
    assert made(watch={"monitor": m})[1]["monitoring"]["state"] == "measured"
    for old in ({"enabled": False}, {"last_check_at": NOW - 86400}, {"last_check_at": None}):
        a = made(watch={"monitor": m | old})[1]["monitoring"]
        assert a["state"] == "unavailable" and a["reasons"][0]["id"] == "paused"
    c = {"monitor": "running", "seen_at": NOW, "keys": [{"state": "problem"}, {"state": "well"}]}
    a = made(watch={"connector": c})[1]["monitoring"]
    assert a["state"] == "measured" and [(x["value"], x["label"]["en"]) for x in a["numbers"]] == [("running", "Program on your server"), (1, "Problems it sees now")]
    a = made(watch={"connector": c | {"monitor": "silent"}})[1]["monitoring"]
    assert a["state"] == "unavailable" and a["reasons"][0]["id"] == "silent" and a["numbers"][1]["value"] is None
    assert made(watch={"connector": c | {"monitor": "waiting", "seen_at": None}})[1]["monitoring"]["state"] == "connect"
    a = made(watch={"changes": [{"measures": ["hsts"], "created_at": NOW, "status": "rolled_back", "reason": None}]})[1]["defender"]
    assert a["numbers"][0]["status"] == "rolled_back" and a["score"] is None


def test_before_and_after():
    was = [finding("broken_link"), finding("js_error", url="https://shop.example/a"), finding("a11y_contrast", url="https://shop.example/gone")]
    old, _ = made(was)
    new, _ = made([finding("console_error")])
    c = areas.compare(old, new, was, [finding("console_error")], [examined()])
    assert c["comparable"] and [f["kind"] for f in c["fixed"]] == ["broken_link", "js_error"]
    assert [f["kind"] for f in c["not_checked"]] == ["a11y_contrast"]  # that page was not opened again
    assert [f["kind"] for f in c["new"]] == ["console_error"] and c["overall"] == [old["overall"]["score"], new["overall"]["score"]]

    blind = [examined([page(p, ["page", "quality"]) for p in ("/", "/a", "/b", "/c")])]
    less, _ = made(events=blind)
    c = areas.compare(old, less, [finding("missing_csp")], [], blind)
    assert c["fixed"] == [] and len(c["not_checked"]) == 1 and not c["comparable"] and c["scores"] == [] and c["overall"] is None
    other = [examined([page(f"/x{i}") for i in range(4)])]
    c = areas.compare(old, made(events=other)[0], was, [], other)
    assert not c["comparable"] and "pages" in c["why"]["en"]


def test_suggestions_are_kept_apart():
    thin = page("/", search=page()["facts"]["search"] | {"words": 5, "shared": False, "title": "Hi"})
    out, a = made(events=[examined([thin])])
    assert {s["id"] for s in out["suggestions"]} == {"few_words", "no_preview", "title_length"}
    assert a["search"]["score"] == 100 and out["plan"] == []


def test_the_page_says_what_is_missing():
    fs = [finding("broken_link")]
    out, _ = made(fs, events=[examined(known=400)])
    for lang, words in (("en", ("No overall score", "4 of 400", "Needs a connection", "The scan used Chromium only", "How the score is made")), ("ar", ("لا توجد درجة عامة", "يحتاج إلى ربط", "كيف تُحسب الدرجة"))):
        html = generate_report_html(run(), fs, out, lang=lang)
        assert all(w in html for w in words), lang
        assert html.count('<section class="area"') == 16 and "<script" not in html and "None" not in re.sub("<style>.*?</style>", "", html, flags=re.S)


def test_people_and_keys_are_hidden():
    # Joined at run time, so that no scanner of this repository takes them for real keys.
    key, token = "sk_" + "live_" + "a1b2c3d4e5f6g7", "eyJ" + "hbGciOiJIUzI1" + ".eyJzdWIiOiIx.c2lnbmF0dXJl"
    text = f"mail jane.doe@example.com or +20 100 123 4567, {key}, {token}, /x?token=abcd1234&page=2"
    got = hide({"detail": [text], "fingerprint": "12345678901234"})
    for gone in ("jane.doe", "123 4567", key, token, "abcd1234"):
        assert gone not in got["detail"][0], gone
    assert "•••@example.com" in got["detail"][0] and "page=2" in got["detail"][0] and got["fingerprint"] == "12345678901234"
    for stays in ("42.5 kB, 1,250.00", "2027-01-01 22:38", "#1f5c45", "HTTP 404 after 1234 ms", "https://shop.example/product/1234567890123"):
        assert hide(stays) == stays


def test_one_page_under_two_addresses_is_one_page():
    out, _ = made(events=[examined([page(p) for p in ("/", "/list?page=1", "/list?page=2")], known=2)])
    assert out["scope"]["pages"] == 2
    assert max(c["of"] for a in out["areas"] if a["group"] == "browse" for c in a["checks"] if c["id"] != "links") == 2
