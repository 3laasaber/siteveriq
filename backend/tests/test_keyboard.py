"""Pages used without a mouse, in the real browser: faults are seen, and usual designs that work are left alone."""
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from siteveriq.checks_audit import analyze_keyboard
from siteveriq.worker_client import WorkerProcess

from .conftest import _free_port
from .test_audit import OBS

LINKS = "<a href=#a id=a>First</a> <a href=#b id=b>Second</a> <button id=c>Third</button> <a href=#d id=d>Last</a>"
CSS = "<style>body{margin:40px;background:#fff} [onclick],.p{cursor:pointer} .s{position:absolute;left:-999px} .s:focus{left:0}</style>"
PAGES = {
    # nothing to report
    "plain": LINKS,
    "own-frame": "<style>:focus{outline:none} :focus-visible{box-shadow:0 0 0 3px #00f}</style>" + LINKS,
    "slow-frame": "<style>:focus{outline:none} a,button{transition:background 2s} a:focus,button:focus{background:#ff0}</style>" + LINKS,
    "skip-link": "<a class=s href=#main>Skip</a>" + LINKS,
    "dialog": f"{LINKS}<div role=dialog aria-modal=true id=box><button id=x>One</button><button id=y>Two</button></div><a href=#z>Behind</a>"
              "<script>document.addEventListener('keydown', e => { if (e.key == 'Tab') { e.preventDefault(); (document.activeElement == x ? y : x).focus() } })</script>",
    "tabs": "<div role=tablist><button role=tab id=t1>A</button><div role=tab tabindex=-1 class=p id=t2>B</div></div><script>t2.addEventListener('click', () => {})</script>" + LINKS,
    "card": "<div class=p id=card><h2>Lamp</h2><a href=#lamp>Open</a></div><label class=p for=f>Name</label><input id=f><script>card.addEventListener('click', () => {})</script>",
    "escape": f"<div id=box><input id=e aria-label=Editor></div>{LINKS}<script>let held = true; e.addEventListener('keydown', (k) => {{ if (k.key == 'Escape') held = false; if (k.key == 'Tab' && held) k.preventDefault() }})</script>",
    "looks": "<div class=p id=dead>Only looks like a control</div>" + LINKS,
    # A date has a stop for the day, the month, the year and the calendar: that is no trap.
    "dates": "<label>Day <input type=date id=day></label><label>Time <input type=time id=t></label><label>Both <input type=datetime-local id=dt></label>" + LINKS,
    # faults
    "no-frame": "<style>a:focus,button:focus{outline:none}</style>" + LINKS,
    "trap": "<input id=q aria-label=Search><button id=go>Go</button>" + LINKS
            + "<script>go.addEventListener('keydown', e => { if (e.key == 'Tab') { e.preventDefault(); q.focus() } })</script>",
    "stuck": "<input id=q aria-label=Search>" + LINKS + "<script>q.addEventListener('keydown', e => { if (e.key == 'Tab') e.preventDefault() })</script>",
    "mouse": "<div class=p id=buy>Buy now</div><span role=button id=menu>Menu</span>" + LINKS + "<script>buy.addEventListener('click', () => {})</script>",
}


@pytest.fixture(scope="module")
def walk(tmp_path_factory):
    app = FastAPI()
    app.get("/{name}")(lambda name: HTMLResponse(f"<!doctype html><html lang=en><title>{name}</title>{CSS}<h1>{name}</h1>{PAGES.get(name, '')}<p style='height:1500px'>"))
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    w, base = WorkerProcess(), f"http://127.0.0.1:{port}"
    w.call({"cmd": "init", "config": {"origin": base, "host_resolver_rules": "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                                      "artifact_dir": str(tmp_path_factory.mktemp("keys")), "agent": True}}, 30)

    def go(name):
        assert w.call({"cmd": "act", "op": "goto", "value": f"{base}/{name}"}, 30)["ok"]
        got = w.call({"cmd": "keyboard"}, 30)
        assert got["ok"], got
        assert w.call({"cmd": "agent_observe"}, 30)["observation"]["url"] == f"{base}/{name}"  # nothing was opened or pressed
        return {f["kind"]: f for f in analyze_keyboard(got["keyboard"], OBS, 1)}, got["keyboard"]
    yield go
    w.close()
    server.should_exit = True


@pytest.mark.browser
@pytest.mark.parametrize("name", ["plain", "own-frame", "slow-frame", "skip-link", "dialog", "tabs", "card", "escape", "looks", "dates"])
def test_what_works_is_not_reported(walk, name):
    found, raw = walk(name)
    assert found == {}, raw
    assert raw["checked"] >= 1 or name == "escape"  # there the first stop is the editor, and the walk ends in it


@pytest.mark.browser
def test_faults_are_seen(walk):
    found, raw = walk("no-frame")
    assert set(found) == {"a11y_focus_hidden"} and found["a11y_focus_hidden"]["params"] == {"name": "First", "count": 4, "checked": 4}, raw
    found, raw = walk("trap")
    assert set(found) == {"a11y_keyboard_trap"} and found["a11y_keyboard_trap"]["params"]["left"] == 4, raw
    found, raw = walk("stuck")  # and one field that never lets go is a trap
    assert set(found) == {"a11y_keyboard_trap"} and found["a11y_keyboard_trap"]["params"]["left"] == 4, raw
    found, raw = walk("mouse")
    assert set(found) == {"a11y_mouse_only"} and found["a11y_mouse_only"]["params"] == {"name": "Buy now", "count": 2}, raw
