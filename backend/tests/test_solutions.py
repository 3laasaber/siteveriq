"""Every kind that an engine can report has bilingual text and fix code."""

import re
from pathlib import Path

import pytest

from siteveriq import solutions
from siteveriq.fixes import FIXES
from siteveriq.messages import MESSAGES, engine_of, localized

SRC = Path(solutions.__file__).parent
ENGINE_KINDS = {k for name in ("security_checks.py", "performance_checks.py")
                for k in re.findall(r'"(?:kind|msg)": "(\w+)"', (SRC / name).read_text("utf-8"))}
KINDS = sorted(ENGINE_KINDS | {m.split(".")[0] for m in MESSAGES})


@pytest.mark.parametrize("kind", KINDS)
def test_kind_has_advice_and_code(kind):
    assert set(FIXES[kind]) == {"en", "ar"}
    if kind in solutions.NO_CODE:
        return
    code = solutions.for_kind(kind)
    assert code and all(c["technology"] and c["code"].strip() for c in code)


def test_engine_findings_are_rendered_in_both_languages_without_holes():
    from siteveriq import performance_checks as perf, security_checks as sec
    url = "http://shop.example/login?a=1"
    found = sec.analyze_security_headers({"Server": "nginx/1.1", "X-Powered-By": "PHP/8", "X-XSS-Protection": "1",
                                          "Content-Security-Policy": "script-src 'unsafe-inline' 'unsafe-eval' *"}, url)
    found += sec.analyze_csp_directives("script-src 'unsafe-inline' *", url)
    found += sec.analyze_cors({"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Credentials": "true"}, url)
    found += sec.analyze_cookies([{"name": "sid", "secure": False, "httpOnly": False, "sameSite": ""}], url)
    found += sec.analyze_exposed_paths([{"path": ".env", "status": 200}])
    found += sec.analyze_robots_txt("User-agent: *\nDisallow: /admin\n", "http://shop.example")[0]
    found += sec.analyze_error_disclosure("You have an error in your SQL syntax near", url)
    found += perf.analyze_resources({"total_transfer_bytes": 9_000_000, "total_count": 300, "render_blocking_count": 20}, url)
    assert len({f["kind"] for f in found}) >= 15
    for f in found:
        text = localized(f)
        assert set(text) == {"en", "ar"}, f["kind"]
        for lang in text.values():
            assert lang["fix"] and "{" not in lang["title"] + lang["detail"], (f["kind"], lang)
        assert engine_of(f["kind"]) == f["engine"]


def test_plain_http_is_one_finding_and_not_a_missing_hsts():
    from siteveriq.security_checks import analyze_security_headers
    kinds = [f["kind"] for f in analyze_security_headers({}, "http://shop.example/")]
    assert "no_https" in kinds and "missing_hsts" not in kinds
    assert "no_https" not in [f["kind"] for f in analyze_security_headers({}, "http://127.0.0.1:8100/")]
    assert "missing_hsts" in [f["kind"] for f in analyze_security_headers({}, "https://shop.example/")]
