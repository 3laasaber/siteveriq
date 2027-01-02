"""One approved header rule at the provider: put on, checked as a visitor, and taken off again when anything is not as before.

Each step is written down before it is done, so that after a crash or a lost answer the program looks at what is there instead of
guessing. It touches only the rule that carries its own mark, and not even that one when somebody changed it.

queued > applying > verifying > active, and from each of them > undoing > undone. Ends: refused, not_applied, changed (somebody else
edited or removed the rule; a person has to look).
"""

from __future__ import annotations

from typing import Callable
from urllib.parse import urljoin

from .config import HEADERS, Config
from .provider import Provider, ProviderError
from .store import Store

ENDS = ("undone", "refused", "not_applied", "changed")
GOOD_LOOKS, BAD_LOOKS, BLIND_LOOKS = 2, 3, 3
WATCHED_S = 3600.0  # a site that goes down so soon after a change gets its old state back first
LATE_S = 3600.0  # a call whose answer was lost may still arrive
KEEP = 50


def rule_for(host: str, op: dict) -> dict:
    name, value = HEADERS[op["measure"]]
    return {"action": "rewrite", "action_parameters": {"headers": {name: {"operation": "set", "value": value}}},
            "expression": f'(http.host eq "{host}")', "description": f"IronEye {op['id']}", "enabled": True, "ref": f"ironeye-{op['id']}"}


class Guard:
    def __init__(self, cfg: Config, store: Store, look: Callable[[str], dict], provider: Provider | None):
        self.cfg, self.store, self.look, self.provider = cfg, store, look, provider

    @property
    def ops(self) -> dict[str, dict]:
        return self.store.data["ops"]

    def covered(self) -> dict[str, str]:
        """Headers that visitors get from here while the site itself does not send them."""
        return dict(HEADERS[o["measure"]] for o in self.ops.values() if o["phase"] in ("active", "verifying"))

    def add(self, id_: str, measure: str, until: float, by: str, now: float) -> None:
        if id_ in self.ops:
            return  # an order that arrives twice counts once
        self.ops[id_] = op = {"id": id_, "measure": measure, "until": until, "by": by, "phase": "queued", "why": "", "at": now, "looks": 0, "good": 0}
        if measure not in HEADERS or measure not in self.cfg.allow:
            self.to(op, "refused", now, "not_allowed_here")
        elif self.cfg.mode != "guard" or self.provider is None:
            self.to(op, "refused", now, "mode")
        elif any(o is not op and o["measure"] == measure and o["phase"] not in ENDS for o in self.ops.values()):
            self.to(op, "refused", now, "already_there")
        else:
            self.store.save()
        for old in [k for k, o in self.ops.items() if o["phase"] in ENDS and now - o["at"] > LATE_S][:max(0, len(self.ops) - KEEP)]:
            del self.ops[old]

    def to(self, op: dict, phase: str, now: float, why: str = "") -> None:
        op |= {"phase": phase, "why": why or (op["why"] if phase in ("undoing", "undone") else ""), "at": now, "looks": 0, "good": 0, "told": False}
        self.store.emit("change", op["id"], now, phase=phase, measure=op["measure"], why=op["why"], by=op["by"])

    def undo(self, op: dict, now: float, why: str) -> None:
        if op["phase"] == "queued":
            self.to(op, "refused", now, why)
        elif op["phase"] not in (*ENDS, "undoing"):
            self.to(op, "undoing", now, why)

    def undo_all(self, now: float, why: str) -> None:
        for op in list(self.ops.values()):
            self.undo(op, now, why)

    def busy(self) -> bool:
        return any(o["phase"] not in (*ENDS, "active") for o in self.ops.values())

    def step(self, now: float, site_down: bool = False) -> None:
        """Move every change on by one step. Problems with the provider never stop the watching."""
        stopped = self.cfg.flag("STOP").exists()
        for op in list(self.ops.values()):
            if stopped and op["phase"] in ("queued", "applying", "verifying"):
                self.undo(op, now, "stopped")
            if op["phase"] == "active" and site_down and now - op["at"] < WATCHED_S:
                self.undo(op, now, "site_down")
            try:
                if (f := getattr(self, op["phase"], None)) is not None:
                    f(op, now)
            except ProviderError as exc:
                self.trouble(op, exc, now)

    def trouble(self, op: dict, exc: ProviderError, now: float) -> None:
        op["looks"] += 1
        if op["phase"] == "undoing" and op["looks"] >= BLIND_LOOKS and not op.get("told"):
            op["told"] = True  # stays open, and is tried again at every look
            self.store.emit("change", op["id"], now, phase="undo_stuck", measure=op["measure"], why=exc.kind, by=op["by"])
        elif op["phase"] == "queued" and exc.kind != "unreachable":
            self.to(op, "refused", now, "provider_refused")
        self.store.save()

    # ---- what visitors get, and what the provider holds
    def journeys(self) -> tuple[dict, dict]:
        first = self.look(self.cfg.site)
        return first, {p: self.look(urljoin(self.cfg.site, p))["status"] for p in self.cfg.journeys}

    def mine(self, op: dict) -> tuple[dict, dict | None]:
        entry = self.provider.rules(op["zone"])
        return entry, next((r for r in entry.get("rules") or [] if r.get("ref") == f"ironeye-{op['id']}"), None)

    def untouched(self, op: dict, rule: dict) -> bool:
        want = rule_for(self.cfg.host, op)
        return all(rule.get(k) == want[k] for k in ("action", "action_parameters", "expression", "enabled"))

    # ---- one method for each phase
    def queued(self, op: dict, now: float) -> None:
        if now > op["until"]:
            return self.to(op, "refused", now, "expired")
        name, _ = HEADERS[op["measure"]]
        first, before = self.journeys()
        if not first["ok"] or any(s is None or s >= 500 for s in before.values()):
            return self.to(op, "refused", now, "site_not_well")
        if name in first["headers"]:
            return self.to(op, "refused", now, "already_there")
        op["zone"] = self.provider.zone_for(self.cfg.host)
        rules = self.provider.rules(op["zone"]).get("rules") or []
        if any(name in {h.lower() for h in (r.get("action_parameters") or {}).get("headers") or {}} for r in rules):
            return self.to(op, "refused", now, "customer_rule")
        op["before"] = before
        self.to(op, "applying", now)  # written down first
        try:
            self.provider.add(op["zone"], rule_for(self.cfg.host, op))
        except ProviderError as exc:
            if exc.kind != "unreachable":
                return self.to(op, "refused", now, "provider_refused")
        # If the answer was lost, the next look at the rules shows whether it arrived.
        self.applying(op, now)

    def applying(self, op: dict, now: float) -> None:
        _, rule = self.mine(op)
        if rule:
            return self.to(op, "verifying", now)
        op["looks"] += 1
        if op["looks"] >= BLIND_LOOKS:
            self.to(op, "not_applied", now, "no_trace")
        self.store.save()

    def verifying(self, op: dict, now: float) -> None:
        name, value = HEADERS[op["measure"]]
        first, after = self.journeys()
        if after != op["before"]:
            return self.to(op, "undoing", now, "site_changed")
        if first["headers"].get(name) == value:
            op["good"] += 1
            if op["good"] >= GOOD_LOOKS:
                return self.to(op, "active", now)
        else:
            op["looks"] += 1
            if op["looks"] >= BAD_LOOKS:
                return self.to(op, "undoing", now, "no_effect")
        self.store.save()

    def active(self, op: dict, now: float) -> None:
        """Somebody else may change the rule at any time. That is theirs to decide, and is told once."""
        if now - op.get("seen", op["at"]) < 600:
            return
        _, rule = self.mine(op)
        op["seen"] = now
        if rule is None or not self.untouched(op, rule):
            return self.to(op, "changed", now, "removed_by_other" if rule is None else "edited_by_other")
        self.store.save()

    def undoing(self, op: dict, now: float) -> None:
        entry, rule = self.mine(op)
        if rule is not None:
            if not self.untouched(op, rule):
                return self.to(op, "changed", now, "edited_by_other")
            self.provider.remove(op["zone"], entry["id"], rule["id"])
            _, rule = self.mine(op)
            if rule is not None:
                raise ProviderError("error", "The rule is still there.")
        name, value = HEADERS[op["measure"]]
        if self.look(self.cfg.site)["headers"].get(name) == value and op["good"] < BAD_LOOKS:
            op["good"] += 1  # visitors may still get a copy; the provider says that the rule is gone
            return self.store.save()
        self.to(op, "undone", now)

    def not_applied(self, op: dict, now: float) -> None:
        """The call may have arrived after all. Then its rule is not wanted any more."""
        if now - op["at"] < LATE_S and self.mine(op)[1] is not None:
            self.to(op, "undoing", now, "arrived_late")
