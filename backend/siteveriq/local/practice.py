"""The synthetic shop, for a first scan without any website: a program of its own that ends together with this one."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

from .home import free_port


class Practice:
    def __init__(self, port: int, log=None):
        self.port, self.log, self.proc, self._one = port, log, None, threading.Lock()

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.port}"

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self) -> bool:
        with self._one:
            if not self.running():
                self.port = free_port(self.port)
                quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
                # It ends when its input closes, which happens in every case when this program ends.
                self.proc = subprocess.Popen([sys.executable, "-m", "siteveriq.local.practice", str(self.port)], stdin=subprocess.PIPE,
                                             stdout=subprocess.DEVNULL, stderr=self.log or subprocess.DEVNULL, **quiet)
            end = time.monotonic() + 30
            while self.running() and time.monotonic() < end:
                if self.fixed() is not None:
                    return True
                time.sleep(0.2)
            return False

    def stop(self) -> None:
        with self._one:
            if self.proc:
                self.proc.stdin.close()
                try:
                    self.proc.wait(5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(5)
                self.proc = None

    def fixed(self, now: bool | None = None) -> bool | None:
        """Whether the shop shows its repaired version; with a value: switches it. None: the shop does not answer."""
        if not self.running():
            return None
        body = None if now is None else json.dumps({"fixed": now}).encode()
        req = urllib.request.Request(f"http://{self.address}/__fixture/repair", data=body, headers={"Content-Type": "application/json"}, method="POST" if body else "GET")
        try:
            with urllib.request.urlopen(req, timeout=3) as r:
                return bool(json.load(r)["fixed"])
        except (OSError, ValueError, KeyError):
            return None


def main() -> None:
    import uvicorn
    from demo_shop.app import create_app

    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=int(sys.argv[1]), log_level="warning"))

    def wait_for_the_end():
        sys.stdin.buffer.read()
        server.should_exit = True

    threading.Thread(target=wait_for_the_end, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
