"""Uses the finished program like a customer and writes down what happened (docs/local-edition.md, "Proof").

    python local/prove.py --program DIR --out DIR [--offline]

DIR is the extracted folder. The program runs with its own Python and browser. This script runs with another Python that has
Playwright and psutil, and looks at it from outside: through the browser window, the files and the network of the computer.
--offline: also proves that the program cannot reach the internet while all of this happens.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import psutil
from playwright.sync_api import sync_playwright

WINDOWS = os.name == "nt"
HEAD = {"X-Requested-With": "siteveriq"}


def size_mb(folder: Path) -> float:
    return round(sum(f.stat().st_size for f in folder.rglob("*") if f.is_file() and not f.is_symlink()) / 1e6, 1) if folder.exists() else 0.0


def _told(p: psutil.Process) -> str:
    try:
        return f"{' '.join(p.cmdline())[-160:]} ({p.status()}, {round(time.time() - p.create_time())} s old, child of {p.ppid()})"
    except psutil.Error as exc:
        return type(exc).__name__


def sent() -> int | None:
    """Bytes that left through every network card of this computer, the one inside it (loopback) left out. Linux: see local/apart.sh."""
    try:
        rows = Path("/proc/net/dev").read_text().splitlines()[2:]
    except OSError:
        return None
    return sum(int(row.split(":")[1].split()[8]) for row in rows if row.split(":")[0].strip() != "lo")


class Watch(threading.Thread):
    """Memory and processor time of everything that the program started, twice a second."""

    def __init__(self, program: Path):
        super().__init__(daemon=True)
        self.program, self.stop, self.peak, self.browser_peak, self.phase, self.cpu, self.rows = str(program).lower(), threading.Event(), {}, {}, "idle", {}, {}
        self.remotes: set[str] = set()
        self.listening: set[str] = set()

    def mine(self) -> list[psutil.Process]:
        out: dict[int, psutil.Process] = {}
        for p in psutil.process_iter(["exe", "cmdline"]):
            try:
                cmd = p.info["cmdline"] or []
                if self.program in (p.info["exe"] or "").lower() or (len(cmd) > 2 and cmd[1] == "-m" and cmd[2].startswith("siteveriq.local")):
                    out |= {c.pid: c for c in (p, *p.children(recursive=True))}
            except psutil.Error:
                continue
        return list(out.values())

    def run(self) -> None:
        while not self.stop.wait(0.5):
            held, cpu = 0, 0.0
            for p in self.mine():
                try:
                    held += p.memory_info().rss
                    cpu = sum(p.cpu_times()[:2])
                    self.cpu[(p.pid, p.create_time())] = max(cpu, self.cpu.get((p.pid, p.create_time()), 0.0))
                    for c in p.net_connections("inet"):
                        if c.status == psutil.CONN_LISTEN:
                            self.listening.add(c.laddr.ip)
                        elif c.raddr:
                            self.remotes.add(c.raddr.ip)
                except psutil.Error:
                    continue
            self.peak[self.phase] = max(self.peak.get(self.phase, 0), held // 2**20)
            self.rows.setdefault(self.phase, []).append(held // 2**20)

    def told(self) -> dict:
        return {"peak_mb": self.peak, "usual_mb": {k: sorted(v)[len(v) // 2] for k, v in self.rows.items()}, "cpu_seconds": round(sum(self.cpu.values()), 1),
                "listening_on": sorted(self.listening), "connected_to": sorted(self.remotes),
                "note": "Resident memory of all processes added up; memory that the browser's processes share counts more than once."}


class Proof:
    def __init__(self, program: Path, out: Path, offline: bool, python: str = ""):
        self.program, self.out, self.offline = program, out, offline
        out.mkdir(parents=True, exist_ok=True)
        self.data = out / "data of this user"  # a path with spaces, as Windows users have
        shutil.rmtree(self.data, ignore_errors=True)
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV", "SITEVERIQ_", "NODE", "PLAYWRIGHT"))},
                    "IRONEYE_DATA": str(self.data), "IRONEYE_NO_BROWSER": "1", "IRONEYE_QUIET": "1"}
        self.python = Path(python) if python else program / "app" / "python" / ("python.exe" if WINDOWS else "bin/python3")
        if python:  # from a checkout, while developing
            self.env |= {k: os.environ[k] for k in ("PYTHONPATH", "IRONEYE_PAGES") if k in os.environ}
        else:  # no Python, Node.js or browser of this computer may help
            self.env["PATH"] = r"C:\Windows\System32;C:\Windows" if WINDOWS else "/usr/bin:/bin"
        self.ran = bool(python)
        self.expected: set[str] = set()
        self.got: dict = {"system": platform.platform(), "processors": os.cpu_count(), "memory_mb": psutil.virtual_memory().total // 2**20, "offline": offline, "checks": [], "times_s": {}}
        self.watch = Watch(program if not python else Path("nowhere at all"))

    def check(self, name: str, ok: bool, seen: object = None) -> None:
        self.got["checks"].append({"check": name, "ok": bool(ok), **({"seen": seen} if seen is not None else {})})
        print(("ok   " if ok else "FAIL ") + name + (f"   {seen}" if seen is not None else ""), flush=True)

    def icon(self, name: str, *more: str) -> subprocess.CompletedProcess:
        """What a double-click does."""
        do = {"start": "open", "stop": "stop"}[name]
        if self.ran:
            cmd = [str(self.python), "-m", "siteveriq.local", do]
        elif WINDOWS:
            cmd = ["cmd", "/c", str(self.program / f"{name.capitalize()} IronEye.cmd")]
        else:
            cmd = ["sh", str(self.program / "ironeye.sh"), name]
        return subprocess.run([*cmd, *more], env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=180, stdin=subprocess.DEVNULL)

    def module(self, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
        return subprocess.run([str(self.python), *args], env=self.env | ({} if self.ran else {"PYTHONNOUSERSITE": "1"}), capture_output=True, text=True, encoding="utf-8", timeout=120, input=stdin)

    def open(self) -> str:
        began = time.monotonic()
        r = self.icon("start")
        link = re.search(r"http://\S+/open#\S+", r.stdout)
        if not link:
            log = self.data / "ironeye.log"
            raise SystemExit(f"The program did not open:\n{r.stdout}\n{r.stderr}\n{log.read_text(encoding='utf-8', errors='replace')[-3000:] if log.exists() else ''}")
        self.got["times_s"].setdefault("start", []).append(round(time.monotonic() - began, 1))
        return link[0]

    # ---- the steps ----

    def door(self, link: str) -> None:
        base, code = link.split("/open#")
        port = base.rpartition(":")[2]
        here = f"http://127.0.0.1:{port}"
        with httpx.Client(headers=HEAD, trust_env=False) as c:
            self.check("A request under another name is refused", c.get(here + "/", headers={"Host": f"evil.example:{port}"}).status_code == 421)
            self.check("Without signing in nothing is shown", c.get(here + "/api/runs").status_code == 401 and c.get(here + "/api/local").status_code == 401)
            self.check("Nobody can sign up or ask for a code", c.post(here + "/api/auth/register", json={"email": "a@example.com", "password": "long enough 123", "display_name": "A", "org_name": "A"}).status_code == 403
                       and c.post(here + "/api/local/key").status_code == 403)
            self.check("A page of another site cannot change anything", c.post(here + "/api/local/session", json={"code": code}, headers={"Origin": "https://evil.example"}).status_code == 403)

    def used(self, link: str) -> None:
        base, code = link.split("/open#")
        r = httpx.post(f"http://127.0.0.1:{base.rpartition(':')[2]}/api/local/session", json={"code": code}, headers=HEAD, trust_env=False)
        self.check("The link for opening works once", r.status_code == 403)

    def call(self, page, path: str, method: str = "GET", body: dict | None = None):
        self.expected.add(path[1:])  # asked by this script, which looks at the answer itself
        return page.evaluate("""async ([path, method, body]) => { const r = await fetch(path, { method, headers: { "Content-Type": "application/json", "X-Requested-With": "siteveriq" }, body: body && JSON.stringify(body) });
            return { status: r.status, body: r.headers.get("content-type")?.includes("json") ? await r.json() : null } }""", [path, method, body])

    def run_of(self, page) -> str:
        page.wait_for_url(re.compile(r"/runs/[0-9a-f]{32}"), timeout=60_000)
        return page.url.rpartition("/")[2]

    def finished(self, page, run: str, seconds: int = 1300) -> dict:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = self.call(page, f"/api/runs/{run}")["body"]
            if got["status"] not in ("queued", "running"):
                return got
            time.sleep(2)
        raise SystemExit("The scan did not end.")

    def picture(self, page) -> str:
        return page.evaluate("""() => { const c = document.querySelector("[data-testid=stage-canvas]"); const u = c.toDataURL(); let h = 0; for (let i = 0; i < u.length; i += 7) h = (h * 31 + u.charCodeAt(i)) | 0; return h + ":" + u.length }""")

    def steps(self, page, run: str) -> int:
        return len(self.call(page, f"/api/runs/{run}")["body"]["steps"])

    def watched(self, page, run: str) -> None:
        """The live browser: it moves, it stops when told to, it obeys a person, and it goes on by itself."""
        page.get_by_test_id("stage-canvas").wait_for(timeout=60_000)
        seen = set()
        for _ in range(20):
            seen.add(self.picture(page))
            time.sleep(0.4)
        self.check("The live browser moves", len(seen) > 2, f"{len(seen)} different pictures in 8 seconds")
        page.screenshot(path=self.out / "live.png")
        page.get_by_test_id("pause").click()
        page.locator(".banner-paused").wait_for(timeout=30_000)  # the action that was under way ends first
        before = self.steps(page, run)
        time.sleep(4)
        self.check("Pause stops the work", self.steps(page, run) == before, f"{before} steps before and after 4 seconds")
        page.get_by_test_id("take-control").click()
        page.locator(".banner-you").wait_for(timeout=30_000)
        # A link of the menu, which every page of the shop has: the scan can have been paused on any of them, and further down.
        address = page.get_by_test_id("stage-address")
        word, x = ("contact", 402) if "about" in address.inner_text() else ("about", 333)
        at = page.get_by_test_id("stage-canvas").evaluate("""(c, x) => { const b = c.getBoundingClientRect(), s = Math.min(b.width / c.width, b.height / c.height), w = c.width / 1280;
            return [b.x + (b.width - c.width * s) / 2 + x * w * s, b.y + (b.height - c.height * s) / 2 + 46 * w * s] }""", x)
        page.mouse.move(*at)
        page.mouse.wheel(0, -2000)
        time.sleep(1)
        page.mouse.click(*at)
        end = time.monotonic() + 15
        while word not in address.inner_text() and time.monotonic() < end:
            time.sleep(0.3)
        self.check("A person can use the browser of the scan", word in address.inner_text(), address.inner_text())
        page.screenshot(path=self.out / "takeover.png")
        page.get_by_test_id("give-back").click()
        end, now = time.monotonic() + 60, before
        while now <= before + 1 and time.monotonic() < end:
            time.sleep(1)
            now = self.steps(page, run)
        self.check("Given back, the scan goes on by itself", now > before + 1, f"{before} steps, then {now}")

    def report(self, page, run: dict, name: str) -> dict:
        r = self.call(page, f"/api/runs/{run['id']}/report")["body"]
        made = page.evaluate("""async (id) => { const out = {}; for (const lang of ["ar", "en"]) { const r = await fetch(`/api/runs/${id}/report.pdf?lang=${lang}`); const b = new Uint8Array(await r.arrayBuffer());
            let s = ""; for (let i = 0; i < b.length; i += 8192) s += String.fromCharCode(...b.subarray(i, i + 8192)); out[lang] = btoa(s) } return out }""", run["id"])
        import base64
        for lang, text in made.items():
            (self.out / f"{name}-{lang}.pdf").write_bytes(base64.b64decode(text))
        areas = r["areas"]
        states = {}
        for a in areas:
            states[a["state"]] = states.get(a["state"], 0) + 1
        self.check(f"{name}: a report with 16 areas, as PDF in both languages", len(areas) == 16 and all(base64.b64decode(t).startswith(b"%PDF") for t in made.values()), states)
        told = {"status": run["status"], "stop_reason": run["stop_reason"], "steps": len(run["steps"]), "problems": len(run["findings"]), "areas": states,
                "overall": r["overall"]["score"], "seconds": round(run["finished_at"] - run["started_at"], 1),
                "model_calls": run["usage"].get("ai_calls", 0), "cost_usd": run["usage"].get("ai_cost_usd", 0),
                "not_checked": sum(c.get("result") in ("unclear", "not_run") for a in areas for c in a["checks"])}
        self.got.setdefault("scans", {})[name] = told
        return told

    def rest(self, page) -> None:
        cfg = self.call(page, "/api/local")["body"]
        self.check("Data is where the person is told", Path(cfg["folder"]) == self.data.resolve(), None)
        self.check("The browser for scans is in place", cfg["checks"]["browser"])

    def go(self) -> None:
        self.got["program_mb"] = 0 if self.ran else size_mb(self.program)
        if self.offline:
            before = sent()
            self.check("The program cannot reach the internet", self.cut_off())
            if before is not None:
                self.got["sent_by_three_attempts_bytes"] = sent() - before  # the counter works: it sees attempts
        self.before = sent()
        if old := self.watch.mine():
            raise SystemExit(f"IronEye runs already, so nothing could be told apart: {[_told(p) for p in old]}")
        self.watch.start()
        link = self.open()
        self.door(link)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 860})
            bad: list[str] = []
            asked: set[str] = set()
            page.on("pageerror", lambda e: bad.append(str(e)[:200]))
            page.on("console", lambda m: bad.append(m.text[:200]) if m.type == "error" and "Failed to load resource" not in m.text else None)
            page.on("response", lambda r: bad.append(f"{r.status} {r.url}") if r.status >= 400 and r.url.split("//")[1].partition("/")[2] not in self.expected else None)
            page.on("request", lambda r: asked.add(r.url.split("/")[2]) if r.url.startswith("http") else None)
            page.goto(link)
            page.get_by_test_id("local-checks").wait_for(timeout=30_000)
            self.check("The first start opens the page of this computer, signed in", page.url.endswith("/local"))
            self.used(link)
            self.rest(page)
            page.screenshot(path=self.out / "computer-en.png", full_page=True)
            r = self.call(page, "/api/local/model", "PUT", {"on": True, "model": "something-not-here:1b"})
            self.check("A model that is not there is refused with the reason, and scans go on without one", r["status"] == 409 and r["body"]["detail"]["code"] in ("not_running", "model_missing"), r["body"]["detail"]["code"])
            r = self.call(page, "/api/local/sites", "POST", {"url": "http://8.8.8.8/"})
            self.check("A public website cannot be opened for tests that change it", r["status"] == 400)

            self.watch.phase = "scan"
            page.get_by_test_id("try-practice").click()
            first = self.run_of(page)
            self.watched(page, first)
            run = self.finished(page, first)
            self.watch.phase = "idle after a scan"
            told = self.report(page, run, "faulty")
            self.check("The scan of the faulty shop finds problems and ends by itself", run["status"] == "completed" and told["problems"] >= 5, told)
            page.goto(page.url)
            page.get_by_test_id("areas").wait_for(timeout=30_000)
            page.screenshot(path=self.out / "report-en.png", full_page=True)
            self.got["data_mb"] = {"after 1 scan": size_mb(self.data)}

            page.goto(link.split("/open#")[0] + "/local")
            page.get_by_test_id("local-stop").click()
            page.get_by_test_id("local-ended").wait_for(timeout=30_000)
            self.gone("Closed from its page, nothing keeps running")

            link2 = self.open()
            self.check("After a restart it has the same address", link2.split("/open#")[0] == link.split("/open#")[0])
            page.goto(link2)
            page.wait_for_function("() => location.pathname !== '/open'", timeout=30_000)
            page.goto(link2.split("/open#")[0] + "/local")
            page.get_by_test_id("lang-toggle").click()
            page.get_by_test_id("local-checks").wait_for(timeout=30_000)
            self.check("After a restart the first scan is still there", any(r["id"] == first for r in self.call(page, "/api/runs")["body"]["runs"]))
            page.get_by_test_id("practice-repair").click()
            page.wait_for_function("() => fetch('/api/local').then(r => r.json()).then(s => s.practice.fixed)", timeout=30_000)
            page.screenshot(path=self.out / "computer-ar.png", full_page=True)
            self.watch.phase = "scan"
            page.get_by_test_id("try-practice").click()
            second = self.run_of(page)
            run2 = self.finished(page, second)
            self.watch.phase = "idle after a scan"
            told2 = self.report(page, run2, "repaired")
            self.got["compared"] = self.call(page, f"/api/runs/{second}/compare/{first}")["body"]["summary"]
            self.check("The second scan, in Arabic and after the repair, finds fewer problems", run2["status"] == "completed" and told2["problems"] < told["problems"], self.got["compared"])
            page.reload()
            page.get_by_test_id("areas").wait_for(timeout=30_000)
            page.screenshot(path=self.out / "report-ar.png", full_page=True)
            self.got["data_mb"]["after 2 scans"] = size_mb(self.data)

            page.goto(link2.split("/open#")[0] + "/local")
            page.get_by_test_id("try-practice").click()
            third = self.run_of(page)
            page.get_by_test_id("stage-canvas").wait_for(timeout=60_000)
            page.get_by_test_id("stop").click()
            page.get_by_test_id("stop-yes").click()
            self.check("A scan can be cancelled", self.finished(page, third, 60)["status"] == "cancelled")

            shown = json.dumps(page.evaluate("async (id) => (await fetch(`/api/runs/${id}/report.json?redact=true`)).json()", first), ensure_ascii=False, indent=1)
            (self.out / "for-others.json").write_text(shown, encoding="utf-8")
            named = [line.strip()[:200] for line in shown.splitlines() if any(w in line for w in (run["origin"].split("//")[1], "Ceramic Mug", "Full name", "Demo Shop", "/checkout", first))]
            self.check("The copy for others does not name the site, a page or a field, and has the problems", not named and shown.count('"kind"') == told["problems"], named[:3] or None)
            page.goto(f"{link2.split('/open#')[0]}/runs/{first}")
            page.get_by_test_id("delete-run").click()
            page.get_by_test_id("delete-yes").click()
            page.wait_for_url(re.compile(r"/runs$"), timeout=30_000)
            # The two lock files hold nothing, and Windows lets nobody read them while the program runs.
            left = [f for f in self.data.rglob("*") if f.is_file() and f.name != "lock" and not f.name.endswith("-shm") and first.encode() in f.read_bytes()]
            pictures = [f.name for f in (self.data / "data" / "artifacts" / first).rglob("*")]
            self.check("A deleted scan is gone, with its pictures", self.call(page, f"/api/runs/{first}")["status"] == 404 and not (self.data / "data" / "artifacts" / first).exists(),
                       f"pictures still there: {pictures[:5]}" if pictures else f"the line in the activity log that it was deleted is in: {[f.name for f in left]}" if left else None)
            self.check("The page asked nobody but this computer", asked <= {link.split("/")[2]}, sorted(asked))
            self.got["page_errors"] = bad
            self.check("No errors in the page", not bad, bad[:3] or None)

            page.goto(link2.split("/open#")[0] + "/local")
            page.get_by_test_id("wipe").click()
            page.locator("#loc-confirm").fill("DELETE")
            page.get_by_test_id("wipe-now").click()
            page.get_by_test_id("local-ended").wait_for(timeout=30_000)
            self.gone("After “delete everything” nothing keeps running")
            end = time.monotonic() + 20
            while self.data.exists() and time.monotonic() < end:
                time.sleep(0.5)
            self.check("After “delete everything” the folder with the data is gone", not self.data.exists(), [str(f) for f in self.data.rglob("*")][:5] or None)
            browser.close()
        self.icon("start")
        self.icon("stop")
        self.gone("Closed with its icon, nothing keeps running")
        self.watch.stop.set()
        self.got["use"] = self.watch.told()
        self.check("It listened on this computer only", set(self.got["use"]["listening_on"]) <= {"127.0.0.1", "::1"}, self.got["use"]["listening_on"])
        self.check("It had no connection to another computer", all(ip.startswith("127.") or ip in ("::1", "::ffff:127.0.0.1") for ip in self.got["use"]["connected_to"]), self.got["use"]["connected_to"])
        if self.offline and self.before is not None:
            left = sent() - self.before
            self.got["sent_while_used_bytes"] = left
            self.check("While it was used, nothing was sent or looked up outside this computer", left == 0 and self.got["sent_by_three_attempts_bytes"] > 0,
                       f"{left} bytes; three attempts on purpose had sent {self.got['sent_by_three_attempts_bytes']}")
        if not self.ran:
            self.uninstall()

    def gone(self, name: str) -> None:
        end = time.monotonic() + 30
        while (left := self.watch.mine()) and time.monotonic() < end:
            time.sleep(0.5)
        self.check(name, not left, [_told(p) for p in left] or None)

    def cut_off(self) -> bool:
        """Asked of the program's own Python, because a firewall rule is about a program."""
        code = ("import socket\nfor h, p in (('1.1.1.1', 443), ('140.82.121.3', 443), ('8.8.8.8', 53)):\n    try:\n        socket.create_connection((h, p), 4).close()\n        print('reached', h)\n"
                "    except OSError as e:\n        print('no', h, e.__class__.__name__)")
        said = self.module("-c", code).stdout
        self.got["cut_off"] = said.split("\n")
        return "no" in said and "reached" not in said

    def uninstall(self) -> None:
        """The program goes, the data stays unless the person says otherwise."""
        self.icon("start")
        kept = (self.data / "data" / "siteveriq.sqlite3").exists()
        if WINDOWS:
            subprocess.run(["cmd", "/c", str(self.program / "Uninstall IronEye.cmd"), "/keep"], env=self.env, timeout=120, stdin=subprocess.DEVNULL, cwd=self.out)
        else:
            subprocess.run(["sh", str(self.program / "ironeye.sh"), "uninstall", "--keep"], env=self.env, timeout=120, stdin=subprocess.DEVNULL, cwd=self.out)
        end = time.monotonic() + 60
        while self.program.exists() and time.monotonic() < end:
            time.sleep(0.5)
        self.check("Uninstalled, the program's folder is gone and the data is kept", not self.program.exists() and kept and (self.data / "data" / "siteveriq.sqlite3").exists())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--program", type=Path, default=Path("."))
    ap.add_argument("--python", default="", help="use this Python and the checkout instead of a finished folder")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = Proof(a.program.resolve(), a.out.resolve(), a.offline, a.python)
    manifest = p.program / "app" / "manifest.json"
    if manifest.exists():
        p.got["build"] = {k: v for k, v in json.loads(manifest.read_text(encoding="utf-8")).items() if k != "files"}
        p.got["manifest_sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
    began, error = time.monotonic(), None
    try:
        p.go()
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - written down, and the exit code says it
        error = f"{type(exc).__name__}: {exc}"[:3000]
        print(error)
    p.got |= {"seconds": round(time.monotonic() - began), "error": error, "passed": error is None and all(c["ok"] for c in p.got["checks"])}
    (p.out / "proof.json").write_text(json.dumps(p.got, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{sum(c['ok'] for c in p.got['checks'])} of {len(p.got['checks'])} checks")
    return 0 if p.got["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
