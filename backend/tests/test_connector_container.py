"""The connector as it is delivered: its own container, started by its own compose file, with real time, next to a dashboard that goes away.

Needs Docker, so it runs only when SITEVERIQ_TEST_CONTAINER=1 is set (CI sets it in the job "connector")."""

import json
import os
import re
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import pytest

from labs.edge import TOKEN, create_app as stand_in
from siteveriq.api import create_app
from siteveriq.connector import watch

from .conftest import tenant_client
from .test_connector import Served, site
from .test_edge import prove

pytestmark = pytest.mark.skipif(os.environ.get("SITEVERIQ_TEST_CONTAINER") != "1", reason="needs Docker")
HERE = Path(__file__).parents[2] / "deploy" / "connector"


def test_from_enrolment_to_removal_without_the_dashboard_in_between(settings, tmp_path):
    origin = Served(site())
    edge = Served(stand_in(f"http://127.0.0.1:{origin.port}"))
    app = create_app(replace(settings, allowed_private_targets=[f"127.0.0.1:{edge.port}"]))
    dash = Served(app)
    owner = tenant_client(app, "owner@acme.example")
    prove(app, owner)
    token = tmp_path / "token"
    token.write_text(TOKEN)
    token.chmod(0o644)
    (tmp_path / "connector.env").write_text("\n".join([
        f"IRONEYE_SERVER=http://127.0.0.1:{dash.port}", f"IRONEYE_SITE=http://127.0.0.1:{edge.port}/", f"IRONEYE_HEALTH=http://127.0.0.1:{origin.port}/health", "IRONEYE_JOURNEYS=/cart,/checkout",
        "IRONEYE_MODE=guard", "IRONEYE_ALLOW=frame", f"IRONEYE_PROVIDER_API=http://127.0.0.1:{edge.port}/client/v4", "IRONEYE_PROVIDER_TOKEN_FILE=/run/token"]))
    # The delivered file, with the two things a test needs: the network of this computer, and where the test's own files are.
    (tmp_path / "compose.yml").write_text((HERE / "compose.yml").read_text().replace("env_file: connector.env", f"env_file: {tmp_path}/connector.env\n    network_mode: host")
                                          .replace('"state:/data"', f'"state:/data", "{token}:/run/token:ro"').replace("context: ../..", f"context: {HERE.parents[1]}"))
    dc = ["docker", "compose", "-p", f"iyetest{os.getpid()}", "-f", str(tmp_path / "compose.yml")]

    def run(*a, **k):
        return subprocess.run([*dc, *a], capture_output=True, text=True, timeout=120, **k)

    def until(what, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if got := what():
                return got
            time.sleep(0.5)
        raise AssertionError(f"not within {seconds} s: {what.__name__ if hasattr(what, '__name__') else what}\n{run('logs').stdout[-3000:]}")
    try:
        if os.environ.get("SITEVERIQ_BUILD_CONTAINER") == "1":
            assert (b := run("build")).returncode == 0, b.stderr
        code = owner.post("/api/connectors/codes", json={"host": "127.0.0.1"}).json()["code"]
        got = run("run", "--rm", "-T", "connector", "enrol", input=code + "\n")
        assert got.returncode == 0 and "Connected" in got.stdout, got.stderr
        id_ = owner.get("/api/connectors").json()["connectors"][0]["id"]
        assert owner.put(f"/api/connectors/{id_}/settings", json={"interval_s": 30, "fail_after": 2, "recover_after": 1, "cooldown_s": 0}).status_code == 200
        assert watch.Settings.LIMITS["interval_s"][0] == 30  # the real lower limit: the test lives with it
        assert run("up", "-d").returncode == 0
        cid = run("ps", "-q", "connector").stdout.strip()
        box = json.loads(subprocess.run(["docker", "inspect", cid], capture_output=True, text=True).stdout)[0]
        h = box["HostConfig"]
        assert (h["ReadonlyRootfs"], h["Privileged"], h["CapDrop"], h["Memory"], h["RestartPolicy"]["Name"]) == (True, False, ["ALL"], 96 * 2**20, "unless-stopped")
        assert box["Config"]["User"] == "10001:10001" and not h["PortBindings"] and not any("docker.sock" in m["Source"] for m in box["Mounts"])

        def shown():
            return owner.get(f"/api/connectors/{id_}").json()
        until(lambda: shown()["monitor"] == "running", 30)
        dash.stop()  # nobody is there: no dashboard, no laptop
        del origin.app.state.headers["x-frame-options"]
        until(lambda: "opened: header:x-frame-options" in run("logs").stdout, 110)
        assert subprocess.run(["docker", "kill", cid], capture_output=True).returncode == 0 and run("up", "-d").returncode == 0
        dash.start()
        until(lambda: [e["key"] for e in shown()["events"] if e["kind"] == "opened"] == ["header:x-frame-options"], 50)
        until(lambda: shown()["proposals"] and shown()["proposals"][0]["possible"], 40)
        assert owner.post(f"/api/connectors/{id_}/changes", json={"measure": "frame"}).status_code == 201
        until(lambda: shown()["policy"] == "verified", 60)
        assert len(edge.app.state.ruleset["rules"]) == 1
        used = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", cid], capture_output=True, text=True).stdout
        assert float(re.match(r"([\d.]+)MiB", used)[1]) < 64, used
        assert run("exec", "-T", "connector", "python", "-m", "ironeye_connector", "health").returncode == 0
        assert owner.delete(f"/api/connectors/{id_}").status_code == 200
        until(lambda: edge.app.state.ruleset["rules"] == [], 50)
        until(lambda: "It does nothing any more" in run("logs").stdout, 20)
        logs = run("logs").stdout
        again = json.loads(subprocess.run(["docker", "inspect", cid], capture_output=True, text=True).stdout)[0]
        assert again["State"]["Running"] and again["RestartCount"] == 0  # Docker does not start it over and over
        code = owner.post("/api/connectors/codes", json={"host": "127.0.0.1"}).json()["code"]
        got = run("run", "--rm", "-T", "connector", "enrol", input=code + "\n")
        assert got.returncode == 0, got.stderr
        assert TOKEN not in logs and code not in logs
    finally:
        run("down", "-v", "--timeout", "5")
        for x in (dash, edge, origin):
            x.stop()


def test_alone_it_remembers_an_outage_over_a_kill_and_talks_to_nobody(tmp_path):
    """The customer's own machine that is always on: no dashboard anywhere, and the container can reach nothing but the site."""
    name = f"iyealone{os.getpid()}"
    page = ("import http.server as h, pathlib\nclass P(h.BaseHTTPRequestHandler):\n def do_GET(s):\n  s.send_response(503 if pathlib.Path('/tmp/down').exists() else 200); s.end_headers(); s.wfile.write(b'shop')\n"
            "h.HTTPServer(('', 8080), P).serve_forever()")

    def docker(*a, ok=True):
        r = subprocess.run(["docker", *a], capture_output=True, text=True, timeout=120)
        assert r.returncode == 0 or not ok, r.stderr
        return r.stdout

    def until(what, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if what():
                return
            time.sleep(0.5)
        raise AssertionError(docker("logs", name, ok=False))
    try:
        docker("network", "create", "--internal", name)  # no way out of this computer
        docker("run", "-d", "--name", f"{name}-site", "--network", name, "--network-alias", "shop", "--entrypoint", "python", "ironeye-connector:0.1.0", "-c", page)
        docker("run", "-d", "--name", name, "--network", name, "--read-only", "--cap-drop", "ALL", "-v", f"{name}:/data", "-e", "IRONEYE_SITE=http://shop:8080/",
               "ironeye-connector:0.1.0", "run")
        until(lambda: "Alone: nobody is told" in docker("logs", name), 20)
        # Looks are a minute apart, which only a server could change. The file is edited as if one had, while the program is stopped.
        docker("kill", name)
        docker("run", "--rm", "--network", "none", "-v", f"{name}:/data", "--entrypoint", "python", "ironeye-connector:0.1.0", "-c",
               "import json; p='/data/connector.json'; d=json.load(open(p)); d['settings']={'interval_s':30,'fail_after':2,'recover_after':1,'cooldown_s':0}; json.dump(d,open(p,'w'))")
        docker("exec", f"{name}-site", "touch", "/tmp/down")
        docker("start", name)
        until(lambda: "opened: site" in docker("logs", name), 60)
        docker("kill", name)
        docker("start", name)
        docker("exec", f"{name}-site", "rm", "/tmp/down")
        until(lambda: "recovered: site" in docker("logs", name), 60)
        told = docker("exec", name, "python", "-m", "ironeye_connector", "history").splitlines()
        assert [x.split("UTC  ")[1].split(" ")[0:2] for x in told] == [["opened:", "site"], ["recovered:", "site"]], told
        assert docker("logs", name).count("opened: site") == 1
    finally:
        docker("rm", "-f", name, f"{name}-site", ok=False)
        docker("volume", "rm", name, ok=False)
        docker("network", "rm", name, ok=False)
