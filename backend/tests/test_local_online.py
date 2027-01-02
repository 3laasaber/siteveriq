"""The optional online list, seen from the customer's computer: off by default, little is sent, and nothing there can disturb anything here.

tests/test_online_database.py runs the other side: the real database, its sign-in and its web interface."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from siteveriq.budget import BudgetLimits
from siteveriq.local.online import WAITING, Online, Trouble, privileged, read_line

from .test_local import me, pages, started  # noqa: F401

KEY = "sb_publishable_test"


class Cloud(ThreadingHTTPServer):
    """Answers like the database, or like a cloud in trouble."""

    def __init__(self):
        self.calls, self.fail, self.daemon_threads = [], None, True

        class H(BaseHTTPRequestHandler):
            def do_POST(h):
                body = json.loads(h.rfile.read(int(h.headers["content-length"])))
                name = h.path.rsplit("/", 1)[-1]
                self.calls.append((name, body, dict(h.headers)))
                status, out = self.fail or (200, {"token": "t" * 64} if name == "pair" else {"received": 1, "order": "delete everything"})
                data = json.dumps(out).encode()
                h.send_response(status)
                if status == 302:
                    h.send_header("Location", "http://127.0.0.1:1/")
                h.send_header("Content-Length", str(len(data)))
                h.end_headers()
                h.wfile.write(data)

            def log_message(h, *a):
                pass
        super().__init__(("127.0.0.1", 0), H)
        self.line = f"http://127.0.0.1:{self.server_port} {KEY} AB12-CD34-EF56"
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def named(self, name):
        return [b for n, b, _ in self.calls if n == name]


@pytest.fixture
def cloud():
    c = Cloud()
    yield c
    c.shutdown()
    c.server_close()


@pytest.fixture
def online(tmp_path, cloud):
    clock = [time.time()]
    o = Online(tmp_path / "online.json", lambda id_: ("shop.example", ({"id": id_, "finished_at": clock[0]}, {"score": 70, "coverage": 80, "areas": [1, 2]}, [{"severity": "critical"}, {"severity": "low", "standing": "fixed"}])),
               now=lambda: clock[0])
    o.clock, o.soon_ = clock, o.soon
    o.soon = lambda: None  # the tests send by hand
    return o


def test_off_until_someone_joins_and_then_only_chosen_sites(online, cloud):
    online.scanned("a")
    assert online.send() == "" and cloud.calls == [] and not online.file.exists()
    online.join(cloud.line, "My computer", {"other.example": "Other"})
    online.scanned("a")
    assert online.d["waiting"] == [] and len(cloud.calls) == 1
    online.choose({"shop.example": "Shop"})
    online.scanned("a")
    online.scanned("a")
    online.scanned("b")
    assert online.send() == "" and [len(b["items"]) for b in cloud.named("send")] == [2]  # one call, and the same scan once
    assert set(cloud.named("send")[0]["items"][0]) == {"id", "site", "scanned_at", "score", "checked", "measured", "high", "medium", "low"}
    assert "shop.example" not in json.dumps(cloud.calls) and cloud.named("send")[0]["items"][0]["high"] == 1 and cloud.named("send")[0]["items"][0]["low"] == 0
    assert online.file.stat().st_mode & 0o077 == 0 or __import__("os").name == "nt"


@pytest.mark.parametrize("answer, why", [((402, {"message": "exceeded"}), "quota"), ((429, {}), "busy"), ((429, {"message": "too_many_today"}), "quota"), ((503, {}), "away"), ((302, {}), "away"), ((200, "<html>"), "")])
def test_trouble_there_changes_nothing_here_and_is_not_asked_again_and_again(online, cloud, answer, why):
    online.join(cloud.line, "", {"shop.example": "Shop"})
    online.scanned("a")
    cloud.fail = answer
    assert online.send() == why
    if not why:
        return
    assert len(online.d["waiting"]) == 1 and online.on
    waits = []
    for _ in range(4):
        before = len(cloud.calls)
        online.soon_()
        time.sleep(0.05)
        assert len(cloud.calls) == before, "it asked again before its time"
        waits.append(round((online.d["not_before"] - online.clock[0]) / 3600))
        online.clock[0] = online.d["not_before"] + 1
        online.send()
    assert waits == [1, 6, 24, 24]
    again = Online(online.file, online.about, now=online.now)  # started again: what waits is still there
    cloud.fail = None
    assert again.send() == "" and again.d["waiting"] == [] and again.d["failed"] == 0


def test_removed_there_it_forgets_its_key_here(online, cloud):
    online.join(cloud.line, "", {"shop.example": "Shop"})
    online.scanned("a")
    cloud.fail = (403, {"message": "removed"})
    assert online.send() == "removed" and not online.on and online.state()["why"] == "removed" and "tttt" not in online.file.read_text()


def test_every_call_has_a_higher_number_also_from_an_older_copy(online, cloud):
    online.join(cloud.line, "", {"shop.example": "Shop"})
    old = online.file.read_text()
    for n in "ab":
        online.scanned(n)
        online.send()
    online.file.write_text(old)
    online.clock[0] += 1
    again = Online(online.file, online.about, now=online.now)
    again.soon = lambda: None
    again.scanned("c")
    again.send()
    seqs = [b["seq"] for b in cloud.named("send")]
    assert seqs == sorted(set(seqs)) and len(seqs) == 3


def test_what_waits_has_an_end(online, cloud):
    online.join(cloud.line, "", {"shop.example": "Shop"})
    online.d["waiting"] = [{"id": str(n), "site": "Shop"} for n in range(WAITING)]
    online.scanned("a")
    assert len(online.d["waiting"]) == WAITING and online.state()["lost"] == 1
    assert online.send() == "" and len(cloud.named("send")) == WAITING / 50


@pytest.mark.parametrize("line, why", [
    ("https://x.supabase.co sb_secret_abc AB12-CD34-EF56", "private_key"),
    ("https://x.supabase.co eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.x AB12-CD34-EF56", "private_key"),
    (f"http://x.example {KEY} AB12-CD34-EF56", "not_https"), (f"https://x.example/path {KEY} AB12-CD34-EF56", "bad_line"),
    (f"https://a:b@x.example {KEY} AB12-CD34-EF56", "bad_line"), (f"https://x.example {KEY} AB12", "bad_line"), ("", "bad_line")])
def test_a_wrong_line_is_refused_before_anything_is_sent(line, why):
    with pytest.raises(Trouble) as exc:
        read_line(line)
    assert exc.value.code == why


def test_a_public_key_is_accepted():
    assert not privileged(KEY) and not privileged("eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoiYW5vbiJ9.x")


def test_in_the_program(me, cloud):  # noqa: F811
    c = me
    assert c.get("/api/local/online").json()["on"] is False
    join = {"line": cloud.line, "name": "Desk", "sites": {"shop.example": "Shop"}, "agreed": False}
    assert c.post("/api/local/online/look", json={"line": cloud.line}).json()["server"].startswith("127.0.0.1:") and cloud.calls == []
    assert c.post("/api/local/online", json=join).status_code == 400 and cloud.calls == []
    assert c.post("/api/local/online", json=join | {"agreed": True, "sites": {"a": "x", "b": "x "}}).json()["detail"]["code"] == "names"
    cloud.fail = (403, {"message": "bad_code"})
    assert c.post("/api/local/online", json=join | {"agreed": True}).json()["detail"]["code"] == "bad_code"
    cloud.fail = None
    got = c.post("/api/local/online", json=join | {"agreed": True})
    assert got.status_code == 200 and got.json()["on"] and "token" not in got.text and "tttt" not in got.text
    db = c.app_.state.db
    run = db.create_run(org_id=c.home.org, created_by=c.home.user, target_url="http://shop.example/", origin="http://shop.example", planner="agent", limits=BudgetLimits(5, 30, 0))
    db.update_run(run, status="completed", stop_reason="done", started_at=time.time() - 9, finished_at=time.time())
    c.app_.state.local_parts["runner"].on_finish(run)
    end = time.time() + 5
    while not cloud.named("send") and time.time() < end:
        time.sleep(0.05)
    now = c.get("/api/local/online").json()
    assert cloud.named("send")[0]["items"] == [now["example"]] and now["example"]["site"] == "Shop" and now["example"]["score"] is None  # too little was checked
    assert now["known"] == ["shop.example"]
    assert c.delete("/api/local/online?erase=true").json()["on"] is False and cloud.named("leave") == [{"token": "t" * 64, "erase": True}]
    c.post("/api/local/online", json=join | {"agreed": True})
    assert c.post("/api/local/wipe", json={"confirm": "DELETE"}).status_code == 200 and len(cloud.named("leave")) == 2
