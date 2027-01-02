"""The routes that only the edition on the customer's own computer has, and its guard at the door.

* Only requests for this program's own name and port are answered, so that a website cannot reach it under a name of its own.
* Nobody types a password: the launcher, which can read a file that only this user can read, gets a code for one sign-in.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from .. import __version__, standing
from ..auth import hash_password
from ..config import Settings
from ..machine import forget_old_media
from ..worker_client import browsers_path
from .home import Home
from .online import Online, Trouble, read_line, summary
from .practice import Practice

HOST = "ironeye.localhost"  # a name of its own: cookies belong to a name, not to a port, and other local sites use localhost
CODE_S = 120.0
LAUNCHER = "x-ironeye-launcher"
MODEL_MB, SCAN_MB = 6500, 1000  # measured with qwen3-vl:4b-instruct: docs/local-runner.md
DEFAULT_MODEL = "qwen3-vl:4b-instruct"


def names(port: int) -> list[str]:
    return [f"{HOST}:{port}", f"127.0.0.1:{port}", f"localhost:{port}"]


class OnlyHere:
    """The outermost layer. A page on the internet can point a name of its own to 127.0.0.1; that name is refused here."""

    def __init__(self, app, port: int):
        self.app, self.allowed = app, {n.encode() for n in names(port)}

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            hosts = [v.lower() for k, v in scope["headers"] if k == b"host"]
            if len(hosts) != 1 or hosts[0] not in self.allowed:
                if scope["type"] == "http":
                    await PlainTextResponse("This address is not served here.", 421)(scope, receive, send)
                return
        await self.app(scope, receive, send)


@dataclass
class LocalDeps:
    db: object
    settings: Settings
    runner: object
    current: object
    owner: object
    set_session: object
    me_for: object
    area_report: object


class Code(BaseModel):
    code: str = Field(max_length=100)


class Site(BaseModel):
    url: str = Field(max_length=300)


class Days(BaseModel):
    days: int = Field(ge=0, le=3650)


class Model(BaseModel):
    on: bool
    model: str = Field(default=DEFAULT_MODEL, max_length=120, pattern=r"^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)?(:[A-Za-z0-9._-]+)?$")


class PracticeChoice(BaseModel):
    on: bool


class Told(BaseModel):
    """Websites that go into the online list: host here, and the name that is shown there."""
    sites: dict[str, str] = Field(max_length=50)

    def named(self) -> dict[str, str]:
        out = {host: " ".join(name.split())[:40] for host, name in self.sites.items()}
        if any(not n for n in out.values()) or len(set(out.values())) < len(out):
            raise HTTPException(400, {"code": "names", "message": "Give every website a name of its own."})
        return out


class Join(Told):
    line: str = Field(max_length=1000)
    name: str = Field(max_length=40)
    agreed: bool


class Line(BaseModel):
    line: str = Field(max_length=1000)


class Wipe(BaseModel):
    confirm: str = Field(max_length=20)


def owner_account(home: Home, db) -> tuple[str, str]:
    """The one account of this computer. Its password is random and known to nobody: signing in goes through the launcher."""
    if home.user and db.get_user(home.user) and db.membership(home.user, home.org):
        return home.user, home.org
    ids = db.create_account(email=f"me-{secrets.token_hex(4)}@this-computer.invalid", password_hash=hash_password(secrets.token_urlsafe(40)),
                            display_name="Me", org_name="My websites")
    db.mark_email_verified(ids["user_id"])
    home.save(user=ids["user_id"], org=ids["org_id"])
    return ids["user_id"], ids["org_id"]


def site_address(url: str, own: set[int]) -> str:
    from ..companion import private_address
    try:
        where = private_address(url.strip())
    except (SystemExit, ValueError, OSError) as exc:
        raise HTTPException(400, {"code": "not_private", "message": str(exc) or "This address could not be found."}) from exc
    if int(where.rpartition(":")[2]) in own:
        raise HTTPException(400, {"code": "own_address", "message": "This is IronEye itself."})
    return where


def folder_mb(path: Path) -> float:
    return round(sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 1e6, 1) if path.is_dir() else 0.0


class ModelDoor:
    """The optional model: Ollama on this computer, chosen by the person, and only while there is memory for it."""

    def __init__(self, home: Home, settings: Settings, machine):
        self.home, self.settings, self.machine = home, settings, machine

    def apply(self) -> None:
        name = self.home.model
        self.settings.change(agent=replace(self.settings.agent, provider="ollama" if name else "none", model=name or DEFAULT_MODEL, second=""))

    def _get(self, path: str) -> dict:
        with urllib.request.urlopen(self.settings.agent.url + path, timeout=3) as r:
            return json.load(r)

    def problem(self, name: str) -> dict:
        """Why this model cannot be used now, in numbers. `reason` is None when it can."""
        mem = self.machine._memory()
        out = {"reason": None, "need_mb": MODEL_MB, "free_mb": mem and mem[1], "total_mb": mem and mem[0]}
        if name.split(":")[-1].endswith("cloud"):  # Ollama sends these to its own servers
            return out | {"reason": "not_local"}
        full = name if ":" in name else name + ":latest"
        try:
            if full not in {m.get("name") for m in self._get("/api/tags").get("models") or []}:
                return out | {"reason": "model_missing"}
            loaded = any(m.get("name") == full for m in self._get("/api/ps").get("models") or [])
        except (OSError, ValueError):
            return out | {"reason": "not_running"}
        need = SCAN_MB if loaded else MODEL_MB
        return out | {"need_mb": need, "reason": "low_memory" if mem and mem[1] < need else None}


def register_local(app: FastAPI, d: LocalDeps, home: Home, practice: Practice, secret: str, end) -> ModelDoor:
    """`end(wipe)` stops the program."""
    settings, db = d.settings, d.db
    user, org = owner_account(home, db)
    codes: dict[str, float] = {}
    guard = threading.Lock()
    door = ModelDoor(home, settings, d.runner.machine)
    door.apply()

    def launcher(request: Request) -> None:
        if not secrets.compare_digest(request.headers.get(LAUNCHER, "").encode(), secret.encode()):
            raise HTTPException(403, "Only the program on this computer may ask for this.")

    def sites() -> None:
        """What may be tested with forms: the practice shop and what the person opened."""
        allow = ([practice.address] if home.practice else []) + home.allow
        settings.allowed_private_targets[:] = allow
        settings.allowed_ports[:] = sorted({80, 443, *(int(a.rpartition(":")[2]) for a in allow)})

    def busy() -> None:
        if db.count_active():
            raise HTTPException(409, {"code": "scan_running", "message": "Wait until the running scan ends, or stop it."})

    sites()

    def scanned(run_id: str):
        """What the online list needs to know of a finished scan."""
        run = db.get_run(run_id)
        if not run or run["status"] != "completed" or run["recheck_of"]:
            return None
        findings = standing.apply(run, db.findings(run_id), db.steps(run_id), db, run["org_id"])
        return urlsplit(run["target_url"]).netloc, (run, d.area_report(run, run["org_id"], findings)["overall"], findings)

    online = app.state.online = Online(home.path / "online.json", scanned)
    before = d.runner.on_finish

    def finished(run_id: str) -> None:
        before(run_id)
        online.scanned(run_id)
    d.runner.on_finish = finished
    online.soon()  # what was still waiting when the program was closed

    def trouble(exc: Trouble) -> HTTPException:
        return HTTPException(409, {"code": exc.code, "message": "The online list was not changed."})

    def online_state() -> dict:
        """With an example: exactly what would be sent about the latest scan."""
        rows = db._exec("SELECT id, target_url FROM runs WHERE status='completed' AND recheck_of IS NULL ORDER BY created_at DESC LIMIT 200").fetchall()
        known = list(dict.fromkeys([*online.d["sites"], *(urlsplit(r["target_url"]).netloc for r in rows)]))[:50]
        got = scanned(rows[0]["id"]) if rows else None
        return {**online.state(), "known": known, "example": got and summary(*got[1], online.d["sites"].get(got[0]) or "…")}

    @app.get("/api/local/online")
    def online_now(p=Depends(d.current)):
        return online_state()

    @app.post("/api/local/online/look")
    def online_look(body: Line, p=Depends(d.owner)):
        """Where a line from the online page leads. Nothing is sent."""
        try:
            return {"server": urlsplit(read_line(body.line)[0]).netloc}
        except Trouble as exc:
            raise trouble(exc) from exc

    @app.post("/api/local/online")
    def online_join(body: Join, p=Depends(d.owner)):
        named = body.named()
        if not body.agreed:
            raise HTTPException(400, {"code": "agree", "message": "Nothing is sent without your consent."})
        try:
            online.join(body.line, body.name.strip(), named)
        except Trouble as exc:
            raise trouble(exc) from exc
        return online_state()

    @app.put("/api/local/online")
    def online_choose(body: Told, p=Depends(d.owner)):
        online.choose(body.named())
        return online_state()

    @app.post("/api/local/online/send")
    def online_send(p=Depends(d.owner)):
        online.send()
        return online_state()

    @app.delete("/api/local/online")
    def online_leave(erase: bool = False, p=Depends(d.owner)):
        return {"heard": online.leave(erase), **online_state()}

    @app.post("/api/local/key")
    def key(request: Request):
        launcher(request)
        with guard:
            now = time.monotonic()
            for old in [c for c, until in codes.items() if until < now]:
                del codes[old]
            codes[code := secrets.token_urlsafe(32)] = now + CODE_S
        return {"code": code, "first": not home.seen}

    @app.post("/api/local/session")
    def session(body: Code, response: Response):
        with guard:
            until = codes.pop(body.code, 0.0)
        if until < time.monotonic():
            raise HTTPException(403, {"code": "code_used", "message": "This link was used or is too old. Open IronEye from its icon again."})
        d.set_session(response, user, org)
        return d.me_for(user, org)

    @app.get("/api/local")
    def state(p=Depends(d.current)):
        m = d.runner.machine.sample()
        browser = Path(browsers_path())
        return {
            "version": __version__, "address": f"http://{HOST}:{home.port}", "folder": str(home.path), "first": not home.seen,
            "checks": {
                "only_here": True, "pages": True, "browser": any(browser.glob("chromium*")),
                "memory_total_mb": m["memory_total_mb"], "memory_free_mb": m["memory_free_mb"], "memory_need_mb": settings.memory_per_scan_mb,
                "disk_free_mb": m["disk_free_mb"], "disk_need_mb": settings.min_disk_mb,
            },
            "data_mb": folder_mb(home.path), "pictures_mb": folder_mb(settings.data_dir / "artifacts"), "scans": db._exec("SELECT COUNT(*) FROM runs").fetchone()[0],
            "days": home.days, "sites": home.allow,
            "practice": {"on": home.practice, "url": f"http://{practice.address}/", "running": practice.running(), "fixed": practice.fixed()},
            "model": {"on": bool(home.model), "name": home.model or DEFAULT_MODEL, **(door.problem(home.model) if home.model else {"reason": None})},
        }

    @app.post("/api/local/seen")
    def seen(p=Depends(d.owner)):
        home.save(seen=True)
        return {"first": False}

    @app.put("/api/local/days")
    def days(body: Days, p=Depends(d.owner)):
        home.save(days=body.days)
        app.state.caretaker.days = body.days
        settings.change(artifact_days=body.days)
        return {"days": body.days, "forgotten": forget_old_media(db, settings.data_dir, body.days) if body.days else 0}

    @app.post("/api/local/sites")
    def add_site(body: Site, p=Depends(d.owner)):
        where = site_address(body.url, {home.port, home.practice_port})
        if where not in home.allow:
            if len(home.allow) >= 20:
                raise HTTPException(400, "20 sites are open. Close one first.")
            home.save(allow=[*home.allow, where])
            sites()
        return {"sites": home.allow}

    @app.delete("/api/local/sites")
    def remove_site(body: Site, p=Depends(d.owner)):
        busy()
        home.save(allow=[a for a in home.allow if a != body.url])
        sites()
        return {"sites": home.allow}

    @app.put("/api/local/model")
    def model(body: Model, p=Depends(d.owner)):
        """Turning it on needs Ollama, the model and the memory now. Otherwise nothing changes and the answer says why."""
        busy()
        if body.on and (why := door.problem(body.model))["reason"]:
            raise HTTPException(409, {"code": why["reason"], "message": "The model cannot be used now.", **why})
        home.save(model=body.model if body.on else "")
        door.apply()
        return {"on": body.on, "name": body.model}

    @app.put("/api/local/practice")
    def practice_shop(body: PracticeChoice, p=Depends(d.owner)):
        busy()
        if body.on and not practice.start():
            raise HTTPException(503, {"code": "practice_failed", "message": "The practice shop did not start."})
        if not body.on:
            practice.stop()
        home.save(practice=body.on, practice_port=practice.port)
        sites()
        return {"on": body.on, "url": f"http://{practice.address}/"}

    @app.put("/api/local/practice/repaired")
    def practice_repaired(body: PracticeChoice, p=Depends(d.owner)):
        busy()
        if (now := practice.fixed(body.on)) is None:
            raise HTTPException(503, {"code": "practice_failed", "message": "The practice shop is not running."})
        return {"fixed": now}

    @app.post("/api/local/stop")
    def stop(p=Depends(d.owner)):
        end(False)
        return {"stopping": True}

    @app.post("/api/local/launcher/stop")
    def launcher_stop(request: Request):
        launcher(request)
        end(False)
        return {"stopping": True}

    @app.post("/api/local/wipe")
    def wipe(body: Wipe, p=Depends(d.owner)):
        """Everything this edition ever stored. It ends the program, and the next start begins empty."""
        if body.confirm != "DELETE":
            raise HTTPException(400, {"code": "confirm", "message": "Type DELETE to confirm."})
        online.leave(True)
        end(True)
        return {"stopping": True}

    app.state.local_model = door
    return door
