"""One question at a time to the model, the most useful one first.

A local model answers in seconds to minutes. In a plain queue, questions that change little (is this result odd?) held back the
one that decides what happens next, until the time was over.
"""

from __future__ import annotations

import heapq
import threading
from collections.abc import Callable
from concurrent.futures import Future

FIRST = {"understand": 0, "step": 1, "form": 2, "review": 3, "access": 3, "page": 4, "next": 6, "judge": 7}


class Thinker:
    def __init__(self) -> None:
        self._open: list[tuple[int, int, Future, Callable]] = []
        self._changed = threading.Condition()
        self._n, self._over = 0, False
        self._thread: threading.Thread | None = None

    def submit(self, about: str, ask: Callable) -> Future:
        job: Future = Future()
        with self._changed:
            self._n += 1
            heapq.heappush(self._open, (FIRST.get(about, 5), self._n, job, ask))
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, name="think", daemon=True)
                self._thread.start()
            self._changed.notify()
        return job

    def shutdown(self) -> None:
        """What has not begun is dropped. The question being answered is ended by the model itself (`stop`)."""
        with self._changed:
            self._over = True
            for *_, job, _ in self._open:
                job.cancel()
            self._open.clear()
            self._changed.notify()

    def _work(self) -> None:
        while True:
            with self._changed:
                while not self._open and not self._over:
                    self._changed.wait()
                if self._over:
                    return
                *_, job, ask = heapq.heappop(self._open)
            if not job.set_running_or_notify_cancel():
                continue
            try:
                job.set_result(ask())
            except BaseException as exc:  # noqa: BLE001 - it is raised again where the answer is read
                job.set_exception(exc)
