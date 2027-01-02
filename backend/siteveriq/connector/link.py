"""The only way to IronEye: signed HTTPS requests that this side begins. Nothing ever connects to the connector."""

from __future__ import annotations

import http.client
import json
import ssl
import urllib.error
import urllib.request

from . import PROTOCOL, VERSION

MAX_ANSWER = 256 * 1024


class Refused(Exception):
    """IronEye does not know this connector any more, or never did."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


class Offline(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Link:
    def __init__(self, server: str, cafile: str | None = None, timeout: float = 20.0):
        self.server, self.timeout = server, timeout
        self._open = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=cafile))).open

    def post(self, path: str, body: dict, token: str | None = None) -> dict:
        head = {"Content-Type": "application/json", "User-Agent": f"IronEye-Connector/{VERSION}", "X-Requested-With": "siteveriq"}
        if token:
            head["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(self.server + path, method="POST", data=json.dumps({"protocol": PROTOCOL, "version": VERSION, **body}).encode(), headers=head)
        try:
            with self._open(req, timeout=self.timeout) as r:
                got = json.loads(r.read(MAX_ANSWER))
        except urllib.error.HTTPError as exc:
            try:
                d = json.loads(exc.read(10_000)).get("detail")
            except (ValueError, AttributeError, OSError):
                d = None
            d = d if isinstance(d, dict) else {}
            if exc.code in (400, 401, 403, 404, 409, 422) and isinstance(d.get("code"), str):  # only an answer of IronEye itself counts
                raise Refused(d["code"][:40], str(d.get("message", ""))[:300]) from None
            raise Offline(f"HTTP {exc.code}") from None
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise Offline(exc.__class__.__name__) from None
        if not isinstance(got, dict):
            raise Offline("no answer that can be read")
        return got
