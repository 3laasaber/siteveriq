"""Tests for Phase 4 notification system."""
from unittest.mock import patch, MagicMock
from siteveriq.notifications import notify_scan_complete, _build_summary_text


def _run():
    return {"id": "run1", "target_url": "https://example.com"}


def _summary():
    return {"total": 5, "by_severity": {"high": 2, "medium": 3}, "score": 72}


def test_build_summary_text():
    text = _build_summary_text(_run(), _summary())
    assert "example.com" in text
    assert "72" in text
    assert "High: 2" in text


def test_unknown_channel_skipped():
    results = notify_scan_complete("org1", _run(), _summary(), [{"type": "fax", "config": {}}])
    assert results[0]["status"] == "skipped"


def test_email_notification():
    with patch("siteveriq.notifications.mailer") as mock_mailer:
        results = notify_scan_complete(
            "org1", _run(), _summary(),
            [{"type": "email", "config": {"email": "admin@example.com"}}],
        )
        assert results[0]["status"] == "sent"
        mock_mailer.send.assert_called_once()
        call_kwargs = mock_mailer.send.call_args
        assert "example.com" in call_kwargs.kwargs.get("subject", "") or "example.com" in str(call_kwargs)


def test_webhook_notification():
    with patch("siteveriq.notifications.urllib.request.urlopen") as mock_open:
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_open.return_value = mock_resp
        results = notify_scan_complete(
            "org1", _run(), _summary(),
            [{"type": "webhook", "config": {"url": "https://hooks.example.com/test", "secret": "s3cret"}}],
        )
        assert results[0]["status"] == "sent"
        req = mock_open.call_args[0][0]
        assert any("ironeye-signature" in k.lower() for k in req.headers)


def test_failed_notification():
    with patch("siteveriq.notifications.mailer") as mock_mailer:
        mock_mailer.send.side_effect = Exception("SMTP error")
        results = notify_scan_complete(
            "org1", _run(), _summary(),
            [{"type": "email", "config": {"email": "admin@example.com"}}],
        )
        assert results[0]["status"] == "failed"
        assert "SMTP" in results[0]["error"]
