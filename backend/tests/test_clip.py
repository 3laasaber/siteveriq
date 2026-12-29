"""The short recording of one problem: the try that showed it and its repetition, cut out of the recording of the scan."""

import json
import time
from types import SimpleNamespace

import pytest

from siteveriq import live
from siteveriq.api import create_app
from siteveriq.budget import BudgetLimits
from siteveriq.live import LiveRun, clip

from .conftest import tenant_client

TITLE = {"en": {"title": "The total is wrong"}, "ar": {"title": "الإجمالي غير صحيح"}}


class Tape:
    """Writes events with the clock under the test's control."""

    def __init__(self, tmp_path, monkeypatch):
        self.now, self.run = 1000.0, LiveRun("r", tmp_path)
        monkeypatch.setattr(live, "time", SimpleNamespace(time=lambda: self.now, sleep=time.sleep))

    def __call__(self, type_, wait=0.5, **data):
        self.now += wait
        self.run.publish(type_, **data)

    def act(self, kind, label, **more):
        self("action", phase="start", kind=kind, label=label, step=1, **more)
        self("frame", jpeg=label, url="http://x/")

    def suspect(self, status, title="The total is wrong", id="s1"):
        self("suspect", id=id, title=title, status=status, observed="3 instead of 5")

    def find(self, fp="f1", text=TITLE, **more):
        self("finding", fingerprint=fp, severity="high", kind="agent_sum_wrong", text=text, step=1, **more)

    def clip(self, fp="f1"):
        self.run.finish("completed")
        return clip(self.run.path, fp)


@pytest.fixture
def tape(tmp_path, monkeypatch):
    return Tape(tmp_path, monkeypatch)


def did(c):
    return [e["label"] for e in c["events"] if e["type"] == "action"]


def test_the_try_and_its_repetition_without_what_came_before(tape):
    tape.act("goto", "/other")
    tape.act("click", "Unrelated")
    tape.act("goto", "/cart")
    tape.act("type", "Quantity", value="2")
    tape.act("click", "Update")
    tape.suspect("checking")
    tape.act("goto", "/signin", checking=True)
    tape.act("type", "Password", checking=True)
    tape.act("goto", "/cart", checking=True)
    tape.act("type", "Quantity", value="2", checking=True)
    tape.act("click", "Update", checking=True)
    tape.suspect("confirmed")
    tape.find()
    tape.act("goto", "/next")
    c = tape.clip()
    assert did(c) == ["/cart", "Quantity", "Update"] * 2
    assert [e["label"] for e in c["events"] if e["type"] == "action" and e["at"] >= c["again_at"]] == ["/cart", "Quantity", "Update"]
    assert c["events"][-1]["type"] == "finding" and [e["jpeg"] for e in c["events"] if e["type"] == "frame"] == ["/cart", "Quantity", "Update"] * 2


def test_a_problem_that_a_model_confirmed_later_ends_with_its_repetition(tape):
    tape.act("goto", "/a")
    tape.suspect("checking")
    tape.act("goto", "/a", checking=True)
    for i in range(5):
        tape.act("goto", f"/later{i}")
    tape.suspect("confirmed")
    tape.find()
    assert did(tape.clip()) == ["/a", "/a"]


def test_a_fixed_check_shows_the_page_it_ran_on(tape):
    tape.act("visit", "/a")
    tape.act("form_valid", "/form")
    tape.find()
    c = tape.clip()
    assert did(c) == ["/form"] and c["again_at"] is None


def test_a_page_that_was_not_repainted_still_has_a_picture(tape):
    tape.act("goto", "/a")
    tape("action", phase="start", kind="goto", label="/a", step=2)
    tape.find()
    c = tape.clip()
    assert [e["jpeg"] for e in c["events"] if e["type"] == "frame"] == ["/a"]


def test_no_such_problem(tape):
    tape.act("goto", "/a")
    assert tape.clip("nothing") is None


def test_the_last_picture_of_an_action_is_kept(tape):
    tape("frame", jpeg="a", url="")
    tape("frame", wait=0.1, jpeg="b", url="")
    tape("frame", wait=0.05, jpeg="c", url="")
    tape.act("goto", "/next")
    tape.run.finish("completed")
    assert [json.loads(x).get("jpeg") for x in tape.run.path.read_text().splitlines()][:3] == ["a", "c", None]


def test_past_the_limit_pictures_are_kept_only_around_problems(tape, monkeypatch):
    monkeypatch.setattr(live, "RECORDING_LIMIT", 0)
    tape("note", text="first")
    for i in range(100):
        tape.act("goto", f"/{i}")
    tape.find()
    for i in range(100, 200):
        tape.act("goto", f"/{i}")
    c = tape.clip()
    assert did(c) == ["/99"] and c["events"][1]["jpeg"] == "/99"
    events = [json.loads(x) for x in tape.run.path.read_text().splitlines()]
    shown = [e["jpeg"] for e in events if e["type"] == "frame"]
    assert shown[0] != "/0" and shown[-1] == "/99" and len(shown) <= 26
    assert len([e for e in events if e["type"] == "action"]) == 200 and events == sorted(events, key=lambda e: e["at"])
    assert events[-1]["type"] == "end"


def test_only_the_workspace_of_the_scan_gets_the_clip(fixture_settings, tape):
    app = create_app(fixture_settings)
    mine, other = tenant_client(app, "a@example.com"), tenant_client(app, "b@example.com")
    me = mine.get("/api/auth/me").json()
    run_id = app.state.db.create_run(org_id=me["org"]["id"], created_by=app.state.db.user_by_email("a@example.com")["id"], target_url="http://127.0.0.1:1/",
                                     origin="http://127.0.0.1:1", planner="heuristic", limits=BudgetLimits(5, 60, 0.0))
    tape.act("visit", "/a")
    tape.find()
    tape.run.finish("completed")
    folder = fixture_settings.data_dir / "artifacts" / run_id
    folder.mkdir(parents=True)
    (folder / live.RECORDING).write_bytes(tape.run.path.read_bytes())
    assert mine.get(f"/api/runs/{run_id}/clip/f1").json()["events"][0]["label"] == "/a"
    assert mine.get(f"/api/runs/{run_id}/clip/f2").status_code == 404
    assert other.get(f"/api/runs/{run_id}/clip/f1").status_code == 404
