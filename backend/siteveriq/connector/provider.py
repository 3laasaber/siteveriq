"""The four calls of Cloudflare's v4 API that one header rule needs (https://developers.cloudflare.com/api/)."""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PHASE = "http_response_headers_transform"


class ProviderError(Exception):
    """`refused`: the token does not (or no longer) allow it. `unreachable`: nobody knows whether the call arrived."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None  # the token goes to the configured address only


class Provider:
    def __init__(self, base: str, token_file: str, timeout: float = 15.0):
        self.base, self.token_file, self.timeout = base, token_file, timeout
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect).open

    def call(self, method: str, path: str, body: dict | None = None, missing_ok: bool = False):
        try:
            token = Path(self.token_file).read_text("utf-8").strip()
        except OSError as exc:
            raise ProviderError("refused", f"The file with the provider's token cannot be read ({exc.__class__.__name__}).") from None
        if not re.fullmatch(r"[A-Za-z0-9_\-]{20,200}", token):
            raise ProviderError("refused", "The file with the provider's token does not hold a token.")
        req = urllib.request.Request(self.base + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        try:
            with self._open(req, timeout=self.timeout) as r:
                raw, status = r.read(2_000_000), r.status
        except urllib.error.HTTPError as exc:
            raw, status = exc.read(100_000), exc.code
        except (OSError, http.client.HTTPException) as exc:
            raise ProviderError("unreachable", f"The provider did not answer ({exc.__class__.__name__}).") from None
        if status == 404 and missing_ok:
            return None
        if status == 204:
            return {}
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        if status >= 400 or not isinstance(data, dict) or not data.get("success"):
            why = "; ".join(str(e.get("message", ""))[:200] for e in (data.get("errors") if isinstance(data, dict) else None) or [] if isinstance(e, dict)) or f"HTTP {status}"
            raise ProviderError("refused" if status in (401, 403) else "unreachable" if status >= 500 else "error", f"The provider answered: {why}")
        return data.get("result")

    def zone_for(self, host: str) -> str:
        labels = host.split(".")
        for i in range(max(1, len(labels) - 1)):
            name = ".".join(labels[i:])
            for z in self.call("GET", f"/zones?{urllib.parse.urlencode({'name': name})}") or []:
                if z.get("name") == name and z.get("status") == "active" and re.fullmatch(r"[0-9a-f]{32}", str(z.get("id"))):
                    return z["id"]
        raise ProviderError("refused", f"This token sees no active zone for {host}.")

    def rules(self, zone: str) -> dict:
        return self.call("GET", f"/zones/{zone}/rulesets/phases/{PHASE}/entrypoint", missing_ok=True) or {}

    def add(self, zone: str, rule: dict) -> None:
        entry = self.rules(zone)
        if not entry:
            self.call("POST", f"/zones/{zone}/rulesets", {"name": "default", "kind": "zone", "phase": PHASE, "rules": [rule]})
            return
        path = f"/zones/{zone}/rulesets/{entry['id']}/rules"
        self.call("POST", path + "?dry_run=true", rule)  # checked by the provider, changing nothing
        self.call("POST", path, rule)

    def remove(self, zone: str, ruleset: str, rule: str) -> None:
        self.call("DELETE", f"/zones/{zone}/rulesets/{ruleset}/rules/{rule}", missing_ok=True)
