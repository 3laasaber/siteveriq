"""A real scan led by the local model, on a paired computer: ``python -m labs.runner_proof --out DIR [--lab store] [--seconds 600] [--limit-gb 8]``.

Three separate programs: this one holds the server, a lab is the customer's website, and the real command `ironeye-runner`
plays the customer's computer, with its own folder and its own browser. In between the connection is cut for a while. Another
organization tries to see and to steer the scan. A second scan is ended by removing the computer.

With --limit-gb the runner, its browser and the model (a container of Ollama, --ollama NAME) share one memory limit, as on a
small computer (Linux with cgroup v1, as root). DIR/result.json says what was seen. It holds no secret and no page of the lab.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import httpx
import uvicorn

HERE = Path(__file__).parent
GROUP = Path("/sys/fs/cgroup/memory/ironeye-proof")
MB = 1024 * 1024


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def answers(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


class Wire(threading.Thread):
    """The connection between the computer and the server. `cut` breaks it and lets nothing new through."""
    def __init__(self, to: int):
        super().__init__(daemon=True)
        self.to, self.cut, self.open, self.refused = to, False, set(), 0
        self.door = socket.create_server(("127.0.0.1", 0))
        self.port = self.door.getsockname()[1]

    def run(self) -> None:
        while True:
            a, _ = self.door.accept()
            if self.cut:
                self.refused += 1
                a.close()
                continue
            b = socket.create_connection(("127.0.0.1", self.to))
            self.open |= {a, b}
            for x, y in ((a, b), (b, a)):
                threading.Thread(target=self.pump, args=(x, y), daemon=True).start()

    def pump(self, x, y) -> None:
        try:
            while data := x.recv(65536):
                y.sendall(data)
        except OSError:
            pass
        for s in (x, y):
            self.open.discard(s)
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def break_(self) -> None:
        self.cut = True
        for s in list(self.open):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


class Memory(threading.Thread):
    """What the runner with its browser and the model hold, each and together at the same moment. Files that the system only keeps
    because there is room (the page cache) are not counted; a model that is mapped from its file is."""
    def __init__(self, groups: dict[str, Path]):
        super().__init__(daemon=True)
        self.groups, self.done, self.peak = groups, threading.Event(), {k: 0 for k in (*groups, "together")}

    @staticmethod
    def held(group: Path) -> int:
        try:
            stat = dict(x.split() for x in (group / "memory.stat").read_text().splitlines())
            return (int(stat["total_rss"]) + int(stat["total_mapped_file"]) + int(stat.get("total_shmem", 0))) // MB
        except (OSError, KeyError):
            return 0

    def run(self) -> None:
        while not self.done.wait(0.5):
            now = {k: self.held(g) for k, g in self.groups.items()}
            now["together"] = sum(now.values())
            self.peak = {k: max(v, now[k]) for k, v in self.peak.items()}


class Computer:
    """The real program, as a customer starts it."""
    def __init__(self, home: Path, group: Path | None):
        self.env = {**os.environ, "IRONEYE_HOME": str(home), "PYTHONUNBUFFERED": "1", "SITEVERIQ_AGENT_PROVIDER": "ollama"}
        self.env.pop("SITEVERIQ_DATA_DIR", None)
        self.home, self.group, self.proc, self.said = home, group, None, []

    def command(self, *args: str, say: str = "") -> str:
        r = subprocess.run([sys.executable, "-m", "siteveriq.companion", *args], env=self.env, input=say, text=True, capture_output=True, timeout=60)
        if r.returncode:
            raise RuntimeError(r.stderr or r.stdout)
        return r.stdout

    def start(self) -> None:
        def enter() -> None:
            if self.group:
                (self.group / "cgroup.procs").write_text(str(os.getpid()))
        self.proc = subprocess.Popen([sys.executable, "-m", "siteveriq.companion", "run"], env=self.env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     start_new_session=True, preexec_fn=enter)
        threading.Thread(target=lambda: [self.said.append(x.strip()) for x in self.proc.stdout], daemon=True).start()

    def children(self) -> int:
        out = subprocess.run(["ps", "-eo", "pid=,ppid="], capture_output=True, text=True).stdout.split("\n")
        kids: dict[int, list[int]] = {}
        for line in out:
            if len(p := line.split()) == 2:
                kids.setdefault(int(p[1]), []).append(int(p[0]))
        todo, n = [self.proc.pid], 0
        while todo:
            found = kids.get(todo.pop(), [])
            n += len(found)
            todo += found
        return n


def until(what, seconds: float, why: str):
    end = time.time() + seconds
    while time.time() < end:
        if got := what():
            return got
        time.sleep(0.3)
    raise RuntimeError(f"not seen within {seconds:.0f} s: {why}")


def accepted(r: httpx.Response) -> None:
    if r.status_code != 201:
        raise RuntimeError(f"the scan was not accepted: {r.status_code} {r.text[:300]}")


def member(app, base: str, email: str, org: str) -> httpx.Client:
    c = httpx.Client(base_url=base, headers={"X-Requested-With": "siteveriq"}, timeout=30)
    c.post("/api/auth/register", json={"email": email, "password": secrets.token_urlsafe(18), "display_name": org, "org_name": org}).raise_for_status()
    mail = next(m for m in app.state.db.outbox(email) if m["kind"] == "verify")
    c.post("/api/auth/verify-email", json={"token": re.search(r"token=([\w\-%]+)", mail["body"]).group(1)}).raise_for_status()
    return c


def prove(a) -> dict:
    from siteveriq.api import create_app
    from siteveriq.config import load_settings

    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    os.environ["SITEVERIQ_DATA_DIR"] = str(out / "server")
    os.environ.setdefault("SITEVERIQ_AGENT_MODEL", "qwen3-vl:4b-instruct")
    limit = a.limit_gb and int(a.limit_gb * 1024 * MB)
    mine = model = None
    if limit:
        mine, model = GROUP / "runner", GROUP / "model"
        for g in (GROUP, mine, model):
            g.mkdir(exist_ok=True)
        (GROUP / "memory.use_hierarchy").write_text("1") if (GROUP / "memory.use_hierarchy").read_text().strip() == "0" else None
        (GROUP / "memory.limit_in_bytes").write_text(str(limit))
        # Memory belongs to the group that asked for it first: the model has to be loaded anew inside this one.
        httpx.post("http://127.0.0.1:11434/api/generate", json={"model": os.environ["SITEVERIQ_AGENT_MODEL"], "keep_alive": 0}, timeout=60)
        time.sleep(3)
        Path("/proc/sys/vm/drop_caches").write_text("1")
        for pid in subprocess.run(["docker", "top", a.ollama, "-eo", "pid"], capture_output=True, text=True, check=True).stdout.split()[1:]:
            (model / "cgroup.procs").write_text(pid)
    port, shop_port = free_port(), free_port()
    app = create_app(replace(load_settings(), allowed_private_targets=[]))  # the server itself cannot reach the customer's site
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    threading.Thread(target=server.run, daemon=True).start()
    until(lambda: server.started, 20, "the server")
    lab = subprocess.Popen([sys.executable, "-m", "labs.serve", a.lab, "--port", str(shop_port)], stdout=subprocess.DEVNULL)
    base, site = f"http://127.0.0.1:{port}", f"http://127.0.0.1:{shop_port}"
    info = json.loads((HERE / "accounts.json").read_text())[a.lab]
    wire, memory = Wire(port), Memory({"runner_and_browser": mine, "model": model}) if limit else None
    wire.start()
    computer = Computer(out / "computer", mine)
    said: dict = {"lab": a.lab, "model": os.environ["SITEVERIQ_AGENT_MODEL"], "limit_gb": a.limit_gb or None, "cpus": os.cpu_count()}
    try:
        until(lambda: answers(shop_port), 20, "the lab")
        owner, stranger = member(app, base, "owner@proof.example", "Owner"), member(app, base, "other@proof.example", "Other")
        computer.command("pair", f"http://127.0.0.1:{wire.port}", "--name", "Small computer", say=f"y\n{owner.post('/api/devices/codes').json()['code']}\n")
        computer.command("allow", site)
        computer.start()
        if memory:
            memory.start()
        device = until(lambda: next((d for d in owner.get("/api/devices").json()["devices"] if d["online"] and d["info"].get("allow")), None), 60, "the computer")
        said["paired"] = {"modes": device["info"]["modes"], "seen_by_another_organization": len(stranger.get("/api/devices").json()["devices"])}
        ask = {"target_url": site + info["start"], "device": device["id"], "authorization_confirmed": True, "planner": "agent", "mode": "local", "max_steps": a.steps, "max_ai_cost_usd": 0, "goal": info["product"],
               "accounts": [{"role": f"{x['role']} {i + 1}", "username": x["email"], "password": x["password"], "login_url": site + info["sign_in"]} for i, x in enumerate(info["accounts"])]}
        said["another_organization_starts_a_scan_on_it"] = stranger.post("/api/runs", json={**ask, "max_seconds": 120}).status_code

        # ---- one whole scan, with a broken connection in the middle ----
        r = owner.post("/api/runs", json={**ask, "max_seconds": a.seconds})
        accepted(r)
        rid = r.json()["id"]
        run = lambda who=owner, i=rid: who.get(f"/api/runs/{i}").json()  # noqa: E731
        until(lambda: (run().get("usage") or {}).get("ai_calls", 0) >= 3, 400, "three answers of the model")
        tries = {"see it": ("GET", f"/api/runs/{rid}"), "its report": ("GET", f"/api/runs/{rid}/report.json"), "its pdf": ("GET", f"/api/runs/{rid}/report.pdf"), "its recording": ("GET", f"/api/runs/{rid}/recording"),
                 "stop it": ("POST", f"/api/runs/{rid}/cancel"), "take the browser": ("POST", f"/api/runs/{rid}/control"), "remove the computer": ("DELETE", f"/api/devices/{device['id']}")}
        said["another_organization"] = {k: stranger.request(m, p, **({"json": {"action": "pause"}} if m == "POST" else {})).status_code for k, (m, p) in tries.items()}
        before = len(run()["steps"])
        wire.break_()
        time.sleep(a.cut)
        during = len(run()["steps"])
        wire.cut = False
        until(lambda: len(run()["steps"]) > during, 90, "new steps after the connection came back")
        said["connection"] = {"cut_for_s": a.cut, "attempts_meanwhile": wire.refused, "steps_before": before, "steps_during": during, "went_on": True}
        done = until(lambda: (d := run())["status"] not in ("queued", "running") and d, a.seconds + 200, "the end of the scan")
        use, idx = done["usage"], [s["idx"] for s in done["steps"]]
        report = owner.get(f"/api/runs/{rid}/report.json").json()
        shots = [x for x in report["artifacts"] if x["sha256_recorded"]]
        picture = f"/api/runs/{rid}/artifacts/{shots[0]['name']}" if shots and "name" in shots[0] else None
        said["scan"] = {"status": done["status"], "stop_reason": done["stop_reason"], "error": done["error"], "model": (done["agent"] or {}).get("model"), "seconds": round(use.get("elapsed_seconds", 0)),
                        "model_calls": use["ai_calls"], "tokens_in": use["ai_input_tokens"], "tokens_out": use["ai_output_tokens"], "cost_usd": use["ai_cost_usd"], "tests": use.get("tests_run"),
                        "goals": {k: use.get(f"goals_{k}") for k in ("tried", "reached", "refused")}, "steps": len(idx), "steps_twice_or_missing": len(set(range(min(idx), max(idx) + 1)) ^ set(idx)) + len(idx) - len(set(idx)),
                        "findings": len(done["findings"]), "pictures": len(shots), "pictures_intact": sum(x["intact"] for x in shots), "recording": bool(done.get("recording")),
                        "picture_for_owner": picture and owner.get(picture).status_code, "picture_for_another_organization": picture and stranger.get(picture).status_code}

        # ---- a scan that ends because the computer is removed ----
        r = owner.post("/api/runs", json={**ask, "max_seconds": 300})
        accepted(r)
        second = r.json()["id"]
        until(lambda: len(run(i=second)["steps"]) >= 2, 200, "steps of the second scan")
        token, had = json.loads((computer.home / "runner.json").read_text())["token"], computer.children()
        owner.delete(f"/api/devices/{device['id']}").raise_for_status()
        t0 = time.time()
        code = computer.proc.wait(90)
        ended = run(i=second)
        said["removed"] = {"scan": [ended["status"], ended["stop_reason"]], "program_ended_after_s": round(time.time() - t0, 1), "program_exit_code": code, "programs_of_its_browser_before": had,
                           "old_secret": httpx.post(base + "/api/runner/next", json={"protocol": 1, "version": "0", "info": {}}, headers={"Authorization": f"Bearer {token}", "X-Requested-With": "siteveriq"}).status_code}
        said["runner_said"] = [re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1", x) for x in computer.said]
    finally:
        if memory:
            memory.done.set()
            said["peak_mb"] = memory.peak
            said["limit_hit"] = int((GROUP / "memory.failcnt").read_text())
            said["killed_for_memory"] = "oom_kill 0" not in (GROUP / "memory.oom_control").read_text()
        if computer.proc and computer.proc.poll() is None:
            computer.proc.terminate()
        lab.terminate()
        server.should_exit = True
        (out / "result.json").write_text(json.dumps(said, indent=1, ensure_ascii=False))
    return said


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="labs.runner_proof", description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--lab", default="store")
    ap.add_argument("--seconds", type=int, default=600)
    ap.add_argument("--steps", type=int, default=120)
    ap.add_argument("--cut", type=int, default=25, help="seconds without a connection")
    ap.add_argument("--limit-gb", type=float, default=0)
    ap.add_argument("--ollama", default="iye-ollama", help="name of the container of the model, for --limit-gb")
    print(json.dumps(prove(ap.parse_args()), indent=1, ensure_ascii=False))
