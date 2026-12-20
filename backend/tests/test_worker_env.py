import os
import subprocess
import sys

from siteveriq import worker_client


def test_worker_env_is_stripped_and_uses_explicit_browser_path(monkeypatch):
    captured = {}

    class FakePopen:
        def __init__(self, args, **kw):
            captured.update(kw)
            self.pid = 0
            self.stdout = iter(())
            self.stderr = iter(())
            self.stdin = None

        def poll(self):
            return 0

    monkeypatch.setenv("ANTHROPIC_API_KEY", "should-not-leak")
    monkeypatch.setenv("ANTHROPIC_API_KEY_FILE", "/run/secrets/should-not-leak")
    monkeypatch.setenv("SITEVERIQ_API_TOKEN", "should-not-leak")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", "/opt/explicit-browsers")
    monkeypatch.setattr(subprocess, "Popen", FakePopen)
    w = worker_client.WorkerProcess()
    env = captured["env"]
    assert env["PLAYWRIGHT_BROWSERS_PATH"] == "/opt/explicit-browsers"
    assert "ANTHROPIC_API_KEY" not in env and "SITEVERIQ_API_TOKEN" not in env
    assert "ANTHROPIC_API_KEY_FILE" not in env
    assert set(env) <= {"PATH", "HOME", "TMPDIR", "LANG", "PYTHONIOENCODING", "PYTHONPATH", "PLAYWRIGHT_BROWSERS_PATH"}
    assert env["HOME"] != os.path.expanduser("~")
    w._home.cleanup()


def test_default_browser_path_resolves_from_parent_home(monkeypatch):
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    if sys.platform.startswith("linux"):
        assert worker_client.browsers_path() == os.path.expanduser("~/.cache/ms-playwright")
