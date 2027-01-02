"""Stopping the worker while something still writes into its folder: a browser that was just killed needs a moment to go."""

import os
import threading
import time
from pathlib import Path

import pytest

from siteveriq.worker_client import IS_WINDOWS, WorkerProcess


@pytest.mark.skipif(IS_WINDOWS, reason="Windows has its own way (taskkill and a job object)")
def test_a_folder_that_is_still_written_to_does_not_break_the_stop():
    worker = WorkerProcess()
    home, until = Path(worker._home.name), time.time() + 0.6

    def writes():
        n = 0
        while time.time() < until:
            n += 1
            try:
                home.mkdir(exist_ok=True)
                (home / f"f{n}").write_text("x")
            except OSError:
                pass
    threads = [threading.Thread(target=writes) for _ in range(4)]
    for t in threads:
        t.start()
    worker.kill()
    for t in threads:
        t.join()
    assert worker.proc.poll() is not None
    worker.kill()  # a second stop does no harm
    assert not os.path.exists(home)
