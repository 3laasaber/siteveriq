"""What the customer allows, set on their own server (environment variables). Nothing that arrives later can widen it."""

from __future__ import annotations

import ipaddress
import os
import socket
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

MODES = ("monitor", "propose", "guard")  # only look; say what would help; also do what a person approved
HEADERS = {  # the protections that it can add: each is one header, and the value is fixed here
    "frame": ("x-frame-options", "SAMEORIGIN"),
    "nosniff": ("x-content-type-options", "nosniff"),
    "referrer": ("referrer-policy", "strict-origin-when-cross-origin"),
    "hsts": ("strict-transport-security", "max-age=86400"),
}


class ConfigError(ValueError):
    pass


def near(url: str) -> bool:
    """Does this address belong to this computer or its private network?"""
    try:
        infos = socket.getaddrinfo(urlsplit(url).hostname, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return False
    return bool(infos) and all(not ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos)


def address(name: str, value: str, secure: bool) -> str:
    p = urlsplit(value.strip())
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        raise ConfigError(f"{name} must be an address like https://shop.example.")
    if secure and p.scheme != "https" and not near(value):
        raise ConfigError(f"{name} must begin with https://.")
    return value.strip()


@dataclass(frozen=True)
class Config:
    server: str  # empty: it works alone, reports to nobody, and keeps what happened on this machine
    site: str  # the public address that is watched
    state: Path
    health: str = ""  # an address inside the customer's network that answers 200 when the application is well
    journeys: tuple[str, ...] = ("/",)  # paths that must still answer as before when something was changed
    mode: str = "monitor"
    allow: tuple[str, ...] = ()  # which of HEADERS may ever be added
    auto: tuple[str, ...] = ()  # which of these it may put back by itself when the site lost them
    provider_api: str = ""
    provider_token_file: str = ""  # stays with the customer; read for each use, never kept, sent or logged
    cafile: str | None = None
    stay: bool = False  # in a container

    @property
    def host(self) -> str:
        return (urlsplit(self.site).hostname or "").lower()

    def flag(self, name: str) -> Path:
        """Files by which the owner of this server gives orders, also while the program runs: STOP, UNDO, LEAVE."""
        return self.state / name


def load(env=os.environ) -> Config:
    get = lambda k, d="": (env.get(f"IRONEYE_{k}") or d).strip()  # noqa: E731
    if not get("SITE"):
        raise ConfigError("IRONEYE_SITE is needed.")
    mode = get("MODE", "monitor")
    if mode not in MODES:
        raise ConfigError(f"IRONEYE_MODE must be one of {', '.join(MODES)}.")
    allow, auto = (tuple(x.strip() for x in get(k).split(",") if x.strip()) for k in ("ALLOW", "AUTO"))
    if bad := [x for x in allow if x not in HEADERS]:
        raise ConfigError(f"IRONEYE_ALLOW knows only {', '.join(HEADERS)}, not {', '.join(bad)}.")
    if auto and (mode != "guard" or set(auto) - set(allow)):
        raise ConfigError("IRONEYE_AUTO needs the mode guard, and may name only what IRONEYE_ALLOW names.")
    paths = tuple(x.strip() for x in get("JOURNEYS", "/").split(",") if x.strip())
    if len(paths) > 10 or any(not x.startswith("/") or x.startswith("//") for x in paths):
        raise ConfigError("IRONEYE_JOURNEYS takes up to 10 paths of the site, each beginning with /.")
    api = get("PROVIDER_API")
    if not get("SERVER") and mode != "monitor":
        raise ConfigError("Without IRONEYE_SERVER nobody can approve a change, so only the mode monitor works.")
    if mode == "guard":
        if not api or not get("PROVIDER_TOKEN_FILE"):
            raise ConfigError("The mode guard needs IRONEYE_PROVIDER_API and IRONEYE_PROVIDER_TOKEN_FILE.")
        if not near(address("IRONEYE_PROVIDER_API", api, False)):
            # Changing a real provider has not been released: it was only tried against a stand-in on a private network.
            raise ConfigError("In this version the mode guard works only with a provider on your own network, for trying it out.")
    return Config(server=address("IRONEYE_SERVER", get("SERVER"), True).rstrip("/") if get("SERVER") else "", site=address("IRONEYE_SITE", get("SITE"), False),
                  state=Path(get("STATE", "/data")), health=address("IRONEYE_HEALTH", get("HEALTH"), False) if get("HEALTH") else "",
                  journeys=paths, mode=mode, allow=allow, auto=auto, provider_api=api.rstrip("/"), provider_token_file=get("PROVIDER_TOKEN_FILE"),
                  cafile=get("CAFILE") or None, stay=get("STAY") == "1")
