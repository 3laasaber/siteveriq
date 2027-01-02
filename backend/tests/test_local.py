"""The edition on the customer's own computer, without its window: who gets in, what may be tested, what is kept and what is deleted.

local/prove.py uses the finished program from end to end (CI job "local").
"""

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from siteveriq.budget import BudgetLimits
from siteveriq.local import __main__ as program
from siteveriq.local import edition
from siteveriq.local.home import Home, free_port
from siteveriq.local.pages import Pages
from siteveriq.local.practice import Practice
from siteveriq.redact import redacted

HEAD = {"X-Requested-With": "siteveriq"}
BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def pages(tmp_path):
    folder = tmp_path / "pages"
    (folder / "runs").mkdir(parents=True)
    (folder / "index.html").write_text("<html><script>1</script><script src='/a.js'></script></html>")
    (folder / "404.html").write_text("<html>nothing here</html>")
    (folder / "runs" / "iye-any-id.html").write_text('<html><script>["iye-any-id"]</script></html>')
    return folder


@pytest.fixture
def started(tmp_path, pages, monkeypatch):
    """The program in this process, signed in by its launcher."""
    for k, v in {"IRONEYE_DATA": str(tmp_path / "home"), "IRONEYE_PAGES": str(pages)}.items():
        monkeypatch.setenv(k, v)
    before = dict(os.environ)
    home, ended = Home(), []
    app = program.build(home, practice := Practice(free_port(0)), "launcher-secret", ended.append)
    client = TestClient(edition.OnlyHere(app, home.port), base_url=f"http://{edition.HOST}:{home.port}", headers=HEAD)
    client.app_, client.home, client.ended, client.practice = app, home, ended, practice
    yield client
    practice.stop()
    app.state.caretaker.stop.set()
    app.state.db.close()
    os.environ.clear()
    os.environ.update(before)


def key(c) -> str:
    return c.post("/api/local/key", headers={edition.LAUNCHER: "launcher-secret"}).json()["code"]


def sign_in(c):
    r = c.post("/api/local/session", json={"code": key(c)})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def me(started):
    return sign_in(started)


# ---- who gets in ----

def test_only_this_computers_names_are_answered(started):
    for host in ("evil.example", f"evil.example:{started.home.port}", f"{edition.HOST}:1", ""):
        assert started.get("/", headers={"Host": host}).status_code == 421
    for host in edition.names(started.home.port):
        assert started.get("/api/health", headers={"Host": host}).json()["local"] is True


def test_the_code_of_the_launcher_signs_in_once(started):
    assert started.get("/api/runs").status_code == 401
    assert started.post("/api/local/key").status_code == 403
    assert started.post("/api/local/key", headers={edition.LAUNCHER: "guess"}).status_code == 403
    code = key(started)
    assert started.post("/api/local/session", json={"code": code}).json()["org"]["role"] == "owner"
    assert started.get("/api/runs").status_code == 200
    again = started.post("/api/local/session", json={"code": code})
    assert again.status_code == 403 and again.json()["detail"]["code"] == "code_used"


def test_an_old_code_does_not_sign_in(started, monkeypatch):
    code = key(started)
    now = time.monotonic()
    monkeypatch.setattr(edition.time, "monotonic", lambda: now + edition.CODE_S + 1)
    assert started.post("/api/local/session", json={"code": code}).status_code == 403


def test_another_site_cannot_change_anything(me):
    for path in ("/api/local/stop", "/api/local/seen"):
        assert me.post(path, headers={"Origin": "https://evil.example"}).status_code == 403
    me.headers.pop("X-Requested-With")
    assert me.post("/api/local/stop").status_code == 403
    assert me.ended == []


def test_nobody_signs_up_and_the_account_has_no_known_password(started):
    r = started.post("/api/auth/register", json={"email": "a@example.com", "password": "long enough 123", "display_name": "A", "org_name": "A"})
    assert r.status_code == 403
    assert started.app_.state.db._exec("SELECT COUNT(*) FROM users").fetchone()[0] == 1


def test_keys_of_other_programs_are_not_taken_over(tmp_path, monkeypatch):
    before = dict(os.environ)
    try:
        os.environ |= {"ANTHROPIC_API_KEY": "sk-not-ours", "SITEVERIQ_AI_PROVIDER": "anthropic", "SITEVERIQ_ALLOWED_PRIVATE_TARGETS": "10.0.0.1:80"}
        s = program.own_settings(Home(tmp_path / "h"))
        assert s.local and not s.allowed_private_targets and "ANTHROPIC_API_KEY" not in os.environ and s.agent.provider != "anthropic"
    finally:
        os.environ.clear()
        os.environ.update(before)


# ---- pages ----

def test_pages_get_a_number_for_their_scripts_and_the_id_of_the_address(started):
    r = started.get("/")
    nonce = r.headers["content-security-policy"].split("'nonce-")[1].split("'")[0]
    assert r.text.count(f'nonce="{nonce}"') == 2 and started.get("/").headers["content-security-policy"] != r.headers["content-security-policy"]
    assert '["0123abcd"]' in started.get("/runs/0123abcd").text
    assert started.get("/nothing").status_code == 404 and started.get("/api/nothing").headers["content-type"].startswith("application/json")


def test_an_address_cannot_leave_the_folder_or_write_into_the_page(pages):
    p = Pages(pages)
    assert p.find("/../home/choices.json") is None and p.find("/runs/..%2f..%2fx") is None and p.find('/runs/"><script>') is None


# ---- what may be tested ----

def test_only_private_addresses_open_for_tests(me):
    allow = me.app_.state.runner.settings.allowed_private_targets
    for url, code in (("http://8.8.8.8/", "not_private"), ("ftp://127.0.0.1/", "not_private"), (f"http://127.0.0.1:{me.home.port}/", "own_address")):
        r = me.post("/api/local/sites", json={"url": url})
        assert r.status_code == 400 and r.json()["detail"]["code"] == code, url
    assert allow == []
    assert me.post("/api/local/sites", json={"url": "http://127.0.0.1:3000/shop"}).json()["sites"] == ["127.0.0.1:3000"]
    assert allow == ["127.0.0.1:3000"] and 3000 in me.app_.state.runner.settings.allowed_ports
    assert me.request("DELETE", "/api/local/sites", json={"url": "127.0.0.1:3000"}).json()["sites"] == [] and allow == []


def test_the_practice_shop_starts_repairs_and_ends(me):
    r = me.put("/api/local/practice", json={"on": True})
    assert r.status_code == 200, r.text
    assert me.get("/api/local").json()["practice"] | {"url": ""} == {"on": True, "url": "", "running": True, "fixed": False}
    assert me.app_.state.runner.settings.allowed_private_targets == [me.practice.address]
    assert me.put("/api/local/practice/repaired", json={"on": True}).json() == {"fixed": True}
    shop = me.practice.proc
    me.put("/api/local/practice", json={"on": False})
    assert shop.poll() is not None and me.app_.state.runner.settings.allowed_private_targets == []


def test_the_practice_shop_ends_when_the_program_is_gone():
    shop = Practice(free_port(0))
    assert shop.start()
    shop.proc.stdin.close()  # what the system does when the program ends, in every way
    shop.proc.wait(10)


# ---- the optional model ----

class Ollama(BaseHTTPRequestHandler):
    loaded: list = []

    def do_GET(self):
        names = ["small:1b", "big:latest"] if self.path == "/api/tags" else self.loaded
        body = json.dumps({"models": [{"name": n} for n in names]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def ollama(me):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Ollama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    door = me.app_.state.local_model
    from dataclasses import replace
    door.settings.change(agent=replace(door.settings.agent, url=f"http://127.0.0.1:{server.server_port}"))
    yield door
    Ollama.loaded = []
    server.shutdown()


def test_the_model_is_off_until_it_fits(me, ollama, monkeypatch):
    def turn_on(name="small:1b"):
        r = me.put("/api/local/model", json={"on": True, "model": name})
        return r.json()["detail"]["code"] if r.status_code == 409 else r.status_code

    assert ollama.settings.agent.provider == "none"
    monkeypatch.setattr(ollama.machine, "_memory", lambda: (8000, 3000))
    assert turn_on() == "low_memory" and turn_on("absent:1b") == "model_missing" and turn_on("gpt-oss:120b-cloud") == "not_local"
    assert ollama.settings.agent.provider == "none" and me.home.model == ""
    Ollama.loaded = ["small:1b"]  # it is in memory already, so only the scan needs room
    assert turn_on() == 200 and ollama.settings.agent.provider == "ollama"
    Ollama.loaded = []
    got = me.get("/api/local").json()["model"]
    assert got["on"] and got["reason"] == "low_memory" and got["free_mb"] == 3000
    config = me.get("/api/config").json()["agent"]["modes"]
    assert {m["id"]: m["available"] for m in config}["none"] is True and any(m["reason"] == "low_memory" for m in config)
    assert me.put("/api/local/model", json={"on": False}).status_code == 200 and ollama.settings.agent.provider == "none"


# ---- what is kept and what is deleted ----

def a_scan(c, **more) -> str:
    db = c.app_.state.db
    run = db.create_run(org_id=c.home.org, created_by=c.home.user, target_url="http://127.0.0.1:3000/", origin="http://127.0.0.1:3000", planner="heuristic", limits=BudgetLimits(5, 30, 0))
    db.update_run(run, status=more.get("status", "completed"), finished_at=time.time() - more.get("age", 0))
    folder = c.app_.state.runner.settings.data_dir / "artifacts" / run
    folder.mkdir(parents=True)
    (folder / "one.png").write_bytes(b"picture")
    return run


def test_deleting_a_scan_takes_its_pictures_and_leaves_one_line(me):
    gone, stays = a_scan(me), a_scan(me)
    art = me.app_.state.runner.settings.data_dir / "artifacts"
    assert me.delete(f"/api/runs/{gone}").status_code == 200
    assert me.get(f"/api/runs/{gone}").status_code == 404 and not (art / gone).exists()
    assert me.get(f"/api/runs/{stays}").status_code == 200 and (art / stays).exists()
    assert any(e["action"] == "scan.deleted" for e in me.get("/api/audit").json()["events"])
    busy = a_scan(me, status="running")
    assert me.delete(f"/api/runs/{busy}").status_code == 409


def test_old_pictures_go_at_once_when_the_days_are_shortened(me):
    old, new = a_scan(me, age=10 * 86400), a_scan(me)
    art = me.app_.state.runner.settings.data_dir / "artifacts"
    assert me.put("/api/local/days", json={"days": 7}).json()["forgotten"] == 1
    assert not (art / old / "one.png").exists() and (art / new / "one.png").exists()
    assert me.get(f"/api/runs/{old}").status_code == 200 and Home(me.home.path).days == 7


def test_deleting_everything_needs_the_word(me):
    assert me.post("/api/local/wipe", json={"confirm": "yes"}).status_code == 400 and me.ended == []
    assert me.post("/api/local/wipe", json={"confirm": "DELETE"}).status_code == 200 and me.ended == [True]


def test_choices_survive_and_damage_does_not(tmp_path):
    Home(tmp_path / "h").save(days=3, allow=["127.0.0.1:1"])
    assert Home(tmp_path / "h").days == 3
    (tmp_path / "h" / "choices.json").write_text('{"days": "many", "allow": [1, "127.0.0.1:2"], "other": 1}')
    h = Home(tmp_path / "h")
    assert h.days == 30 and h.allow == ["127.0.0.1:2"]
    if os.name != "nt":
        assert (tmp_path / "h").stat().st_mode & 0o77 == 0


def test_a_new_version_keeps_a_copy_of_the_database_first(started):
    home = started.home
    home.save(version="0.0.1")
    program.keep_a_copy(home)
    copies = list((home.path / "before-updates").glob("*-0.0.1.sqlite3"))
    assert len(copies) == 1
    home.save(version=program.__version__)
    program.keep_a_copy(home)
    assert len(list((home.path / "before-updates").iterdir())) == 1


def test_the_copy_for_others_holds_only_our_own_words():
    private = {"msg": "agent_letters", "params": {"field": "Ana's secret field", "entered": "Ana"}, "url": "https://shop-of-ana.example/ana", "detail": "Dear Ana",
               "evidence": {"found": {"at": 1}, "quote": "Ana"}, "fingerprint": "f1", "kind": "agent_letters", "severity": "high", "title": "Ana", "occurrences": 2}
    report = {"run": {"origin": "https://shop-of-ana.example", "status": "completed", "started_at": 1.0, "finished_at": 9.0, "error": "Ana", "usage": {"steps": 3, "ana": 1}},
              "organization": {"name": "Ana"}, "steps": [{"url": "/ana"}], "a later field": "Ana", "findings": [private],
              "areas": {"overall": {"score": 50}, "site": {"says": "Ana"}, "plan": [{"ana": 1}],
                        "areas": [{"id": "workflows", "state": "measured", "numbers": [{"name": "Ana"}], "findings": ["f1"], "checks": [{"id": "forms", "result": "failed", "findings": ["f1"], "value": "Ana"}]}],
                        "tried": {"rows": [{"group": "forms", "total": 1, "results": {"problem": 1}}], "items": [{"name": "Ana"}]}}}
    got = redacted(report)
    assert "ana" not in json.dumps(got).lower()
    assert got["overall"]["score"] == 50 and got["run"]["seconds"] == 8 and got["areas"][0]["checks"][0]["problems"] == [1]
    assert got["problems"][0]["en"]["title"] == "The form fails with Arabic or accented letters" and got["problems"][0]["ar"]["fix"]


def test_every_kind_of_problem_has_a_title_for_others():
    from siteveriq.messages import MESSAGES
    for msg in MESSAGES:
        got = redacted({"findings": [{"fingerprint": "f", "kind": msg.split(".")[0], "msg": msg, "params": {"path": "/ana", "name": "ana"}}]})["problems"][0]
        assert got["en"]["title"] and "/ana" not in json.dumps(got), msg


# ---- as a program ----

def run(env, *do):
    return subprocess.run([sys.executable, "-m", "siteveriq.local", *do], cwd=BACKEND, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120, stdin=subprocess.DEVNULL)


def test_start_twice_stop_start_again_and_forget(tmp_path, pages):
    home = tmp_path / "my data"
    env = {**os.environ, "PYTHONPATH": str(BACKEND), "IRONEYE_DATA": str(home), "IRONEYE_PAGES": str(pages), "IRONEYE_NO_BROWSER": "1", "IRONEYE_QUIET": "1"}
    first = run(env)
    try:
        assert first.returncode == 0, first.stdout + first.stderr + (home / "ironeye.log").read_text()
        pid = json.loads((home / "running.json").read_text())["pid"]
        assert run(env).returncode == 0 and json.loads((home / "running.json").read_text())["pid"] == pid  # the same program, opened again
        assert run(env, "status").returncode == 0
        run(env, "stop")
        assert not (home / "running.json").exists() and run(env, "status").returncode == 3 and (home / "data" / "siteveriq.sqlite3").exists()
        assert run(env).stdout.split("/open#")[0].rpartition("http")[2] == first.stdout.split("/open#")[0].rpartition("http")[2]
        assert run(env, "forget").returncode != 0 and home.exists()  # without the word nothing is deleted
    finally:
        last = run(env, "forget", "--yes")
    assert last.returncode == 0 and not home.exists(), last.stdout
