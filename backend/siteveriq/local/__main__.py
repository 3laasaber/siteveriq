"""The program behind the icons: starts IronEye on this computer, opens it, stops it and removes it.

    python -m siteveriq.local            start if needed, and open it in the browser
    python -m siteveriq.local stop | status | check | serve
    python -m siteveriq.local forget     delete everything that it stored (asks first; --yes does not ask)

It listens on 127.0.0.1 only. Nothing here calls a server of ours, and there is none that it needs.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from .. import __version__
from .edition import HOST, LAUNCHER, LocalDeps, OnlyHere, names, register_local
from .home import ENV, Home, free_port, write_private
from .pages import register_pages
from .practice import Practice

START_S = 90
SAID = {
    "starting": ("IronEye is starting…", "‏IronEye بيشتغل…"),
    "open": ("IronEye is open in your browser:", "‏IronEye مفتوح في المتصفح:"),
    "failed": ("IronEye did not start. The reason is in this file:", "‏IronEye ما اشتغلش. السبب مكتوب في الملف ده:"),
    "stopped": ("IronEye is stopped. Your data is kept.", "‏IronEye اتقفل. بياناتك محفوظة."),
    "not_running": ("IronEye is not running.", "‏IronEye مش شغال."),
    "ask": ("This deletes every scan, picture, report and setting of IronEye on this computer. Type DELETE to go on: ",
            "‏ده هيمسح كل الفحوصات والصور والتقارير والإعدادات من الجهاز ده. اكتب DELETE عشان تكمل: "),
    "kept": ("Nothing was deleted.", "‏ما اتمسحش حاجة."),
    "forgotten": ("Everything was deleted:", "‏كل حاجة اتمسحت:"),
    "old_windows": ("IronEye needs Windows 10 or newer, 64-bit.", "‏IronEye محتاج ويندوز 10 أو أحدث، 64 بت."),
    "missing": ("A part of IronEye is missing. Extract the whole zip file again.", "‏جزء من IronEye ناقص. فك ضغط الملف كله من جديد."),
}


def say(key: str, more: object = "") -> None:
    for text in SAID[key]:
        print(f"{text} {more}".rstrip(), flush=True)


def tell(key: str, more: object = "") -> None:
    """Also in a window on Windows, where nobody may be looking at the console."""
    say(key, more)
    if os.name == "nt" and not os.environ.get("IRONEYE_QUIET"):
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, "\n\n".join(SAID[key]) + f"\n\n{more}", "IronEye", 0x10)


def pages_folder() -> Path:
    return Path(os.environ.get("IRONEYE_PAGES") or Path(__file__).resolve().parent / "web")


def call(running: dict, path: str, body: dict | None = None, timeout: float = 5) -> dict:
    """Talks to the program that runs on this computer. No proxy: the request never leaves it."""
    req = urllib.request.Request(f"http://127.0.0.1:{running['port']}{path}", data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "X-Requested-With": "siteveriq", LAUNCHER: running["secret"]})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout) as r:
        return json.load(r)


def alive(home: Home) -> dict | None:
    running = home.running()
    try:
        return running if running and call(running, "/api/health", timeout=3).get("local") else None
    except (OSError, ValueError):
        return None


# ---- the program itself ----

def one_at_a_time(home: Home):
    fh = open(home.path / "lock", "a+")  # noqa: SIM115 - held until the program ends
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def own_settings(home: Home):
    """Only what this file sets. Keys and settings of other installations on this computer are not taken over."""
    for name in list(os.environ):
        if name.startswith(("SITEVERIQ_", "ANTHROPIC_", "STRIPE_", "OPENAI_")):
            del os.environ[name]
    os.environ |= {
        "SITEVERIQ_DATA_DIR": str(home.data), "SITEVERIQ_ALLOW_SIGNUP": "false", "SITEVERIQ_MAIL_BACKEND": "outbox", "SITEVERIQ_DEV_OUTBOX": "false",
        "SITEVERIQ_PUBLIC_URL": f"http://{HOST}:{home.port}", "SITEVERIQ_CORS_ORIGINS": ",".join(f"http://{n}" for n in names(home.port)),
        "SITEVERIQ_MAX_CONCURRENT_RUNS": "1", "SITEVERIQ_MAX_ACTIVE_RUNS_PER_ORG": "3", "SITEVERIQ_ARTIFACT_DAYS": str(home.days), "SITEVERIQ_SESSION_TTL_HOURS": "168",
        "SITEVERIQ_API_RATE_PER_MINUTE": "600", "SITEVERIQ_API_RATE_PER_HOUR": "20000",
    }
    from dataclasses import replace

    from ..config import load_settings
    return replace(load_settings(), local=True)


def keep_a_copy(home: Home) -> None:
    """Before a new version opens the database for the first time. The newest two copies stay."""
    db = home.data / "siteveriq.sqlite3"
    if home.version in ("", __version__) or not db.exists():
        return
    folder = home.path / "before-updates"
    folder.mkdir(exist_ok=True)
    source, copy = sqlite3.connect(db), sqlite3.connect(folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{home.version}.sqlite3")
    with copy:
        source.backup(copy)
    source.close()
    copy.close()
    for old in sorted(folder.glob("*.sqlite3"))[:-2]:
        old.unlink()


def build(home: Home, practice: Practice, secret: str, end):
    from ..api import create_app
    app = create_app(own_settings(home))
    register_local(app, LocalDeps(**app.state.local_parts), home, practice, secret, end)
    register_pages(app, pages_folder())
    return app


def serve(home: Home) -> int:
    import uvicorn
    lock = one_at_a_time(home)
    if lock is None:
        print("IronEye runs already.")
        return 0
    try:
        keep_a_copy(home)
        home.save(port=free_port(home.port), version=__version__)
        secret, wipe = secrets.token_urlsafe(32), threading.Event()
        practice = Practice(home.practice_port)
        if home.practice:
            practice.start()
            home.save(practice_port=practice.port)
        server = None

        def end(forget: bool) -> None:
            if forget:
                wipe.set()
            server.should_exit = True

        app = build(home, practice, secret, end)
        server = uvicorn.Server(uvicorn.Config(OnlyHere(app, home.port), host="127.0.0.1", port=home.port, log_level="warning", access_log=False,
                                               timeout_graceful_shutdown=3, server_header=False))
        write_private(home.program, json.dumps({"port": home.port, "pid": os.getpid(), "secret": secret, "version": __version__}))
        try:
            server.run()
        finally:
            home.program.unlink(missing_ok=True)
            halt_scans(app)
            practice.stop()
            app.state.db.close()
        if wipe.is_set():
            forget(home, lock)
    finally:
        if not lock.closed:
            lock.close()
    return 0


def halt_scans(app) -> None:
    runner = app.state.runner
    for row in app.state.db._exec("SELECT id FROM runs WHERE status IN ('queued','running')").fetchall():
        runner.cancel(row[0])
    end = time.monotonic() + 15
    while app.state.db.count_active() and time.monotonic() < end:
        time.sleep(0.2)
    app.state.caretaker.stop.set()


def forget(home: Home, lock=None) -> None:
    if lock:  # this is the program itself: it lets go of its files, because Windows deletes no file that is open
        lock.close()
        os.chdir(home.path.parent)  # nor a folder that a program stands in
        nothing = os.open(os.devnull, os.O_WRONLY)
        for fd in (1, 2):
            os.dup2(nothing, fd)
    end = time.monotonic() + 10
    while home.path.exists() and time.monotonic() < end:
        shutil.rmtree(home.path, ignore_errors=True)
        time.sleep(0.2)


# ---- what the icons do ----

def start(home: Home) -> dict | None:
    if running := alive(home):
        return running
    say("starting")
    log = home.path / "ironeye.log"
    if log.exists() and log.stat().st_size > 2_000_000:
        log.replace(log.with_suffix(".old.log"))
    apart = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    with open(log, "ab") as out:
        proc = subprocess.Popen([sys.executable, "-m", "siteveriq.local", "serve"], stdin=subprocess.DEVNULL, stdout=out, stderr=out, cwd=home.path,
                                env={**os.environ, ENV: str(home.path)}, **apart)
    end = time.monotonic() + START_S
    while time.monotonic() < end:
        if running := alive(home):
            return running
        if proc.poll() is not None and not home.running():
            break
        time.sleep(0.25)
    tell("failed", log)
    return None


def show(home: Home) -> int:
    if sys.platform == "win32" and (sys.getwindowsversion().major < 10 or platform.machine().lower() not in ("amd64", "arm64")):
        tell("old_windows")
        return 1
    if not (pages_folder() / "index.html").exists():
        tell("missing", pages_folder())
        return 1
    running = start(home)
    if not running:
        return 1
    got = call(running, "/api/local/key", {})
    address = f"http://{HOST}:{running['port']}"
    say("open", address)
    if os.environ.get("IRONEYE_NO_BROWSER"):  # for tests, and for a computer without a desktop
        print(f"{address}/open#{got['code']}")
    else:
        webbrowser.open(f"{address}/open#{got['code']}")
    return 0


def stop(home: Home, quiet: bool = False) -> bool:
    running = alive(home)
    if not running:
        quiet or say("not_running")
        return False
    call(running, "/api/local/launcher/stop", {})
    end = time.monotonic() + 40
    while time.monotonic() < end:
        if free := one_at_a_time(home):  # the lock is free once it has ended completely
            free.close()
            quiet or say("stopped")
            return True
        time.sleep(0.2)
    print(f"Process {running['pid']} is still ending.")
    return False


def check(home: Home) -> int:
    """What a person can read out to somebody who helps."""
    from ..machine import memory
    from ..worker_client import browsers_path
    mem, disk = memory(), shutil.disk_usage(home.path)
    rows = {"version": __version__, "python": platform.python_version(), "system": platform.platform(), "data": str(home.path),
            "running": bool(alive(home)), "pages": (pages_folder() / "index.html").exists(), "browser": any(Path(browsers_path()).glob("chromium*")),
            "memory_mb": mem, "disk_free_mb": disk.free // 2**20}
    print(json.dumps(rows, indent=1))
    return 0 if rows["pages"] and rows["browser"] else 1


def main(argv: list[str] | None = None) -> int:
    for out in (sys.stdout, sys.stderr):
        if hasattr(out, "reconfigure"):
            out.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="ironeye")
    ap.add_argument("do", nargs="?", default="open", choices=["open", "serve", "stop", "status", "check", "forget"])
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args(argv)
    beside = Path(sys.prefix).parent / "browser"  # the finished folder brings its own (local/build.py)
    if beside.is_dir():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(beside)
    home = Home()
    if a.do == "serve":
        return serve(home)
    if a.do == "open":
        return show(home)
    if a.do == "stop":
        stop(home)
        return 0
    if a.do == "status":
        running = alive(home)
        print(f"http://{HOST}:{running['port']}") if running else say("not_running")
        return 0 if running else 3
    if a.do == "check":
        return check(home)
    if not a.yes:
        for text in SAID["ask"]:
            print(text, flush=True)
        if input().strip() != "DELETE":
            say("kept")
            return 1
    stop(home, quiet=True)
    forget(home)
    say("forgotten", home.path)
    return 0 if not home.path.exists() else 1


if __name__ == "__main__":
    sys.exit(main())
