"""python -m siteveriq.connector (in its container: python -m ironeye_connector)

  enrol           connect with the code that IronEye shows; the code is asked for, or read from standard input
  run             watch until the program is ended
  status          what it knows now, without secrets
  history         every problem since it began watching here: when it began and when it was over
  health          exit code 0 while it works, for Docker
  stop-changes    emergency: make no changes, and take back those that are not yet proved
  allow-changes   lift that again
  undo            take back every change that it made, and go on watching
  leave           take back every change, tell IronEye, and end
"""

from __future__ import annotations

import sys
import time

from .agent import Agent, say
from .config import ConfigError, load
from .link import Offline, Refused
from .store import Store
from .watch import Settings


def main(argv: list[str]) -> int:
    what = argv[0] if len(argv) == 1 else ""
    if what not in ("enrol", "run", "status", "history", "health", "stop-changes", "allow-changes", "undo", "leave"):
        print(__doc__)
        return 2
    try:
        cfg = load()
        store = Store(cfg.state)
        if what == "enrol":
            code = input("Code: " if sys.stdin.isatty() else "")
            Agent(cfg, store).enrol(code)
            say(f"Connected. This program now belongs to {cfg.host}.")
        elif what == "run":
            return Agent(cfg, store).run()
        elif what == "health":
            if (store.data["identity"] or {}).get("revoked"):
                return 0
            limit = 3 * Settings.read(store.data["settings"]).interval_s + 120
            return 0 if cfg.flag("alive").exists() and time.time() - float(cfg.flag("alive").read_text() or 0) < limit else 1
        elif what == "status":
            who = store.data["identity"]
            print(f"site: {cfg.host}\nconnected: {'no, it works alone' if not cfg.server else 'no' if not who or who.get('revoked') else 'yes'}\nmode: {cfg.mode}\nchanges stopped: {'yes' if cfg.flag('STOP').exists() else 'no'}")
            print(f"provider: {(store.data['state'].get('provider') or {}).get('state', 'unknown')}\nmessages waiting: {len(store.data['events'])}")
            for k, v in store.data["watch"].get("keys", {}).items():
                print(f"  {k}: {'unknown' if v.get('well') is None else 'well' if v['well'] else 'NOT WELL'}{' (told)' if v['open'] else ''}")
            for o in store.data["ops"].values():
                print(f"  change {o['id']} ({o['measure']}): {o['phase']} {o['why']}".rstrip())
        elif what == "history":
            at = lambda t: time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(t))  # noqa: E731
            for e in store.data["history"]:
                numbers = ", ".join(f"{k} {at(v) if k == 'since' else v}" for k, v in e["detail"].items() if v not in (None, ""))
                print(f"{at(e['at'])}  {e['kind']}: {e['key']}" + (f"  ({numbers})" if numbers else ""))
            if not store.data["history"]:
                print("Nothing happened.")
        elif what == "allow-changes":
            cfg.flag("STOP").unlink(missing_ok=True)
        else:
            cfg.flag({"stop-changes": "STOP", "undo": "UNDO", "leave": "LEAVE"}[what]).touch()
            say("Written down. The running program does it at its next look.")
    except (ConfigError, Refused) as exc:
        print(f"{exc}", file=sys.stderr)
        return 2
    except Offline as exc:
        print(f"IronEye cannot be reached ({exc}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
