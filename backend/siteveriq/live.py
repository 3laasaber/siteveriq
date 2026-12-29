"""Live view of a running scan: the worker's real browser pictures, pointer and actions, plus pause and take-over.

The worker sends pictures of its own browser (Chromium screencast) over its private pipe. They reach a signed-in
member of the organization as server-sent events; no browser debugging port is ever opened. The same events are
written to a recording, which the web app plays back with a "recording" label.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections import deque
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

MAX_VIEWERS = 6
RECORDING_LIMIT = 40 * 1024 * 1024
RECORDING_FRAME_GAP_S = 0.25
STALL_S = 6.0
RECORDING = "live.ndjson"
KEPT = {"plan", "mission", "action", "suspect", "finding", "note", "thinking"}  # sent again to a viewer who joins later


class _Viewer:
    """One connection. Pictures a slow viewer cannot keep up with are dropped; other events are never dropped."""

    def __init__(self, loop: asyncio.AbstractEventLoop):
        self.loop, self.wake = loop, asyncio.Event()
        self.events: deque[dict] = deque()
        self.frame: dict | None = None
        self.lock = threading.Lock()

    def put(self, e: dict) -> None:
        with self.lock:
            if e["type"] == "frame":
                self.frame = e
            else:
                self.events.append(e)
        try:
            self.loop.call_soon_threadsafe(self.wake.set)
        except RuntimeError:
            pass  # the server is shutting down

    def take(self) -> list[dict]:
        with self.lock:
            out = list(self.events)
            self.events.clear()
            if self.frame:
                out.append(self.frame)
                self.frame = None
            return out


class LiveRun:
    """Events and control state of one run. States: running, paused, user_control, finished."""

    def __init__(self, run_id: str, artifact_dir: Path, max_pause_s: float = 900.0):
        self.run_id, self.max_pause_s, self.paused_s = run_id, max_pause_s, 0.0
        self.path = artifact_dir / RECORDING
        self.lock = threading.Lock()
        self.viewers: list[_Viewer] = []
        self.kept: deque[dict] = deque(maxlen=400)
        self.last_frame: dict | None = None
        self.last_beat = time.time()
        self.seq = 0
        self.state, self.wanted, self.holder = "running", "running", None
        self.changed = threading.Condition()
        self.inputs: deque[dict] = deque()
        self._file, self._written, self._rec_frame_at = None, 0, 0.0

    # events
    def publish(self, type_: str, **data) -> None:
        with self.lock:
            self.seq += 1
            e = {"type": type_, "seq": self.seq, "at": round(time.time(), 3), **data}
            self.last_beat = time.time()
            if type_ == "frame":
                self.last_frame = e
            elif type_ in KEPT:
                self.kept.append(e)
            self._record(e)
            for v in self.viewers:
                v.put(e)

    def worker_event(self, e: dict) -> None:
        kind = e.pop("event")
        self.publish(kind, **e)

    def _record(self, e: dict) -> None:
        if e["type"] == "frame":
            if e["at"] - self._rec_frame_at < RECORDING_FRAME_GAP_S or self._written > RECORDING_LIMIT:
                return
            self._rec_frame_at = e["at"]
        if self._file is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._file = self.path.open("w", encoding="utf-8")
        line = json.dumps(e, ensure_ascii=False, separators=(",", ":")) + "\n"
        self._file.write(line)
        self._written += len(line)

    # control, called by the API
    def request(self, action: str, user_id: str, name: str = "") -> None:
        with self.changed:
            if self.state == "finished":
                raise HTTPException(409, "The scan has finished.")
            if self.holder and self.holder != user_id and action != "pause":
                raise HTTPException(409, "Another person is controlling the browser.")
            if action == "takeover":
                self.wanted, self.holder = "user_control", user_id
            elif action == "release" or action == "resume":
                self.wanted, self.holder = "running", None
            elif self.wanted == "running":
                self.wanted = "paused"
            self.changed.notify_all()
        self.publish("wanted", state=self.wanted)

    def send_input(self, user_id: str, event: dict) -> None:
        with self.changed:
            if self.state != "user_control" or self.holder != user_id:
                raise HTTPException(409, "Take control of the browser first.")
            if len(self.inputs) >= 100:
                raise HTTPException(429, "Too many inputs at once.")
            self.inputs.append(event)
            self.changed.notify_all()

    # control, called by the thread that runs the scan
    def held(self) -> bool:
        return self.wanted != "running"

    def hold(self, do_input: Callable[[dict], None], check: Callable[[], None],
             spent: Callable[[float], bool] = lambda free: False) -> tuple[float, bool]:
        """Block while paused or controlled by a person. Returns (seconds paused, whether a person used the browser).

        Paused time is free, up to max_pause_s in the whole run. Time under a person's control uses up the scan's own time:
        `spent(seconds paused so far)` says when there is none left, and control ends."""
        free, used, last = 0.0, False, time.monotonic()
        while self.wanted != "running":
            now = time.monotonic()
            if self.state == "paused":
                free, self.paused_s = free + now - last, self.paused_s + now - last
            last = now
            if self.state != self.wanted:
                self.state = self.wanted
                self.publish("state", state=self.state)
            check()  # stop and revoked ownership still end the run at once
            if self.state == "user_control" and spent(free):
                self.publish("note", text="control_limit")
                with self.changed:
                    self.wanted, self.holder = "running", None
                break
            if self.paused_s > self.max_pause_s:
                self.publish("note", text="pause_limit")
                with self.changed:
                    self.wanted, self.holder = "running", None
                raise PauseTooLong()
            with self.changed:
                if not self.inputs:
                    self.changed.wait(0.25)
                todo = list(self.inputs)
                self.inputs.clear()
            for e in todo:
                used = True
                do_input(e)
            if not todo:
                do_input({"kind": "tick"})
        self.state = "running"
        self.publish("state", state="running")
        return free, used

    def finish(self, status: str) -> None:
        with self.changed:
            self.state = self.wanted = "finished"
        self.publish("end", status=status)
        with self.lock:
            if self._file:
                self._file.close()
                self._file = None

    # reading
    async def stream(self, allowed: Callable[[], bool]) -> AsyncIterator[bytes]:
        v = _Viewer(asyncio.get_running_loop())
        with self.lock:
            if len(self.viewers) >= MAX_VIEWERS:
                raise HTTPException(429, "Too many people are watching this scan.")
            first = [{"type": "hello", "state": self.state, "seq": self.seq, "at": time.time()}, *self.kept]
            if self.last_frame:
                first.append(self.last_frame)
            self.viewers.append(v)
        try:
            for e in first:
                yield _sse(e)
            checked = time.monotonic()
            while True:
                finished = self.state == "finished"
                for e in v.take():
                    yield _sse(e)
                    if e["type"] == "end":
                        return
                if finished:
                    yield _sse({"type": "end", "status": "finished", "at": time.time()})
                    return
                try:
                    await asyncio.wait_for(v.wake.wait(), timeout=2.0)
                    v.wake.clear()
                except asyncio.TimeoutError:
                    age = time.time() - self.last_beat
                    yield _sse({"type": "ping", "at": time.time(), "quiet_s": round(age, 1)})
                if time.monotonic() - checked > 10:
                    checked = time.monotonic()
                    if not await asyncio.to_thread(allowed):
                        yield _sse({"type": "denied", "at": time.time()})
                        return
        finally:
            with self.lock:
                if v in self.viewers:
                    self.viewers.remove(v)


class PauseTooLong(Exception):
    pass


def _sse(e: dict) -> bytes:
    return b"data: " + json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode() + b"\n\n"


class ControlRequest(BaseModel):
    action: Literal["pause", "resume", "takeover", "release"]


class InputRequest(BaseModel):
    kind: Literal["click", "move", "text", "key", "scroll", "back"]
    x: float = Field(0, ge=0, le=1)
    y: float = Field(0, ge=0, le=1)
    text: str = Field("", max_length=500)
    key: str = Field("", max_length=20)
    dy: float = Field(0, ge=-2000, le=2000)


def register(app: FastAPI, *, current, run_for, runner, data_dir: Path, session_ok) -> None:
    def live_of(run_id: str, p) -> LiveRun:
        run_for(run_id, p)  # 404 for another organization's run
        ctx = runner.active.get(run_id)
        if ctx is None or ctx.live is None:
            raise HTTPException(409, "This scan is not running now.")
        return ctx.live

    @app.get("/api/runs/{run_id}/live")
    async def live(run_id: str, p=Depends(current)):
        lr = live_of(run_id, p)
        if len(lr.viewers) >= MAX_VIEWERS:
            raise HTTPException(429, "Too many people are watching this scan.")
        return StreamingResponse(lr.stream(lambda: _still(p, run_id)), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})

    def _still(p, run_id: str) -> bool:
        """Signing out, losing the membership or changing workspace ends the picture within seconds."""
        try:
            return session_ok(p) and run_for(run_id, p) is not None
        except HTTPException:
            return False

    @app.post("/api/runs/{run_id}/control")
    def control(run_id: str, req: ControlRequest, p=Depends(current)):
        lr = live_of(run_id, p)
        lr.request(req.action, p.user_id)
        return {"wanted": lr.wanted, "state": lr.state, "mine": lr.holder == p.user_id}

    @app.post("/api/runs/{run_id}/input", status_code=202)
    def user_input(run_id: str, req: InputRequest, p=Depends(current)):
        live_of(run_id, p).send_input(p.user_id, req.model_dump())
        return {"ok": True}

    @app.get("/api/runs/{run_id}/recording")
    def recording(run_id: str, p=Depends(current)):
        run_for(run_id, p)
        path = data_dir / "artifacts" / run_id / RECORDING
        if run_id in runner.active or not path.is_file():
            raise HTTPException(404, "No recording for this scan.")
        return FileResponse(path, media_type="application/x-ndjson")
