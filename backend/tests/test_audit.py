"""Page-quality checks, element positions, fix advice and the score."""

import re

import pytest

from siteveriq import checks_audit
from siteveriq.fixes import FIXES
from siteveriq.messages import LANGS, MESSAGES, localized
from siteveriq.score import run_score, score

from .test_e2e import api, start, wait  # noqa: F401

OBS = {"url": "https://shop.example/", "screenshot": "step-001.jpg", "signals": {}}
CLEAN = {"description": "x", "robots": "", "viewport": "width=device-width", "h1": 1, "speed": {}}


def kinds(audit, obs=OBS):
    return {f["kind"] for f in checks_audit.analyze_audit(CLEAN | audit, obs, 1)}


def test_a_clean_page_has_no_findings():
    assert kinds({}) == set()


def test_speed_is_reported_only_above_the_poor_limit():
    assert kinds({"speed": {"lcp_ms": 4000, "cls": 0.25, "bytes": 5_000_000}}) == set()
    assert kinds({"speed": {"lcp_ms": 4001, "cls": 0.26, "bytes": 5_000_001}}) == {"slow_lcp", "layout_shift", "heavy_page"}


@pytest.mark.parametrize("value,blocked", [
    ("width=device-width, initial-scale=1", False), ("width=device-width, user-scalable=no", True),
    ("width=device-width, user-scalable=0", True), ("width=device-width, maximum-scale=1.0", True),
    ("width=device-width, maximum-scale=5", False), ("width=device-width, user-scalable=yes", False)])
def test_zoom_blocking(value, blocked):
    assert ("mobile_zoom_blocked" in kinds({"viewport": value})) is blocked


def test_noindex_is_reported_for_the_home_page_only():
    assert kinds({"robots": "noindex, follow"}) == {"seo_noindex"}
    assert kinds({"robots": "noindex"}, OBS | {"url": "https://shop.example/cart"}) == set()


def test_insecure_password_is_not_reported_for_local_development():
    audit = {"passwordFields": ["#pw"]}
    assert kinds(audit, OBS | {"url": "http://shop.example/login"}) == {"insecure_password"}
    assert kinds(audit, OBS | {"url": "http://127.0.0.1:8100/login"}) == set()
    assert kinds(audit) == set()


def test_broken_images_already_reported_or_blocked_by_scope_are_not_repeated():
    src = "https://shop.example/a.png"
    audit = {"brokenImages": [{"selector": "img", "src": src}]}
    assert kinds(audit) == {"image_unreadable"}
    assert kinds(audit, OBS | {"signals": {"bad_responses": [{"url": src, "status": 404}]}}) == set()
    assert kinds({"brokenImages": [{"selector": "img", "src": "https://cdn.example/a.png"}]}) == set()


def test_every_finding_kind_has_advice_in_both_languages():
    for msg in MESSAGES:
        kind = msg.split(".")[0]
        assert set(FIXES[kind]) == set(LANGS), kind
        text = localized({"kind": kind, "msg": msg, "params": {}})
        assert all(text[lang]["why"] and text[lang]["fix"] for lang in LANGS)
    assert all(re.search("[؀-ۿ]", s) for f in FIXES.values() for s in f["ar"])


def test_score_is_simple_arithmetic_and_absent_when_nothing_was_seen():
    assert score([]) == 100 and score(["high", "medium", "low", "info"]) == 77 and score(["high"] * 9) == 0
    done = {"status": "completed", "usage": {"pages_observed": 1}}
    assert run_score(done, []) == 100
    assert run_score(done | {"usage": {"pages_observed": 0}}, []) is None
    assert run_score(done | {"status": "failed"}, []) is None


@pytest.mark.browser
def test_lab_page_faults_are_found_with_their_positions(api, shop_url):  # noqa: F811
    c, _ = api
    d = wait(c, start(c, shop_url + "/__fixture/owl-lab", max_steps=1))
    assert d["status"] == "completed", d["error"]
    by = {f["kind"]: f for f in d["findings"]}
    assert set(by) == {"a11y_contrast", "content_leak", "content_placeholder", "dead_anchor", "image_unreadable",
                       "mobile_zoom_blocked", "mobile_overflow", "a11y_unnamed_control", "seo_description", "seo_h1",
                       "missing_csp", "missing_hsts", "missing_xcto", "missing_xfo", "missing_permissions_policy",
                       "missing_referrer_policy", "robots_missing"}
    spots = {k: f["evidence"].get("spot") for k, f in by.items()}
    assert spots["a11y_contrast"]["shot"] == "step-001.jpg" and by["a11y_contrast"]["params"]["fg"] == "#bbbbbb"
    assert by["dead_anchor"]["params"]["target"] == "#nowhere"
    assert spots["a11y_unnamed_control"]["shot"].startswith("focus-")  # below the fold: a closer picture
    assert spots["mobile_overflow"]["shot"].startswith("mobile-") and spots["mobile_overflow"]["device"] == "phone"
    assert by["mobile_overflow"]["evidence"]["selector"] == "#wide"  # not the box that scrolls on its own
    for k in ("a11y_contrast", "content_leak", "a11y_unnamed_control", "mobile_overflow"):
        s = spots[k]
        assert 0 <= s["x"] < 1 and 0 <= s["y"] < 1 and s["w"] > 0 and s["h"] > 0 and s["x"] + s["w"] <= 1.001
        assert c.get(f"/api/runs/{d['id']}/artifacts/{s['shot']}").status_code == 200
    report = c.get(f"/api/runs/{d['id']}/report.json").json()
    names = {a["name"] for a in report["artifacts"]}
    assert {s["shot"] for s in spots.values() if s} <= names and all(a["intact"] for a in report["artifacts"])
    assert d["score"] == report["score"]["value"] == score(f["severity"] for f in d["findings"])
    html = c.get(f"/api/runs/{d['id']}/report.html?lang=ar").text
    assert "طريقة الإصلاح" in html and 'class="spot phone"' in html and "<script" not in html


@pytest.mark.browser
def test_shop_defects_carry_positions(api, shop_url):  # noqa: F811
    c, _ = api
    d = wait(c, start(c, shop_url + "/"))
    by = {f["kind"]: f for f in d["findings"]}
    for k in ("business_logic_subtotal", "a11y_img_alt", "a11y_field_label", "broken_link", "broken_resource"):
        assert by[k]["evidence"].get("spot"), k
    assert by["broken_link"]["step_idx"] == 1
