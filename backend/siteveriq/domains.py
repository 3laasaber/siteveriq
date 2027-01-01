"""Domain ownership verification.

An organization may run QA only against hosts it has proven it controls, by either:

* DNS: a TXT record at ``_siteveriq.<domain>`` whose value is ``siteveriq-verify=<token>``; or
* HTTP: ``/.well-known/siteveriq-verify.txt`` on the domain whose body is the token.

A verified domain covers exactly that canonical hostname: never its subdomains or its parent, and only
for the organization that proved it. A proof is valid for SITEVERIQ_DOMAIN_PROOF_TTL_DAYS (30 by
default); after that, or as soon as a re-check fails, the hostname is unverified again. Runs and
monitors re-check this when they are dispatched and before every step. The HTTP check goes through the same
SSRF rules as runs (``scope.validate_target``), connects only to the validated address, follows no
redirects and reads at most a few hundred bytes. Hosts listed in SITEVERIQ_ALLOWED_PRIVATE_TARGETS are
operator-approved local fixtures; they are exempt from verification but can still be verified (for tests).
"""

from __future__ import annotations

import http.client
import ipaddress
import re
import secrets
import socket
import ssl
from dataclasses import dataclass
from typing import Callable, Iterable
from urllib.parse import urlsplit

from .config import Settings
from .scope import ScopeError, validate_target

TXT_PREFIX = "_siteveriq"
TXT_VALUE = "siteveriq-verify="
HTTP_PATH = "/.well-known/siteveriq-verify.txt"
MAX_BODY = 512
LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


class DomainError(ValueError):
    """User-facing domain problem; the message is safe to show."""


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    detail: str


def new_token() -> str:
    return secrets.token_urlsafe(24)


def is_local_name(host: str) -> bool:
    return host in ("localhost",) or host.endswith((".localhost", ".internal", ".local"))


def is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def fixture_port(host: str, settings: Settings) -> int | None:
    """Port of an operator-approved local fixture on this host, if any."""
    for entry in settings.allowed_private_targets:
        h, _, port = entry.rpartition(":")
        if h.strip("[]") == host and port.isdigit():
            return int(port)
    return None


def address_of(url: str) -> str | None:
    """host:port, as the list of approved private targets writes it."""
    try:
        p = urlsplit(url.strip())
        host, port = (p.hostname or "").lower().rstrip("."), p.port or (443 if p.scheme.lower() == "https" else 80)
    except ValueError:
        return None
    return (f"[{host}]:{port}" if ":" in host else f"{host}:{port}") if host else None


def normalize_domain(value: str, settings: Settings) -> str:
    """Accept a hostname or URL; return the lowercase ASCII (IDNA) hostname, or raise DomainError."""
    if not isinstance(value, str) or not value.strip():
        raise DomainError("Enter a domain, for example example.com.")
    raw = value.strip()
    if len(raw) > 300:
        raise DomainError("Domain is too long.")
    host = urlsplit(raw if "://" in raw else f"//{raw}").hostname or ""
    host = host.rstrip(".").lower()
    if not host:
        raise DomainError("Enter a domain, for example example.com.")
    if fixture_port(host, settings) is not None:
        return host
    if is_ip(host):
        raise DomainError("Verify a domain name, not an IP address.")
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise DomainError("That is not a valid domain name.") from exc
    labels = host.split(".")
    if len(host) > 253 or len(labels) < 2 or not all(LABEL.match(lbl) for lbl in labels):
        raise DomainError("That is not a valid domain name.")
    if labels[-1] in ("localhost", "internal", "local", "test", "invalid", "example") or labels[-1].isdigit():
        raise DomainError("Local, internal and reserved names cannot be verified.")
    return host


def canonical_host(host: str) -> str:
    """Lowercase ASCII hostname without a trailing dot (IDNA-encoded when needed); '' if invalid."""
    host = (host or "").strip().rstrip(".").lower()
    try:
        return host.encode("idna").decode("ascii") if host and not host.isascii() else host
    except UnicodeError:
        return ""


def covers(verified: Iterable[str], host: str) -> bool:
    """True only for an exact match with a verified hostname (subdomains need their own proof)."""
    host = canonical_host(host)
    return bool(host) and host in {canonical_host(d) for d in verified}


def txt_name(domain: str) -> str:
    return f"{TXT_PREFIX}.{domain}"


def instructions(domain: str, token: str, settings: Settings) -> dict:
    port = fixture_port(domain, settings)
    base = f"http://{domain}:{port}" if port else f"https://{domain}"
    return {
        "dns": {"type": "TXT", "name": txt_name(domain), "value": f"{TXT_VALUE}{token}"},
        "http": {"url": base + HTTP_PATH, "body": token},
    }


# ---------- DNS ----------
def resolve_txt(name: str) -> list[str]:
    import dns.exception
    import dns.resolver

    try:
        answer = dns.resolver.resolve(name, "TXT", lifetime=5.0)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    except dns.exception.DNSException as exc:
        raise DomainError("The DNS lookup failed. Try again in a few minutes.") from exc
    out = []
    for rr in answer:
        out.append(b"".join(rr.strings).decode("utf-8", "replace"))
    return out


def check_dns(domain: str, token: str, txt_resolver: Callable[[str], list[str]] = resolve_txt) -> CheckResult:
    try:
        values = txt_resolver(txt_name(domain))
    except DomainError as exc:
        return CheckResult(False, str(exc))
    expected = f"{TXT_VALUE}{token}"
    if any(v.strip() == expected for v in values):
        return CheckResult(True, f"TXT record found at {txt_name(domain)}.")
    if values:
        return CheckResult(False, f"{txt_name(domain)} has TXT records, but none match the expected value.")
    return CheckResult(False, f"No TXT record found at {txt_name(domain)}. DNS changes can take a while to appear.")


# ---------- HTTP ----------
def fetch_pinned(url: str, settings: Settings, timeout: float = 8.0) -> tuple[int, bytes]:
    """GET a URL after SSRF validation, connecting only to the validated address; no redirects."""
    target = validate_target(url, settings)
    addr = target.addresses[0]
    sock = socket.create_connection((addr, target.port), timeout=timeout)
    try:
        if target.scheme == "https":
            ctx = ssl.create_default_context()
            sock = ctx.wrap_socket(sock, server_hostname=target.host)
            conn: http.client.HTTPConnection = http.client.HTTPSConnection(target.host, target.port, timeout=timeout)
        else:
            conn = http.client.HTTPConnection(target.host, target.port, timeout=timeout)
        conn.sock = sock
        path = urlsplit(target.url).path or "/"
        conn.request("GET", path, headers={"User-Agent": "SiteVeriq-Verification/1", "Accept": "text/plain"})
        resp = conn.getresponse()
        body = resp.read(MAX_BODY + 1)
        return resp.status, body
    finally:
        sock.close()


def check_http(domain: str, token: str, settings: Settings,
               fetch: Callable[[str, Settings], tuple[int, bytes]] = fetch_pinned) -> CheckResult:
    port = fixture_port(domain, settings)
    urls = [f"http://{domain}:{port}{HTTP_PATH}"] if port else [f"https://{domain}{HTTP_PATH}", f"http://{domain}{HTTP_PATH}"]
    problems = []
    for url in urls:
        try:
            status, body = fetch(url, settings)
        except ScopeError as exc:
            problems.append(f"{url}: {exc}")
            continue
        except (OSError, http.client.HTTPException) as exc:
            problems.append(f"{url}: could not connect ({exc.__class__.__name__}).")
            continue
        if status != 200:
            problems.append(f"{url}: HTTP {status} (redirects are not followed).")
            continue
        if len(body) > MAX_BODY:
            problems.append(f"{url}: the file is larger than expected.")
            continue
        if body.decode("utf-8", "replace").strip() == token:
            return CheckResult(True, f"Verification file found at {url}.")
        problems.append(f"{url}: the file does not contain the expected token.")
    return CheckResult(False, " ".join(problems))
