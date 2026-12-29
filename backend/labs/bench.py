"""Measure the autonomous scan on the labs: ``python -m labs.bench store lms --out /tmp/bench --seconds 1800``.

For each lab and state (faulty and repaired) it starts a fresh server, runs one real scan with the configured model
(SITEVERIQ_AGENT_*), then scores it. The scan gets only what a customer would give: the address, one neutral sentence
and the test accounts. Results: ``<out>/<lab>-<state>.json`` and ``<out>/summary.json``.

Scoring is by keyword (see labs/__init__.py) and therefore approximate: every finding that matches nothing is listed as
`unmatched`, to be judged by a person before it is called a false alarm. In the repaired state there is nothing to
find, so every finding there that is not a known neutral observation counts as `unmatched` too.

A scan that failed or was stopped is `valid: false`. It is listed with its reason and left out of every total. `tests_left` says
how many planned tests the time did not reach.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from labs import LABS

HERE = Path(__file__).parent


class NoModel:
    """The baseline: a model that never says anything. What is still found comes from the browser and the calculations."""
    provider, local, name = "none", True, "without AI"

    def problem(self) -> None:
        return None

    def stop(self) -> None:
        pass

    def ask(self, system, text, schema, image=None, max_tokens=0):
        from siteveriq.agent import brain
        from siteveriq.agent.model import Reply, fit
        empty = {id(brain.UNDERSTAND): {"type": "site", "purpose": "", "missions": []}, id(brain.PAGE): {"wrong": [], "tests": [], "explore": []},
                 id(brain.FORM): {"values": []}, id(brain.JUDGE): {"problems": []}, id(brain.JUDGE_ONE): {"problems": []}, id(brain.NEXT): {"reason": "", "order": []},
                 id(brain.REVIEW): {"reason": "", "decision": "not_sure"}, id(brain.ACCESS): {"reason": "", "decision": "not_sure"},
                 id(brain.STEP): {"seen": "", "action": "stuck", "control": 0, "value": "", "expect": "", "check": "nothing_to_check", "words": ""}}
        return Reply(fit(empty[id(schema)], schema), 0, 0, 0.0, 0.0)


class Memory(threading.Thread):
    """The most memory that the scan and its browser held together, and the least the computer had left (Linux, from /proc)."""
    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.done, self.peak_mb, self.least_free_mb = threading.Event(), 0, 0

    def run(self) -> None:
        page = os.sysconf("SC_PAGE_SIZE")
        while not self.done.wait(2):
            parent, rss = {}, {}
            for d in Path("/proc").glob("[0-9]*"):
                try:
                    rest = (d / "stat").read_text().rsplit(")", 1)[1].split()
                except OSError:  # it ended meanwhile
                    continue
                parent[int(d.name)], rss[int(d.name)] = int(rest[1]), int(rest[21]) * page
            mine = {os.getpid()}
            while more := {p for p, q in parent.items() if q in mine} - mine:
                mine |= more
            self.peak_mb = max(self.peak_mb, sum(rss.get(p, 0) for p in mine) // 2**20)
            free = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) // 1024
            self.least_free_mb = min(self.least_free_mb or free, free)


def text_of(f: dict) -> str:
    ev = f.get("evidence") or {}
    en = (f.get("text") or {}).get("en") or {}
    parts = [f["title"], f["detail"], en.get("title"), en.get("detail"), *[ev.get(k) for k in ("expected", "actual", "quote")], *(ev.get("steps") or []), f.get("url")]
    return " ".join(str(p) for p in parts if p).lower()


def said(f: dict) -> str:
    """The finding's own words, without addresses: every address here contains "http://"."""
    return re.sub(r"https?://\S+", "", " ".join(str(p) for p in (f["title"], f["detail"]) if p)).lower()


def places(f: dict) -> list[str]:
    urls = [f.get("url") or ""] + [s[5:] for s in (f.get("evidence") or {}).get("steps") or [] if s.startswith("open ")]
    return [(p.path or "/") + (f"?{p.query}" if p.query else "") for p in map(urlsplit, urls)]


def matches(f: dict, answer: dict) -> bool:
    m, text = answer["match"], text_of(f)
    return any(re.search(m["url_regex"], p) for p in places(f)) and all(any(w.lower() in text for w in group) for group in m["any_keywords"])


def score(findings: list[dict], answers: list[dict], neutral: list[dict], fixed: bool) -> dict:
    found = {} if fixed else {a["id"]: [f["title"] for f in findings if matches(f, a)] for a in answers}
    rest = [f for f in findings if fixed or not any(matches(f, a) for a in answers)]
    known = [f for f in rest if any(w.lower() in said(f) for n in neutral for w in n["any_words"])]
    notes = [f for f in rest if f not in known and f["severity"] == "info"]
    other = [f for f in rest if f not in known and f not in notes]
    show = lambda fs: [{"kind": f["kind"], "severity": f["severity"], "title": f["title"], "detail": f["detail"][:300], "url": f["url"],  # noqa: E731
                        "proof": (f.get("evidence") or {}).get("proof")} for f in fs]
    return {"detected": {k: v for k, v in found.items() if v}, "missed": [k for k, v in found.items() if not v],
            "neutral": len(known), "notes": len(notes), "unmatched": show(other)}


def scan(lab: str, fixed: bool, out: Path, seconds: int, steps: int, ai: bool = True) -> dict:
    """One scan in this process (see main: every scan gets a process and a server of its own)."""
    from siteveriq.agent.runner import Account, AgentRun
    from siteveriq.budget import BudgetLimits
    from siteveriq.config import load_settings
    from siteveriq.db import Database
    from siteveriq.scope import validate_target

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    info = json.loads((HERE / "accounts.json").read_text())[lab]
    base = f"http://127.0.0.1:{port}"
    memory = Memory()
    memory.start()
    server = subprocess.Popen([sys.executable, "-m", "labs.serve", lab, "--port", str(port), *(["--fixed"] if fixed else [])])
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(base, timeout=1).close()
                break
            except OSError:
                time.sleep(0.1)
        os.environ.update(SITEVERIQ_ALLOWED_PRIVATE_TARGETS=f"127.0.0.1:{port}", SITEVERIQ_ALLOWED_PORTS=str(port), SITEVERIQ_DATA_DIR=str(out / "data"))
        settings = load_settings()
        out.mkdir(parents=True, exist_ok=True)
        db = Database(out / "db.sqlite")
        roles = [a["role"] for a in info["accounts"]]
        accounts = [Account(a["role"] if roles.count(a["role"]) == 1 else f"{a['role']} {i + 1}", a["email"], a["password"], base + info["sign_in"])
                    for i, a in enumerate(info["accounts"])]
        target = validate_target(base + info["start"], settings)
        limits = BudgetLimits(steps, seconds, settings.max_ai_cost_cap_usd)
        run_id = db.create_run(org_id="bench", created_by="bench", target_url=target.url, origin=target.origin, planner="agent", limits=limits)
        AgentRun(run_id, target, limits, "agent", settings, db, agent=settings.agent, accounts=accounts, goal=info["product"],
                 model=None if ai else NoModel()).run()
        return {"run": db.get_run(run_id), "findings": db.findings(run_id), "steps": db.steps(run_id),
                "memory": {"peak_mb": memory.peak_mb, "least_free_mb": memory.least_free_mb}}
    finally:
        memory.done.set()
        server.terminate()
        server.wait(10)


def report(lab: str, fixed: bool, data: dict) -> dict:
    run, use = data["run"], data["run"]["usage"]
    answers = json.loads((HERE / "answers" / f"{lab}.json").read_text())
    result = score(data["findings"], answers, json.loads((HERE / "neutral.json").read_text()), fixed)
    valid = run["status"] == "completed"
    return {"lab": lab, "state": "fixed" if fixed else "defective", "valid": valid, "status": run["status"], "stop_reason": run["stop_reason"], "error": run["error"],
            "model": (run["agent"] or {}).get("model"), "defects": 0 if fixed else len(answers), "hits": len(result["detected"]),
            "seconds": round(use.get("elapsed_seconds", 0)), "model_calls": use["ai_calls"] if ((run["agent"] or {}).get("model") or {}).get("provider") != NoModel.provider else 0, "model_seconds": use.get("model_seconds"),
            "tokens_in": use["ai_input_tokens"], "tokens_out": use["ai_output_tokens"], "cost_usd": use["ai_cost_usd"],
            "tests_run": use.get("tests_run"), "pages": len(((run["agent"] or {}).get("map") or {}).get("nodes") or []),
            "tests_left": use.get("tests_left"), "pages_left": use.get("pages_left"), "browser_restarts": use.get("browser_restarts"), **data["memory"], "suspects": use.get("suspects"), "dropped_suspects": [s["title"] for s in (run["agent"] or {}).get("suspects", []) if s["status"] != "confirmed"], **result}


def main() -> None:
    p = argparse.ArgumentParser(prog="labs.bench", description=__doc__.split("\n")[0])
    p.add_argument("labs", nargs="+", choices=LABS)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seconds", type=int, default=1800)
    p.add_argument("--steps", type=int, default=400)
    p.add_argument("--states", default="defective,fixed")
    p.add_argument("--without-ai", action="store_true", help="the baseline: no model is asked")
    p.add_argument("--jobs", type=int, default=1, help="scans at the same time; keep 1 with a local model")
    p.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args()
    out = a.out.resolve()
    if a.one:
        fixed = a.states == "fixed"
        name = f"{a.labs[0]}-{a.states}"
        data = scan(a.labs[0], fixed, out / name, a.seconds, a.steps, not a.without_ai)
        (out / f"{name}.json").write_text(json.dumps({"summary": report(a.labs[0], fixed, data), **data}, indent=1, ensure_ascii=False, default=str))
        return
    out.mkdir(parents=True, exist_ok=True)
    rows = []

    def one(job: tuple[str, str]) -> dict:
        lab, state = job
        subprocess.run([sys.executable, "-m", "labs.bench", lab, "--out", str(out), "--seconds", str(a.seconds), "--steps", str(a.steps),
                        "--states", state, "--one", *(["--without-ai"] if a.without_ai else [])], check=True)
        return json.loads((out / f"{lab}-{state}.json").read_text())["summary"]

    with ThreadPoolExecutor(a.jobs) as pool:
        for row in pool.map(one, [(lab, state) for lab in a.labs for state in a.states.split(",")]):
            rows.append(row)
            result = f"found {row['hits']}/{row['defects']}  unmatched {len(row['unmatched'])}" if row["valid"] else f"INVALID ({row['stop_reason']}: {row['error']})"
            print(f"{row['lab']:7} {row['state']:9} {result}  unconfirmed {len(row['dropped_suspects'])}  tests {row['tests_run']} (left {row['tests_left']})  pages {row['pages']}  {row['seconds']} s  "
                  f"{row['model_calls']} model calls  ${row['cost_usd']}  {row['peak_mb']} MB", flush=True)
            (out / "summary.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    good = [r for r in rows if r["valid"]]
    print(f"valid scans {len(good)} of {len(rows)}  found {sum(r['hits'] for r in good)}/{sum(r['defects'] for r in good)} by keyword  "
          f"unmatched on repaired sites {sum(len(r['unmatched']) for r in good if r['state'] == 'fixed')}")


if __name__ == "__main__":
    main()
