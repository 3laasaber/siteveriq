"""What a real site taught: a policy given inside the page counts, a trap for robots is no form field, and one fault of the
template is one problem however many pages show it."""

import threading
import time
from dataclasses import replace

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from siteveriq import security_checks
from siteveriq.budget import BudgetLimits
from siteveriq.checks import with_fingerprint
from siteveriq.db import Database
from siteveriq.orchestrator import RunContext
from siteveriq.scope import validate_target

from .conftest import _free_port

POLICY = "default-src 'self'; script-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'"


def test_the_policy_inside_the_page_is_read():
    for tag in (f'<meta http-equiv="Content-Security-Policy" content="{POLICY}">', f"<META content=\"{POLICY.replace(chr(39), '&#x27;')}\" HTTP-EQUIV=content-security-policy>".replace("=content-security-policy", "='content-security-policy'")):
        assert security_checks.policy_in_page(f"<html><head><meta charset=utf-8>{tag}</head>") == POLICY
    assert security_checks.policy_in_page('<meta name="description" content="Content-Security-Policy">') == ""


def test_inline_scripts_are_judged_by_the_rule_for_scripts():
    def kinds(v):
        return {f["kind"] for f in security_checks.analyze_security_headers({"content-security-policy": v}, "https://shop.example/")}
    assert "csp_unsafe_inline" in kinds("style-src 'unsafe-inline'; script-src 'self' 'unsafe-inline'")
    assert "csp_unsafe_inline" in kinds("default-src 'self' 'unsafe-inline'")
    for fine in ("default-src 'self'; style-src 'unsafe-inline'; script-src 'self'", "script-src 'nonce-abc' 'unsafe-inline'"):
        assert "csp_unsafe_inline" not in kinds(fine)


def test_half_a_year_is_not_called_too_short():
    def kinds(v):
        return {f["kind"] for f in security_checks.analyze_security_headers({"strict-transport-security": v}, "https://shop.example/")}
    assert "weak_hsts" not in kinds("max-age=15552000; includeSubDomains") and "weak_hsts" in kinds("max-age=2592000")


def test_a_heavy_template_is_one_problem():
    a, b = (with_fingerprint({"kind": "too_many_requests", "title": f"Too many requests ({n})", "category": "resources", "url": f"https://shop.example/{n}"}) for n in (88, 120))
    assert a["fingerprint"] == b["fingerprint"]


@pytest.mark.browser
def test_a_scan_of_such_a_site(settings, tmp_path):
    app = FastAPI()

    @app.get("/{path:path}")
    def page(path: str):
        return HTMLResponse(f"""<!doctype html><html lang="en"><head><title>{path or 'Home'}</title><meta http-equiv="Content-Security-Policy" content="{POLICY}"></head>
            <h1>{path or 'Home'}</h1><a href="/">Home</a> <a href="/news">News</a> <a href="/team">Team</a><script>console.error('Widget 4711 did not load')</script>
            <form action="/find"><label>Words <input name="q"></label><input name="nickname"><input name="website" tabindex="-1" aria-hidden="true"><button>Find</button></form>""")
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    s = replace(settings, allowed_private_targets=[f"127.0.0.1:{port}"], allowed_ports=[port])
    db, target, limits = Database(tmp_path / "s.sqlite"), validate_target(f"http://127.0.0.1:{port}/", s), BudgetLimits(5, 60, 0.0)
    rid = db.create_run(org_id="o", created_by="u", target_url=target.url, origin=target.origin, planner="heuristic", limits=limits)
    RunContext(rid, target, limits, "heuristic", s, db).run()
    server.should_exit = True
    found = db.findings(rid)
    kinds = [f["kind"] for f in found]
    assert "missing_csp" not in kinds and "missing_xcto" in kinds and "csp_unsafe_inline" in kinds
    assert {f["evidence"]["name"] for f in found if f["kind"] == "a11y_field_label"} == {"nickname"}  # the one that visitors see
    assert kinds.count("console_error") == 1 and next(f for f in found if f["kind"] == "console_error")["occurrences"] >= 2
