"""Phase 4 — Notification system for scan events.

Supports email, webhook, Discord, and Slack notifications.
Each channel is configured per-organization in the database.
"""

from __future__ import annotations

import json
import logging
import urllib.request
from typing import Any

from siteveriq import mailer

log = logging.getLogger(__name__)


def notify_scan_complete(
    org_id: str,
    run: dict,
    findings_summary: dict,
    channels: list[dict],
) -> list[dict]:
    """Send notifications for a completed scan.

    channels: list of {type, config} from org notification settings.
    Returns list of {channel, status, error?}.
    """
    results = []
    for ch in channels:
        try:
            ch_type = ch.get("type", "")
            config = ch.get("config", {})
            if ch_type == "email":
                _send_email(config, run, findings_summary)
            elif ch_type == "webhook":
                _send_webhook(config, run, findings_summary)
            elif ch_type == "discord":
                _send_discord(config, run, findings_summary)
            elif ch_type == "slack":
                _send_slack(config, run, findings_summary)
            else:
                results.append({"channel": ch_type, "status": "skipped", "error": f"unknown type: {ch_type}"})
                continue
            results.append({"channel": ch_type, "status": "sent"})
        except Exception as e:
            log.warning("notification %s failed: %s", ch.get("type"), e)
            results.append({"channel": ch.get("type", "?"), "status": "failed", "error": str(e)})
    return results


def _build_summary_text(run: dict, summary: dict) -> str:
    target = run.get("target_url", "unknown")
    total = summary.get("total", 0)
    by_sev = summary.get("by_severity", {})
    score = summary.get("score", "?")
    lines = [
        f"Scan complete: {target}",
        f"Score: {score}/100",
        f"Findings: {total} total",
    ]
    for sev in ("critical", "high", "medium", "low", "info"):
        count = by_sev.get(sev, 0)
        if count:
            lines.append(f"  {sev.title()}: {count}")
    return "\n".join(lines)


def _send_email(config: dict, run: dict, summary: dict) -> None:
    to_addr = config.get("email")
    if not to_addr:
        raise ValueError("email address not configured")
    subject = f"IronEye scan complete: {run.get('target_url', 'unknown')}"
    body = _build_summary_text(run, summary)
    mailer.send(to=to_addr, subject=subject, body=body)


def _send_webhook(config: dict, run: dict, summary: dict) -> None:
    url = config.get("url")
    if not url:
        raise ValueError("webhook URL not configured")
    secret = config.get("secret", "")
    payload = json.dumps({
        "event": "scan.complete",
        "run_id": run.get("id"),
        "target": run.get("target_url"),
        "summary": summary,
    }).encode()
    headers = {"Content-Type": "application/json"}
    if secret:
        import hmac, hashlib
        sig = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
        headers["X-IronEye-Signature"] = f"sha256={sig}"
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"webhook returned {resp.status}")


def _send_discord(config: dict, run: dict, summary: dict) -> None:
    webhook_url = config.get("webhook_url")
    if not webhook_url:
        raise ValueError("Discord webhook URL not configured")
    text = _build_summary_text(run, summary)
    target = run.get("target_url", "unknown")
    total = summary.get("total", 0)
    score = summary.get("score", "?")
    by_sev = summary.get("by_severity", {})
    color = 0x00FF00 if total == 0 else (0xFF0000 if by_sev.get("critical", 0) or by_sev.get("high", 0) else 0xFFA500)
    payload = json.dumps({
        "embeds": [{
            "title": f"Scan Complete: {target}",
            "description": text,
            "color": color,
            "fields": [
                {"name": "Score", "value": str(score), "inline": True},
                {"name": "Findings", "value": str(total), "inline": True},
            ],
        }]
    }).encode()
    req = urllib.request.Request(webhook_url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"Discord webhook returned {resp.status}")


def _send_slack(config: dict, run: dict, summary: dict) -> None:
    webhook_url = config.get("webhook_url")
    if not webhook_url:
        raise ValueError("Slack webhook URL not configured")
    text = _build_summary_text(run, summary)
    payload = json.dumps({"text": text}).encode()
    req = urllib.request.Request(webhook_url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"Slack webhook returned {resp.status}")
