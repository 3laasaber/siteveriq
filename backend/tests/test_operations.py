"""Backups that restore, and a start-up check that refuses unsafe public settings."""

import pytest

from siteveriq import backup
from siteveriq.api import create_app
from siteveriq.config import load_settings
from siteveriq.preflight import main as preflight_main, problems

from .conftest import PASSWORD, CSRF, tenant_client


def test_backup_of_a_running_service_restores(settings, tmp_path):
    app = create_app(settings)
    tenant_client(app, "a@one.test")
    (settings.data_dir / "artifacts" / "r1").mkdir(parents=True)
    (settings.data_dir / "artifacts" / "r1" / "step-001.jpg").write_bytes(b"picture")
    archive = backup.create(settings.data_dir, tmp_path / "backups")
    target = tmp_path / "restored"
    backup.restore(archive, target)
    assert (target / "artifacts" / "r1" / "step-001.jpg").read_bytes() == b"picture"

    from dataclasses import replace
    from fastapi.testclient import TestClient
    c = TestClient(create_app(replace(settings, data_dir=target)), headers=CSRF)
    assert c.post("/api/auth/login", json={"email": "a@one.test", "password": PASSWORD}).status_code == 200
    with pytest.raises(SystemExit):  # never over existing data
        backup.restore(archive, target)


def test_old_backups_are_pruned(settings, tmp_path):
    create_app(settings)
    for day in range(1, 5):
        (tmp_path / f"ironeye-2020010{day}-000000.tar.gz").write_bytes(b"")
    (tmp_path / "notes.txt").write_text("mine")
    newest = backup.create(settings.data_dir, tmp_path, keep=2)
    assert sorted(p.name for p in tmp_path.glob("ironeye-*")) == ["ironeye-20200104-000000.tar.gz", newest.name]
    assert (tmp_path / "notes.txt").exists()


GOOD = {"SITEVERIQ_PUBLIC_URL": "https://qa.example", "SITEVERIQ_CORS_ORIGINS": "https://qa.example",
        "SITEVERIQ_COOKIE_SECURE": "true", "SITEVERIQ_MAIL_BACKEND": "smtp", "SITEVERIQ_SMTP_HOST": "smtp.example",
        "SITEVERIQ_MAIL_FROM": "qa@qa.example"}


@pytest.mark.parametrize("change, expected", [
    ({}, None),
    ({"SITEVERIQ_PUBLIC_URL": "http://qa.example"}, "SITEVERIQ_PUBLIC_URL"),
    ({"SITEVERIQ_COOKIE_SECURE": "false"}, "SITEVERIQ_COOKIE_SECURE"),
    ({"SITEVERIQ_MAIL_BACKEND": "outbox"}, "SITEVERIQ_MAIL_BACKEND"),
    ({"SITEVERIQ_SMTP_HOST": ""}, "SITEVERIQ_SMTP_HOST"),
    ({"SITEVERIQ_DEV_OUTBOX": "true"}, "SITEVERIQ_DEV_OUTBOX"),
    ({"SITEVERIQ_ALLOWED_PRIVATE_TARGETS": "127.0.0.1:8100"}, "SITEVERIQ_ALLOWED_PRIVATE_TARGETS"),
    ({"SITEVERIQ_SHOWCASE": "true"}, "SITEVERIQ_SHOWCASE"),
    ({"SITEVERIQ_REQUIRE_DOMAIN_VERIFICATION": "false"}, "SITEVERIQ_REQUIRE_DOMAIN_VERIFICATION"),
    ({"SITEVERIQ_DEV_WINDOWS_WORKER": "1"}, "SITEVERIQ_DEV_WINDOWS_WORKER"),
])
def test_preflight(settings, monkeypatch, change, expected):
    for name in ("SITEVERIQ_DEV_WINDOWS_WORKER", "SITEVERIQ_SMTP_USER", "SITEVERIQ_DEV_OUTBOX"):
        monkeypatch.delenv(name, raising=False)
    for k, v in {**GOOD, **change}.items():
        monkeypatch.setenv(k, v)
    found = problems(load_settings())
    assert found == [] if expected is None else any(expected in p for p in found)


@pytest.mark.parametrize("url,code", [("http://localhost:3000", 0), ("https://ironeye.example", 1)])
def test_local_mode_is_refused_on_a_public_address(monkeypatch, url, code):
    monkeypatch.setenv("SITEVERIQ_LOCAL_MODE", "true")
    monkeypatch.setenv("SITEVERIQ_PUBLIC_URL", url)
    assert preflight_main() == code
