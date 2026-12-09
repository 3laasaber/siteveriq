import socket
import threading
import time
from dataclasses import replace

import pytest
import uvicorn

from siteveriq.config import load_settings


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def shop_url():
    from demo_shop.app import create_app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="error",
                                          timeout_graceful_shutdown=1))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(timeout=5)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    for k in ("SITEVERIQ_AI_PROVIDER", "ANTHROPIC_API_KEY", "SITEVERIQ_API_TOKEN", "SITEVERIQ_ALLOWED_PRIVATE_TARGETS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("SITEVERIQ_DATA_DIR", str(tmp_path / "data"))
    return load_settings()


@pytest.fixture
def fixture_settings(settings, shop_url):
    hostport = shop_url.split("//")[1]
    return replace(settings, allowed_private_targets=[hostport])
