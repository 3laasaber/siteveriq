"""Target validation, SSRF defense and request scope enforcement.

These checks are enforced in code, never delegated to an AI prompt:

* only http/https, no credentials in URLs, only allowed ports;
* the host must resolve, and *every* resolved address must be publicly
  routable unless the exact host:port is in SITEVERIQ_ALLOWED_PRIVATE_TARGETS;
* the browser worker pins DNS to the validated addresses (host-resolver-rules),
  so a later DNS change (rebinding) cannot redirect traffic to internal hosts;
* every browser request outside the target origin is aborted by the worker.
"""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urldefrag, urlsplit, urlunsplit

from .config import Settings

DESTRUCTIVE_HINTS = (
    "logout",
    "log-out",
    "log out",
    "sign out",
    "signout",
    "sign-out",
    "delete",
    "remove-account",
    "destroy",
    "unsubscribe",
    "deactivate",
    "reset-all",
    "wipe",
    "تسجيل الخروج",
    "حذف",
)


class ScopeError(ValueError):
    """Raised when a target is not allowed. The message is safe to show users."""


@dataclass(frozen=True)
class Target:
    url: str
    scheme: str
    host: str
    port: int
    addresses: tuple[str, ...]
    private_allowed: bool

    @property
    def origin(self) -> str:
        default = 443 if self.scheme == "https" else 80
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"{self.scheme}://{host}" + ("" if self.port == default else f":{self.port}")

    def host_resolver_rules(self) -> str:
        """Chromium --host-resolver-rules pinning the target host and refusing all others."""
        if _is_ip(self.host):
            # IP literals also pass through the rules; exempt only the target itself.
            return f"MAP * ~NOTFOUND, EXCLUDE {self.host}"
        return f"MAP {self.host} {self.addresses[0]}, MAP * ~NOTFOUND"


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _effective_port(scheme: str, port: int | None) -> int:
    return port if port is not None else (443 if scheme == "https" else 80)


def is_public_address(addr: str) -> bool:
    ip = ipaddress.ip_address(addr)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(ip.is_global) and not ip.is_multicast and not ip.is_reserved


def resolve(host: str, port: int) -> tuple[str, ...]:
    if _is_ip(host):
        return (str(ipaddress.ip_address(host)),)
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ScopeError(f"Host '{host}' does not resolve.") from exc
    seen: list[str] = []
    for info in infos:
        addr = info[4][0]
        if addr not in seen:
            seen.append(addr)
    if not seen:
        raise ScopeError(f"Host '{host}' does not resolve.")
    # Every part of the product connects to the first address only. IPv4 comes first: servers and containers often
    # have no way out over IPv6, although the name lists it first.
    return tuple(sorted(seen, key=lambda x: ":" in x))


def validate_target(url: str, settings: Settings, resolver=resolve, inside: bool = False) -> Target:
    """`inside`: a site of a customer's own network, for the customer's own runner. Only that computer can look the name up,
    so it has no addresses here, and that computer checks everything again."""
    if not isinstance(url, str) or not url.strip():
        raise ScopeError("Target URL is required.")
    url = url.strip()
    if len(url) > 2048:
        raise ScopeError("Target URL is too long.")
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise ScopeError("Only http and https targets are allowed.")
    if parts.username or parts.password:
        raise ScopeError("Credentials in URLs are not allowed.")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise ScopeError("Target URL has no host.")
    try:
        port = _effective_port(scheme, parts.port)
    except ValueError as exc:
        raise ScopeError("Invalid port.") from exc

    host_key = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    private_allowed = inside or host_key in settings.allowed_private_targets
    if getattr(settings, "fixture_only", False) and not private_allowed:
        # Checked before any DNS lookup: a fixture-only preview makes no request beyond its demo shop.
        raise ScopeError("This preview only reaches its built-in demo shop; other sites are not contacted.")
    if not private_allowed and port not in settings.allowed_ports:
        raise ScopeError(f"Port {port} is not allowed.")
    if host in ("localhost",) or host.endswith(".localhost") or host.endswith(".internal"):
        if not private_allowed:
            raise ScopeError("Local and internal hosts are not allowed.")

    addresses = () if inside else resolver(host, port)
    if not private_allowed:
        bad = [a for a in addresses if not is_public_address(a)]
        if bad:
            raise ScopeError(
                "Target resolves to a non-public address and is not an approved local fixture."
            )
    path = parts.path or "/"
    clean = urlunsplit((scheme, parts.netloc.lower(), path, parts.query, ""))
    return Target(
        url=clean,
        scheme=scheme,
        host=host,
        port=port,
        addresses=tuple(addresses),
        private_allowed=private_allowed,
    )


def same_origin(url: str, target: Target) -> bool:
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").lower().rstrip(".")
        port = _effective_port(scheme, parts.port)
    except ValueError:
        return False
    return scheme == target.scheme and host == target.host and port == target.port


def normalize_url(url: str) -> str:
    """Strip fragments so the same document is not visited twice."""
    return urldefrag(url)[0]


def looks_destructive(*texts: str) -> bool:
    blob = " ".join(t.lower() for t in texts if t)
    return any(h in blob for h in DESTRUCTIVE_HINTS)
