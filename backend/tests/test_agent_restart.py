"""A page that freezes the browser costs that page, not the scan. A site that always does it ends the scan as failed."""

from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse

from siteveriq.agent.runner import MAX_RESTARTS, Account

from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)

FREEZE = "<script>setTimeout(() => { while (true) {} }, 50)</script>"


@pytest.fixture
def settings(settings):
    return replace(settings, command_timeout_s=8.0)


def site(frozen: set[str]) -> FastAPI:
    app = FastAPI()
    signed_in: set[str] = set()

    def html(path: str, body: str) -> HTMLResponse:
        return HTMLResponse(f'<!doctype html><html lang=en><head><title>{path}</title></head><body><nav><a href="/">Home</a> <a href="/report">Report</a> <a href="/team">Team</a>'
                            f'</nav><main><h1>Page {path}</h1>{body}</main>{FREEZE if path in frozen else ""}</body></html>')

    @app.get("/sign-in")
    def form():
        return html("/sign-in", "<form method=post action=/sign-in><label>Email <input name=email type=email></label><label>Password <input name=pw type=password></label><button>Sign in</button></form>")

    @app.post("/sign-in")
    def enter():
        signed_in.add("again" if signed_in else "once")
        return RedirectResponse("/", 303)

    @app.get("/{path:path}")
    def page(path: str):
        return html("/" + path, "<p>Salt &amp;amp; pepper for the team.</p>" if path == "team" else "<p>Nothing to see.</p>") if path in ("", "report", "team") else HTMLResponse("<h1>Not found</h1>", 404)

    app.state.signed_in = signed_in
    return app


@pytest.mark.browser
def test_one_frozen_page_is_told_and_the_scan_goes_on(scan):  # noqa: F811
    app = site({"/report"})
    run, findings, _, db, ctx = scan(Scripted(), app=app, accounts=[Account("staff", "staff@team.example", "pw-2026-pw", "")], steps=80, seconds=200)
    assert run["status"] == "completed", run["error"]
    assert 1 <= run["usage"]["browser_restarts"] <= MAX_RESTARTS
    assert any(s["url"].endswith("/report") and "started again" in s["reason"] for s in run["usage"]["skipped"])
    assert "agent_raw_code" in {f["kind"] for f in findings}  # the page after the frozen one was still tested
    shots = [s["screenshot"] for s in db.steps(run["id"]) if s.get("screenshot")]
    assert len(shots) == len(set(shots))


@pytest.mark.browser
def test_a_site_that_always_freezes_is_a_failed_scan(scan):  # noqa: F811
    run, *_ = scan(Scripted(), app=site({"/", "/report", "/team"}), steps=80, seconds=200)
    assert run["status"] == "failed" and "WorkerTimeout" in run["error"]
    assert run["usage"]["browser_restarts"] <= MAX_RESTARTS
