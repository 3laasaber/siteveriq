"""One GET with a hard limit on time and size. Redirects are not followed."""

from __future__ import annotations

import http.client
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit

MAX_BODY = 64 * 1024
AGENT = "IronEye-Connector/1 (check by the owner of this site)"


def get(url: str, timeout: float = 10.0, deadline_s: float = 15.0, cafile: str | None = None) -> dict:
    """What a visitor would get. Network problems are part of the answer, never an exception. `body` stays on this computer."""
    out: dict = {"ok": False, "status": None, "ms": None, "headers": {}, "error": None, "tls_days": None, "body": b""}
    p = urlsplit(url)
    began, over, held = time.monotonic(), threading.Event(), {}

    def cut() -> None:  # a server that sends one byte at a time must not hold the check open
        over.set()
        if s := held.get("sock"):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    timer = threading.Timer(deadline_s, cut)
    timer.daemon = True
    timer.start()
    sock = None
    try:
        port = p.port or (443 if p.scheme == "https" else 80)
        sock = held["sock"] = socket.create_connection((p.hostname, port), timeout=min(timeout, deadline_s))
        if p.scheme == "https":
            sock = held["sock"] = ssl.create_default_context(cafile=cafile).wrap_socket(sock, server_hostname=p.hostname)
            cert = sock.getpeercert() or {}
            if cert.get("notAfter"):
                out["tls_days"] = int((ssl.cert_time_to_seconds(cert["notAfter"]) - time.time()) // 86400)
        conn = http.client.HTTPConnection(p.hostname, port, timeout=timeout)
        conn.sock = sock
        conn.request("GET", (p.path or "/") + (f"?{p.query}" if p.query else ""), headers={"Host": p.netloc, "User-Agent": AGENT, "Accept": "*/*", "Connection": "close"})
        r = conn.getresponse()
        body = r.read(MAX_BODY)
        out |= {"status": r.status, "headers": {k.lower(): v[:500] for k, v in r.getheaders()}, "ok": r.status < 500, "body": body}
    except ssl.SSLCertVerificationError as exc:
        out["error"] = f"certificate: {exc.verify_message or 'not trusted'}"[:200]
    except (OSError, http.client.HTTPException, ValueError) as exc:
        out["error"] = exc.__class__.__name__
    finally:
        timer.cancel()
        if sock is not None:
            sock.close()
    out["ms"] = round((time.monotonic() - began) * 1000)
    if over.is_set():  # what was read before the cut is no observation
        out |= {"ok": False, "status": None, "headers": {}, "error": "deadline", "body": b""}
    return out
