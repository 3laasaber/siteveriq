"""Provider-agnostic AI interface for Engine 07 enhanced Q&A.

Supports Anthropic, OpenAI, and Google as backends.  When no provider is
configured the module signals this cleanly so callers can fall back to
template-based answers.

Configuration via environment variables:
  AI_PROVIDER   = "anthropic" | "openai" | "google"  (default: none)
  AI_API_KEY    = the provider's API key
  AI_MODEL      = model id override (optional; sensible defaults per provider)

This module never imports a provider SDK at module level — only when
actually called — so the app starts fine without any SDK installed.
"""

from __future__ import annotations

import json
import os
from typing import Any


def _provider() -> str | None:
    return os.environ.get("AI_PROVIDER", "").lower().strip() or None


def _api_key() -> str | None:
    return os.environ.get("AI_API_KEY", "").strip() or None


def is_configured() -> bool:
    """Return True if an AI provider is configured and has an API key."""
    return _provider() is not None and _api_key() is not None


def _default_model(provider: str) -> str:
    return {
        "anthropic": "claude-sonnet-4-20250514",
        "openai": "gpt-4o-mini",
        "google": "gemini-2.0-flash",
    }.get(provider, "")


SYSTEM_PROMPT = (
    "You are the IronEye security owl — a helpful, concise security assistant. "
    "Answer questions about web security, vulnerabilities, headers, TLS, cookies, "
    "CSP, CORS, XSS, and other OWASP topics. When given scan findings as context, "
    "reference them specifically. Keep answers under 200 words. "
    "If you don't know, say so. Never fabricate CVE IDs or vulnerability details."
)


def ask(
    question: str,
    context: str = "",
    lang: str = "en",
) -> dict[str, Any] | None:
    """Send a question to the configured AI provider.

    Returns {"answer": str, "source": "ai", "confidence": 0.8} on success,
    or None if no provider is configured or the call fails.
    """
    provider = _provider()
    api_key = _api_key()
    if not provider or not api_key:
        return None

    model = os.environ.get("AI_MODEL", "").strip() or _default_model(provider)
    lang_note = " Answer in Arabic." if lang == "ar" else ""

    user_msg = question
    if context:
        user_msg = f"Context from scan:\n{context}\n\nQuestion: {question}"

    try:
        if provider == "anthropic":
            return _ask_anthropic(api_key, model, user_msg, lang_note)
        elif provider == "openai":
            return _ask_openai(api_key, model, user_msg, lang_note)
        elif provider == "google":
            return _ask_google(api_key, model, user_msg, lang_note)
        else:
            return None
    except Exception:
        return None


def _ask_anthropic(api_key: str, model: str, user_msg: str, lang_note: str) -> dict | None:
    from urllib.request import urlopen, Request

    payload = json.dumps({
        "model": model,
        "max_tokens": 512,
        "system": SYSTEM_PROMPT + lang_note,
        "messages": [{"role": "user", "content": user_msg}],
    }).encode()

    req = Request(
        "https://api.anthropic.com/v1/messages",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    with urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())

    text = ""
    for block in data.get("content", []):
        if block.get("type") == "text":
            text += block["text"]

    return {"answer": text.strip(), "source": "ai", "confidence": 0.8} if text else None


def _ask_openai(api_key: str, model: str, user_msg: str, lang_note: str) -> dict | None:
    from urllib.request import urlopen, Request

    payload = json.dumps({
        "model": model,
        "max_tokens": 512,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT + lang_note},
            {"role": "user", "content": user_msg},
        ],
    }).encode()

    req = Request(
        "https://api.openai.com/v1/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())

    text = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    return {"answer": text.strip(), "source": "ai", "confidence": 0.8} if text else None


def _ask_google(api_key: str, model: str, user_msg: str, lang_note: str) -> dict | None:
    from urllib.request import urlopen, Request

    payload = json.dumps({
        "contents": [{"parts": [{"text": SYSTEM_PROMPT + lang_note + "\n\n" + user_msg}]}],
    }).encode()

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    req = Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())

    candidates = data.get("candidates", [])
    if candidates:
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts)
        return {"answer": text.strip(), "source": "ai", "confidence": 0.8} if text else None
    return None
