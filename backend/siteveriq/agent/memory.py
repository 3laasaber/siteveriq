"""What the agent keeps from one scan to the next, so that it gets better and asks the model less.

Two separate things:

- **About one website** (`agent_memory`, private to the organization): the plan the model made for each page, the test
  results it judged to be fine, and the suspicions it dismissed. The next scan reuses an answer while the page is still
  built the same way and says nearly the same; anything new or changed is asked again. After `REUSE` scans an answer
  expires and the model looks afresh, so that an early oversight does not last for ever.
- **About testing** (`agent_skill`): how often each kind of test ran and how often it proved a problem. Kinds of test
  that prove problems run earlier. These are counts only: no address, text or customer in them.

Only what the model *thought* is remembered. Every test still runs in the browser and is measured each time, so
a new fault is found although no question is asked. Page text is kept as short word hashes, not as text.
"""

from __future__ import annotations

import hashlib
import json
import time

from .oracles import fold

REUSE = 5
MIN_RUNS = 20  # a kind of test needs this many runs before its record counts


def digest(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:32]


def fingerprint(text: str) -> list[str]:
    return sorted({hashlib.sha256(w.encode()).hexdigest()[:6] for w in fold(text).split()})


def similar(a: list[str], b: list[str]) -> bool:
    x, y = set(a), set(b)
    return len(x & y) >= 0.85 * max(1, len(x | y))


class Memory:
    def __init__(self, db, org_id: str | None, origin: str, model: str, lang: str, goal: str):
        self.db, self.org, self.origin = db, org_id, origin
        self.about = [model, lang, goal]  # another model, language or goal may answer differently
        self.saved = 0

    def recall(self, kind: str, *key, text: str | None = None):
        """An earlier answer to the same question, or None."""
        if not self.org:
            return None
        k = digest(self.about, *key)
        row = self.db._exec("SELECT value_json, words_json, uses FROM agent_memory WHERE org_id=? AND origin=? AND kind=? AND key=?",
                            (self.org, self.origin, kind, k)).fetchone()
        if not row or row["uses"] >= REUSE or (text is not None and not similar(json.loads(row["words_json"]), fingerprint(text))):
            return None
        self.db._exec("UPDATE agent_memory SET uses=uses+1 WHERE org_id=? AND origin=? AND kind=? AND key=?", (self.org, self.origin, kind, k))
        return json.loads(row["value_json"])

    def keep(self, kind: str, value, *key, text: str = "") -> None:
        if self.org:
            self.db._exec("INSERT OR REPLACE INTO agent_memory (org_id,origin,kind,key,value_json,words_json,uses,created_at) VALUES (?,?,?,?,?,?,0,?)",
                          (self.org, self.origin, kind, digest(self.about, *key), json.dumps(value, ensure_ascii=False), json.dumps(fingerprint(text)), time.time()))

    # what works
    def learned(self, kind: str, proved: bool) -> None:
        """Once per test run, and once more when it proved a problem."""
        self.db._exec("INSERT INTO agent_skill (kind,runs,proved) VALUES (?,?,?) ON CONFLICT(kind) DO UPDATE SET runs=runs+excluded.runs, "
                      "proved=proved+excluded.proved", (kind, int(not proved), int(proved)))

    def head_start(self) -> dict[str, int]:
        """Places to move up in the queue, per kind of test: up to 14 for the kinds that prove the most."""
        rows = self.db._exec("SELECT kind, runs, proved FROM agent_skill WHERE runs>=?", (MIN_RUNS,)).fetchall()
        best = max((r["proved"] / r["runs"] for r in rows), default=0)
        return {r["kind"]: round(14 * (r["proved"] / r["runs"]) / best) for r in rows} if best else {}
