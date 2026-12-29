"""Links that open a new tab: the real browser keeps the tabs, the agent uses them, and a person in control can too."""

import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from siteveriq.live import LiveRun
from siteveriq.worker_client import WorkerProcess

from .conftest import _free_port

BIG = "display:block;height:120px;font-size:40px"


def site() -> FastAPI:
    app = FastAPI()
    page = lambda title, body: HTMLResponse(f"<!doctype html><html lang=en><title>{title}</title><body style='margin:0'><h1>{title}</h1>{body}")  # noqa: E731
    app.get("/")(lambda: page("Offers", f"<input id=note aria-label=Note style='{BIG}'><a id=terms href='/terms?key=secret' target=_blank style='{BIG}'>Terms</a>"
                                        f"<a id=out href='http://192.0.2.1/' target=_blank style='{BIG}'>Elsewhere</a><button id=many onclick=\"for (let i = 0; i < 9; i++) window.open('/terms?' + i)\">Many</button>"))
    app.get("/terms")(lambda: page("Terms", f"<a id=more href=/more style='{BIG}'>More</a><button id=shut onclick='window.close()'>Close</button>"))
    app.get("/more")(lambda: HTMLResponse("<title>More</title><h1>More</h1>", 404))
    return app


@pytest.fixture
def browser(tmp_path):
    port, told = _free_port(), []
    server = uvicorn.Server(uvicorn.Config(site(), host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    w = WorkerProcess()
    w.on_event = told.append
    base = f"http://127.0.0.1:{port}"

    def call(cmd, **k):
        return w.call({"cmd": cmd, **k}, 30)
    call("init", config={"origin": base, "host_resolver_rules": "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "artifact_dir": str(tmp_path), "agent": True})
    call("live_start")
    call("act", op="goto", value=base + "/")
    yield call, told, base
    w.close()
    server.should_exit = True


def tabs(told):
    e = [e for e in told if e["event"] == "tabs"][-1]
    return [t["title"] for t in e["tabs"]], e["active"]


@pytest.mark.browser
def test_a_new_tab_is_used_and_back_returns_to_the_page_before(browser):
    call, told, base = browser
    look = lambda: call("agent_observe")["observation"]  # noqa: E731
    call("act", op="type", selector="#note", value="half written")
    act = call("act", op="click", selector="#terms")
    assert act["ok"] and act["tab"] == "new" and act["status"] == 200 and look()["title"] == "Terms"
    assert tabs(told) == (["Offers", "Terms"], 1) and "secret" not in str([e for e in told if e["event"] == "tabs"])
    assert call("act", op="click", selector="#more")["status"] == 404 and tabs(told)[0] == ["Offers", "More"]
    assert call("act", op="back")["tab"] is None and look()["title"] == "Terms"  # within the tab
    assert call("act", op="back")["tab"] == "closed"
    assert look()["title"] == "Offers" and tabs(told) == (["Offers"], 0)
    assert next(e for e in look()["elements"] if e["name"] == "Note")["value"] == "half written"  # nobody reloaded it
    # The page closes its own tab, and pictures go on from the tab that is in front.
    call("act", op="click", selector="#terms")
    before = len([e for e in told if e["event"] == "frame"])
    assert call("act", op="click", selector="#shut")["tab"] == "closed" and look()["title"] == "Offers"
    assert len([e for e in told if e["event"] == "frame"]) > before  # although nothing moves on that page
    assert [e for e in told if e["event"] == "frame"][-1]["url"].rstrip("/") == base


@pytest.mark.browser
def test_tabs_never_leave_the_site_pile_up_or_mix_between_visitors(browser):
    call, told, base = browser
    assert call("act", op="click", selector="#out")["tab"] is None and tabs(told) == (["Offers"], 0)
    call("act", op="click", selector="#many")
    assert 2 <= len(tabs(told)[0]) <= 5
    call("act", op="goto", value=base + "/")
    assert tabs(told) == (["Offers"], 0)  # an address that is typed starts anew
    call("act", op="click", selector="#terms")
    call("new_session", name="ann")
    call("act", op="goto", value=base + "/more")
    assert tabs(told) == (["More"], 0)
    call("use_session", name="")
    assert tabs(told) == (["Offers", "Terms"], 1) and call("agent_observe")["observation"]["title"] == "Terms"


@pytest.mark.browser
def test_a_person_in_control_changes_and_closes_tabs(browser):
    call, told, _ = browser
    call("act", op="click", selector="#terms")
    do = lambda kind, tab: call("user_input", kind=kind, tab=tab)  # noqa: E731
    assert do("tab", 0)["ok"] and tabs(told) == (["Offers", "Terms"], 0)
    assert not do("tab", 7)["ok"] and not do("close_tab", 0)["ok"]  # the first one stays
    assert do("close_tab", 1)["ok"] and tabs(told) == (["Offers"], 0)
    assert call("agent_observe")["observation"]["title"] == "Offers"


def test_somebody_who_joins_later_sees_the_tabs(tmp_path):
    import asyncio
    import json
    lr = LiveRun("r", tmp_path)
    for n in (1, 2):
        lr.publish("tabs", tabs=[{"title": "A", "url": "http://x/"}] * n, active=n - 1)

    async def first():
        out, stream = [], lr.stream(lambda: True)
        async for chunk in stream:
            out.append(json.loads(chunk[6:]))
            if out[-1]["type"] == "tabs":
                await stream.aclose()
                return out
    assert len(asyncio.run(asyncio.wait_for(first(), 5))[-1]["tabs"]) == 2
