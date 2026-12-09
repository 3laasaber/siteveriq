"""Accounts and sessions: standard-library crypto only (no extra services or dependencies).

- Passwords: scrypt (N=2**14, r=8, p=1, 16-byte salt), verified in constant time.
- Sessions: 256-bit random tokens. Only their SHA-256 is stored, so a database leak
  does not yield usable cookies.
- Login throttling: failures are counted per email and per client address in memory.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import deque

SCRYPT_N, SCRYPT_R, SCRYPT_P, SCRYPT_DKLEN = 2**14, 8, 1, 32
MIN_PASSWORD, MAX_PASSWORD = 10, 256
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,189}\.[^@\s]{2,63}$")


class AuthError(ValueError):
    """Input rejected before any account lookup (safe to show to the caller)."""


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=SCRYPT_DKLEN)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, dk = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = _unb64(dk)
        got = hashlib.scrypt(password.encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), dklen=len(expected))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, expected)


# Verifying against this keeps the response time of "unknown email" close to "wrong password".
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def burn_password_check(password: str) -> None:
    verify_password(password, _DUMMY_HASH)


def new_session_token() -> tuple[str, str]:
    """Return (token for the cookie, hash to store)."""
    token = secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalize_email(email: str) -> str:
    e = (email or "").strip().lower()
    if len(e) > 254 or not EMAIL_RE.match(e):
        raise AuthError("Enter a valid email address.")
    return e


def check_password_policy(password: str) -> None:
    if not isinstance(password, str) or not (MIN_PASSWORD <= len(password) <= MAX_PASSWORD):
        raise AuthError(f"Password must be {MIN_PASSWORD} to {MAX_PASSWORD} characters.")
    if password.strip() != password or len(set(password)) < 4:
        raise AuthError("Password is too simple.")


def clean_name(value: str, field: str, max_len: int = 80) -> str:
    v = " ".join((value or "").split())
    if not (1 <= len(v) <= max_len) or any(ord(ch) < 32 for ch in v):
        raise AuthError(f"{field} must be 1 to {max_len} characters.")
    return v


class LoginThrottle:
    """Sliding-window failure counter. In-memory: resets on restart, enough for one process."""

    def __init__(self, max_failures: int = 10, window_s: float = 900.0):
        self.max_failures, self.window_s = max_failures, window_s
        self._fail: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        q = self._fail.setdefault(key, deque())
        while q and now - q[0] > self.window_s:
            q.popleft()
        return q

    def blocked(self, *keys: str) -> bool:
        now = time.monotonic()
        with self._lock:
            return any(len(self._recent(k, now)) >= self.max_failures for k in keys)

    def failure(self, *keys: str) -> None:
        now = time.monotonic()
        with self._lock:
            for k in keys:
                self._recent(k, now).append(now)

    def success(self, *keys: str) -> None:
        with self._lock:
            for k in keys:
                self._fail.pop(k, None)
