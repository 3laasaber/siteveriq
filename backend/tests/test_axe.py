"""axe-core on scanned pages: real violations, in both languages, untouched by the page's own scripts and rules."""
import json
import re
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from siteveriq import checks_audit
from siteveriq.a11y_rules import OWN, RULES
from siteveriq.agent.runner import _grouped
from siteveriq.messages import localized
from siteveriq.worker_client import WorkerProcess

from .conftest import _free_port
from .test_audit import CLEAN, OBS

GOOD = ("<!doctype html><html lang=en><title>Good</title><meta name=viewport content='width=device-width'><meta name=description content=x>"
        "<main><h1>Good</h1><ul><li>One</li></ul><button>Buy</button></main>")
BAD = GOOD.replace("<ul><li>One</li></ul>", "<ul id=menu><div>One</div></ul><iframe id=map src='/good'></iframe><div role=buton id=typo>x</div>"
                   "<div aria-hidden=true><button id=ghost>Hidden</button></div><img src='data:image/gif;base64,R0lGODlhAQABAAAAACw=' id=pic>").replace(
    "</main>", "</main><script nonce=ok>window.axe = {run: () => { throw 'mine' }}</script>")


@pytest.fixture(scope="module")
def look(tmp_path_factory):
    app = FastAPI()
    strict = {"Content-Security-Policy": "default-src 'self'; img-src data:; script-src 'nonce-ok'"}
    app.get("/good")(lambda: HTMLResponse(GOOD, headers=strict))
    app.get("/bad")(lambda: HTMLResponse(BAD, headers=strict))
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    w, base = WorkerProcess(), f"http://127.0.0.1:{port}"
    w.call({"cmd": "init", "config": {"origin": base, "host_resolver_rules": "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                                      "artifact_dir": str(tmp_path_factory.mktemp("axe")), "agent": True}}, 30)

    def go(path):
        assert w.call({"cmd": "act", "op": "goto", "value": base + path}, 30)["ok"]
        return w.call({"cmd": "audit"}, 30)["audit"]["axe"], w.call({"cmd": "agent_observe"}, 30)
    yield go
    w.close()
    server.should_exit = True


@pytest.mark.browser
def test_real_violations_are_found_and_a_good_page_has_none(look):
    good, _ = look("/good")
    assert good["violations"] == [], good
    bad, seen = look("/bad")  # its rules forbid added scripts, and it has a thing of its own called `axe`
    assert {"list", "frame-title", "aria-roles", "aria-hidden-focus", "image-alt"} <= {v["rule"] for v in bad["violations"]}, bad
    found = {f["params"]["rule"]: f for f in checks_audit.analyze_audit(CLEAN | {"axe": bad}, OBS, 1)}
    assert "image-alt" not in found and found["frame-title"]["evidence"]["selector"] == "#map"  # pictures: our own check says it
    assert not seen["observation"]["signals"].get("console_errors")


def test_every_rule_that_can_be_reported_has_words_in_both_languages():
    source = (Path(checks_audit.__file__).parent / "worker" / "axe.min.js").read_text(encoding="utf-8")
    ids = {i for i in re.findall(r'\{id:"([a-z-]+)",(?:impact|selector|matches|excludeHidden|enabled|reviewOnFail|tags)', source)}
    assert not set(RULES) & set(OWN) and (set(RULES) | set(OWN)) <= ids
    for rule, (wcag, en, ar) in RULES.items():
        assert re.fullmatch(r"\d\.\d\.\d+", wcag) and en and re.search("[؀-ۿ]", ar), rule


def test_one_finding_for_a_rule_however_many_pages_break_it():
    v = {"rule": "list", "impact": "serious", "count": 3, "nodes": [{"selector": "#a", "html": "<ul>", "why": "Fix"}, {"selector": "#b", "html": "<ul>", "why": "Fix"}]}
    axe = {"version": "4", "violations": [v, v | {"rule": "color-contrast"}, v | {"rule": "new-rule"}]}
    pages = [checks_audit.analyze_audit(CLEAN | {"axe": axe}, OBS | {"url": f"https://shop.example/{i}"}, i) for i in (1, 2)]
    assert [len(p) for p in pages] == [1, 1] and pages[0][0]["fingerprint"] == pages[1][0]["fingerprint"] == _grouped(pages[1])[0]["fingerprint"]
    text = localized(json.loads(json.dumps(pages[0][0])))
    assert text["en"]["title"] == RULES["list"][1] and text["ar"]["title"] == RULES["list"][2] and "#a" in text["ar"]["detail"]
    assert checks_audit.analyze_audit(CLEAN | {"axe": {"error": "x"}}, OBS, 1) == []
