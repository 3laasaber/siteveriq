"""The server's own limits: memory for browsers, disk, old pictures, and who may see the numbers."""

import time
from dataclasses import replace

from siteveriq.api import create_app
from siteveriq.db import Database
from siteveriq import machine
from siteveriq.machine import Caretaker, Machine, drop_media, forget_old_media, memory, sweep_media

from .conftest import tenant_client


def test_memory_is_the_smaller_of_machine_and_container(tmp_path):
    info = tmp_path / "meminfo"
    info.write_text("MemTotal:       8192000 kB\nMemFree: 1 kB\nMemAvailable:   4096000 kB\n")
    assert memory(info, str(tmp_path)) == (8000, 4000)
    (tmp_path / "memory.max").write_text(str(2000 * 1024 * 1024))
    (tmp_path / "memory.current").write_text(str(1500 * 1024 * 1024))
    (tmp_path / "memory.stat").write_text(f"anon 5\ninactive_file {300 * 1024 * 1024}\n")
    assert memory(info, str(tmp_path)) == (2000, 800)
    (tmp_path / "memory.max").write_text("max")
    assert memory(info, str(tmp_path)) == (8000, 4000)
    assert memory(tmp_path / "missing") is None
    old = tmp_path / "old" / "memory"  # a server that counts memory the older way
    old.mkdir(parents=True)
    (old / "memory.limit_in_bytes").write_text(f"{3072 * 1024 * 1024}\n")
    (old / "memory.usage_in_bytes").write_text(f"{1024 * 1024 * 1024}\n")
    (old / "memory.stat").write_text(f"inactive_file 1\ntotal_inactive_file {100 * 1024 * 1024}\n")
    assert memory(info, str(old.parent)) == (3072, 2148)


def test_two_scans_do_not_both_take_the_last_free_memory(tmp_path):
    m = Machine(tmp_path, 700, 0, read_memory=lambda: (4000, 1000))
    assert m.admit() and not m.admit()  # the first browser is not in the numbers yet
    m._starting = [time.time() - 30]
    assert m.admit()
    assert Machine(tmp_path, 700, 0, read_memory=lambda: None).admit()  # unknown is not "none"


def test_a_scan_waits_for_memory_then_runs_and_a_full_disk_refuses(fixture_settings, shop_url):
    app = create_app(fixture_settings)
    c = tenant_client(app, "a@one.test")
    runner, free = app.state.runner, [100]
    runner.machine._memory = lambda: (4000, free[0])
    ran = []
    runner._run_with_retry = lambda ctx: (ran.append(ctx.run_id), app.state.db.update_run(ctx.run_id, status="completed", finished_at=time.time()))
    body = {"target_url": shop_url, "authorization_confirmed": True}
    rid = c.post("/api/runs", json=body).json()["id"]
    time.sleep(0.5)
    run = c.get(f"/api/runs/{rid}").json()
    assert run["status"] == "queued" and not ran and any("free memory" in e["message"] for e in run["events"])
    free[0] = 3000
    end = time.time() + 6
    while not ran and time.time() < end:
        time.sleep(0.1)
    assert ran == [rid]
    free[0] = 100
    rid = c.post("/api/runs", json=body).json()["id"]
    c.post(f"/api/runs/{rid}/cancel")  # waiting scans can be cancelled
    end = time.time() + 6
    while c.get(f"/api/runs/{rid}").json()["status"] == "queued" and time.time() < end:
        time.sleep(0.1)
    assert c.get(f"/api/runs/{rid}").json()["status"] == "cancelled" and ran != [rid]
    runner.machine.min_disk_mb = 10**12
    assert c.post("/api/runs", json=body).json()["detail"]["code"] == "disk_full"


def test_only_old_pictures_are_deleted(settings, tmp_path):
    db = Database(tmp_path / "x.sqlite")
    from siteveriq.budget import BudgetLimits
    ids = [db.create_run(org_id="o", created_by="u", target_url="http://x/", origin="http://x", planner="deterministic", limits=BudgetLimits(1, 1, 0)) for _ in range(3)]
    db.update_run(ids[0], status="completed", finished_at=time.time() - 40 * 86400)
    db.update_run(ids[1], status="completed", finished_at=time.time() - 5 * 86400)
    for i in ids:
        (tmp_path / "artifacts" / i).mkdir(parents=True)
    assert forget_old_media(db, tmp_path, 30) == 1
    assert [(tmp_path / "artifacts" / i).is_dir() for i in ids] == [False, True, True] and db.get_run(ids[0])


def test_the_numbers_are_for_operators_only(settings):
    app = create_app(replace(settings, operators=("ops@me.example",)))
    assert tenant_client(app, "owner@acme.example").get("/api/machine").status_code == 404
    assert tenant_client(app, "ops@me.example", org="Ops", verify=False).get("/api/machine").status_code == 404
    app = create_app(replace(settings, operators=("ops2@me.example",)))
    got = tenant_client(app, "ops2@me.example", org="Ops2").get("/api/machine").json()
    assert got["now"]["disk_free_mb"] > 0 and got["scans"]["max_concurrent"] >= 1


def test_pictures_of_a_deleted_scan_that_are_still_in_use(tmp_path, monkeypatch):
    """Windows refuses to delete a file that is being read. It is tried again, and what stays goes at the next look."""
    db, folder = Database(tmp_path / "db.sqlite"), tmp_path / "artifacts" / ("a" * 32)
    folder.mkdir(parents=True)
    (folder / "step-1.jpg").write_bytes(b"x")
    other = tmp_path / "artifacts" / "not-a-scan"
    other.mkdir()
    real, calls = machine.shutil.rmtree, []

    def busy(path, **_):
        calls.append(path)
        if len(calls) > 2:
            real(path)
    monkeypatch.setattr(machine.shutil, "rmtree", busy)
    assert drop_media(tmp_path, "a" * 32) and len(calls) == 3
    folder.mkdir()
    monkeypatch.setattr(machine.shutil, "rmtree", lambda *_, **__: None)
    assert not drop_media(tmp_path, "a" * 32, seconds=0.2)
    monkeypatch.undo()
    assert sweep_media(db, tmp_path) == 1 and not folder.exists() and other.is_dir()
    db.close()


def test_work_in_the_background_ends_with_the_database(tmp_path, caplog):
    db = Database(tmp_path / "db.sqlite")
    worker = Caretaker(Machine(tmp_path, 100, 1), db, 30)
    worker.start()
    db.close()
    worker.join(5)
    assert not worker.is_alive() and not caplog.records
