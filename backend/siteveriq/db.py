"""SQLite persistence. One file, no server: cheap to operate for a local slice."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .messages import localized

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  target_url TEXT NOT NULL,
  origin TEXT NOT NULL,
  planner TEXT NOT NULL,
  status TEXT NOT NULL,
  stop_reason TEXT,
  error TEXT,
  max_steps INTEGER NOT NULL,
  max_seconds INTEGER NOT NULL,
  max_ai_cost_usd REAL NOT NULL,
  usage_json TEXT NOT NULL DEFAULT '{}',
  created_at REAL NOT NULL,
  started_at REAL,
  finished_at REAL,
  cancel_requested INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS steps (
  run_id TEXT NOT NULL,
  idx INTEGER NOT NULL,
  action_json TEXT NOT NULL,
  planner TEXT NOT NULL,
  rationale TEXT NOT NULL,
  outcome_json TEXT NOT NULL,
  url TEXT,
  status_code INTEGER,
  screenshot TEXT,
  screenshot_sha256 TEXT,
  started_at REAL NOT NULL,
  duration_ms INTEGER NOT NULL,
  PRIMARY KEY (run_id, idx)
);
CREATE TABLE IF NOT EXISTS findings (
  run_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL,
  kind TEXT NOT NULL,
  severity TEXT NOT NULL,
  title TEXT NOT NULL,
  detail TEXT NOT NULL,
  url TEXT,
  step_idx INTEGER,
  evidence_json TEXT NOT NULL,
  occurrences INTEGER NOT NULL DEFAULT 1,
  PRIMARY KEY (run_id, fingerprint)
);
CREATE TABLE IF NOT EXISTS orgs (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  brand_accent TEXT,
  report_footer TEXT NOT NULL DEFAULT '',
  white_label INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  display_name TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS memberships (
  user_id TEXT NOT NULL REFERENCES users(id),
  org_id TEXT NOT NULL REFERENCES orgs(id),
  role TEXT NOT NULL CHECK (role IN ('owner','admin','member')),
  created_at REAL NOT NULL,
  PRIMARY KEY (user_id, org_id)
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id),
  org_id TEXT NOT NULL REFERENCES orgs(id),
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS user_prefs (
  user_id TEXT PRIMARY KEY REFERENCES users(id),
  prefs_json TEXT NOT NULL,
  updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  run_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  at REAL NOT NULL,
  level TEXT NOT NULL,
  message TEXT NOT NULL,
  data_json TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (run_id, seq)
);
"""

TERMINAL = ("completed", "cancelled", "failed")


class _Result:
    """Rows of a finished statement (see Database._exec)."""

    __slots__ = ("_rows", "rowcount", "lastrowid")

    def __init__(self, rows: list, rowcount: int, lastrowid: int | None):
        self._rows, self.rowcount, self.lastrowid = rows, rowcount, lastrowid

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self) -> list:
        return self._rows

    def __iter__(self):
        return iter(self._rows)


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.executescript(SCHEMA)
            self._migrate()
            # Runs interrupted by a process restart can never resume.
            self._conn.execute(
                "UPDATE runs SET status='failed', stop_reason='error', error='interrupted by API restart',"
                " finished_at=? WHERE status IN ('queued','running')",
                (time.time(),),
            )

    def _migrate(self) -> None:
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(runs)")}
        # Runs created before tenancy have no owner and are therefore visible to nobody.
        if "org_id" not in cols:
            self._conn.execute("ALTER TABLE runs ADD COLUMN org_id TEXT")
        if "created_by" not in cols:
            self._conn.execute("ALTER TABLE runs ADD COLUMN created_by TEXT")
        fcols = {r[1] for r in self._conn.execute("PRAGMA table_info(findings)")}
        if "msg" not in fcols:
            self._conn.execute("ALTER TABLE findings ADD COLUMN msg TEXT")
        if "params_json" not in fcols:
            self._conn.execute("ALTER TABLE findings ADD COLUMN params_json TEXT")
        self._conn.execute("CREATE INDEX IF NOT EXISTS runs_org_created ON runs(org_id, created_at)")
        self._conn.execute("CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id)")

    def _exec(self, sql: str, params: tuple = ()) -> "_Result":
        """Run a statement and read all of its rows while holding the lock.

        The connection is shared by request and run threads; a cursor read after the lock is released can
        observe another thread's statement, so results are always materialized inside the lock.
        """
        with self._lock:
            cur = self._conn.execute(sql, params)
            return _Result(cur.fetchall(), cur.rowcount, cur.lastrowid)

    # runs
    def create_run(self, *, org_id: str, created_by: str, target_url: str, origin: str, planner: str,
                   limits) -> str:
        if not org_id:
            raise ValueError("A run must belong to an organization.")
        run_id = uuid.uuid4().hex
        self._exec(
            "INSERT INTO runs (id,org_id,created_by,target_url,origin,planner,status,max_steps,max_seconds,"
            "max_ai_cost_usd,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, org_id, created_by, target_url, origin, planner, "queued", limits.max_steps,
             limits.max_seconds, limits.max_ai_cost_usd, time.time()),
        )
        return run_id

    def update_run(self, run_id: str, **fields: Any) -> None:
        if "usage" in fields:
            fields["usage_json"] = json.dumps(fields.pop("usage"), sort_keys=True)
        cols = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE runs SET {cols} WHERE id=?", (*fields.values(), run_id))

    def request_cancel(self, run_id: str) -> bool:
        cur = self._exec(
            "UPDATE runs SET cancel_requested=1 WHERE id=? AND status NOT IN ('completed','cancelled','failed')",
            (run_id,),
        )
        return cur.rowcount > 0

    def cancel_requested(self, run_id: str) -> bool:
        row = self._exec("SELECT cancel_requested FROM runs WHERE id=?", (run_id,)).fetchone()
        return bool(row and row[0])

    def get_run(self, run_id: str) -> dict | None:
        """Internal (worker/orchestrator) lookup. HTTP handlers must use get_run_for_org."""
        row = self._exec("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        return _run(row) if row else None

    def get_run_for_org(self, run_id: str, org_id: str) -> dict | None:
        row = self._exec("SELECT * FROM runs WHERE id=? AND org_id=?", (run_id, org_id)).fetchone()
        return _run(row) if row else None

    def list_runs(self, org_id: str, limit: int = 50) -> list[dict]:
        rows = self._exec(
            "SELECT * FROM runs WHERE org_id=? ORDER BY created_at DESC LIMIT ?", (org_id, limit)
        ).fetchall()
        return [_run(r) for r in rows]

    def overview(self, org_id: str, limit: int = 12) -> dict:
        """Aggregates for one organization, computed from stored runs and findings only (no estimates)."""
        runs = self.list_runs(org_id, limit)
        ids = [r["id"] for r in runs]
        per_run: dict[str, dict[str, int]] = {i: {"high": 0, "medium": 0, "low": 0, "info": 0} for i in ids}
        if ids:
            marks = ",".join("?" for _ in ids)
            for run_id, sev, n in self._exec(
                f"SELECT run_id, severity, COUNT(*) FROM findings WHERE run_id IN ({marks}) GROUP BY run_id, severity",
                tuple(ids),
            ).fetchall():
                per_run[run_id][sev] = n
        status_counts = {s: n for s, n in self._exec(
            "SELECT status, COUNT(*) FROM runs WHERE org_id=? GROUP BY status", (org_id,)).fetchall()}
        all_runs = self._exec("SELECT usage_json FROM runs WHERE org_id=?", (org_id,)).fetchall()
        totals = {"runs": sum(status_counts.values()), "steps": 0, "browser_seconds": 0.0, "ai_cost_usd": 0.0,
                  "ai_calls": 0, "links_checked": 0, "blocked_requests": 0}
        for (u,) in all_runs:
            usage = json.loads(u or "{}")
            for k in ("steps", "browser_seconds", "ai_cost_usd", "ai_calls", "links_checked", "blocked_requests"):
                v = usage.get(k)
                if isinstance(v, (int, float)):
                    totals[k] += v
        totals["browser_seconds"] = round(totals["browser_seconds"], 3)
        totals["ai_cost_usd"] = round(totals["ai_cost_usd"], 6)
        sev_totals = {s: n for s, n in self._exec(
            "SELECT f.severity, COUNT(*) FROM findings f JOIN runs r ON r.id=f.run_id WHERE r.org_id=?"
            " GROUP BY f.severity", (org_id,)).fetchall()}
        return {
            "status_counts": status_counts,
            "totals": totals,
            "findings_by_severity": {k: sev_totals.get(k, 0) for k in ("high", "medium", "low", "info")},
            "recent": [
                {"id": r["id"], "target_url": r["target_url"], "status": r["status"], "planner": r["planner"],
                 "created_at": r["created_at"], "stop_reason": r["stop_reason"],
                 "steps": r["usage"].get("steps", 0), "ai_cost_usd": r["usage"].get("ai_cost_usd", 0.0),
                 "findings": per_run[r["id"]]}
                for r in runs
            ],
        }

    def count_active(self, org_id: str | None = None) -> int:
        if org_id is None:
            return self._exec("SELECT COUNT(*) FROM runs WHERE status IN ('queued','running')").fetchone()[0]
        return self._exec(
            "SELECT COUNT(*) FROM runs WHERE org_id=? AND status IN ('queued','running')", (org_id,)
        ).fetchone()[0]

    # accounts, organizations, sessions
    def create_account(self, *, email: str, password_hash: str, display_name: str, org_name: str) -> dict:
        """Create a user, their organization and an owner membership in one transaction."""
        now = time.time()
        user_id, org_id = uuid.uuid4().hex, uuid.uuid4().hex
        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                self._conn.execute("INSERT INTO orgs (id,name,created_at) VALUES (?,?,?)", (org_id, org_name, now))
                self._conn.execute(
                    "INSERT INTO users (id,email,password_hash,display_name,created_at) VALUES (?,?,?,?,?)",
                    (user_id, email, password_hash, display_name, now),
                )
                self._conn.execute(
                    "INSERT INTO memberships (user_id,org_id,role,created_at) VALUES (?,?,?,?)",
                    (user_id, org_id, "owner", now),
                )
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
        return {"user_id": user_id, "org_id": org_id}

    def user_by_email(self, email: str) -> dict | None:
        row = self._exec("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        return dict(row) if row else None

    def primary_membership(self, user_id: str) -> dict | None:
        row = self._exec(
            "SELECT org_id, role FROM memberships WHERE user_id=? ORDER BY created_at LIMIT 1", (user_id,)
        ).fetchone()
        return dict(row) if row else None

    def create_session(self, token_hash: str, user_id: str, org_id: str, ttl_s: float) -> None:
        now = time.time()
        self._exec("DELETE FROM sessions WHERE expires_at < ?", (now,))
        self._exec(
            "INSERT INTO sessions (token_hash,user_id,org_id,created_at,expires_at) VALUES (?,?,?,?,?)",
            (token_hash, user_id, org_id, now, now + ttl_s),
        )

    def session(self, token_hash: str) -> dict | None:
        """Resolve a session to its user, organization and current role (membership re-checked each time)."""
        row = self._exec(
            "SELECT s.user_id, s.org_id, s.expires_at, u.email, u.display_name, m.role, o.name AS org_name"
            " FROM sessions s JOIN users u ON u.id=s.user_id"
            " JOIN memberships m ON m.user_id=s.user_id AND m.org_id=s.org_id"
            " JOIN orgs o ON o.id=s.org_id WHERE s.token_hash=?",
            (token_hash,),
        ).fetchone()
        if not row or row["expires_at"] < time.time():
            return None
        return dict(row)

    def delete_session(self, token_hash: str) -> None:
        self._exec("DELETE FROM sessions WHERE token_hash=?", (token_hash,))

    def get_prefs(self, user_id: str) -> dict | None:
        row = self._exec("SELECT prefs_json FROM user_prefs WHERE user_id=?", (user_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def set_prefs(self, user_id: str, prefs: dict) -> None:
        self._exec(
            "INSERT INTO user_prefs (user_id,prefs_json,updated_at) VALUES (?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET prefs_json=excluded.prefs_json, updated_at=excluded.updated_at",
            (user_id, json.dumps(prefs, sort_keys=True), time.time()),
        )

    def get_org(self, org_id: str) -> dict | None:
        row = self._exec("SELECT * FROM orgs WHERE id=?", (org_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["white_label"] = bool(d["white_label"])
        return d

    def update_org(self, org_id: str, **fields: Any) -> None:
        allowed = {"name", "brand_accent", "report_footer", "white_label"}
        if not fields or set(fields) - allowed:
            raise ValueError("Unsupported organization fields.")
        cols = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE orgs SET {cols} WHERE id=?", (*fields.values(), org_id))

    # steps
    def add_step(self, run_id: str, step: dict) -> None:
        self._exec(
            "INSERT INTO steps (run_id,idx,action_json,planner,rationale,outcome_json,url,status_code,screenshot,"
            "screenshot_sha256,started_at,duration_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, step["idx"], json.dumps(step["action"], sort_keys=True), step["planner"],
             step["rationale"], json.dumps(step["outcome"], sort_keys=True), step.get("url"),
             step.get("status_code"), step.get("screenshot"), step.get("screenshot_sha256"),
             step["started_at"], step["duration_ms"]),
        )

    def steps(self, run_id: str) -> list[dict]:
        rows = self._exec("SELECT * FROM steps WHERE run_id=? ORDER BY idx", (run_id,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["action"] = json.loads(d.pop("action_json"))
            d["outcome"] = json.loads(d.pop("outcome_json"))
            out.append(d)
        return out

    # findings
    def upsert_finding(self, run_id: str, f: dict) -> bool:
        """Insert a finding, or count another occurrence. Returns True if new."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE findings SET occurrences=occurrences+1 WHERE run_id=? AND fingerprint=?",
                (run_id, f["fingerprint"]),
            )
            if cur.rowcount:
                return False
            self._conn.execute(
                "INSERT INTO findings (run_id,fingerprint,kind,severity,title,detail,url,step_idx,evidence_json,"
                "msg,params_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, f["fingerprint"], f["kind"], f["severity"], f["title"], f["detail"], f.get("url"),
                 f.get("step_idx"), json.dumps(f.get("evidence", {}), sort_keys=True, ensure_ascii=False),
                 f.get("msg"), json.dumps(f["params"], sort_keys=True, ensure_ascii=False) if f.get("params") is not None
                 else None),
            )
            return True

    def findings(self, run_id: str) -> list[dict]:
        rows = self._exec(
            "SELECT * FROM findings WHERE run_id=? ORDER BY CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1"
            " WHEN 'low' THEN 2 ELSE 3 END, kind, fingerprint",
            (run_id,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["evidence"] = json.loads(d.pop("evidence_json"))
            raw = d.pop("params_json", None)
            d["params"] = json.loads(raw) if raw else None
            d["text"] = localized(d)  # {"en": {title, detail}, "ar": {...}} when the finding has a message key
            out.append(d)
        return out

    # events
    def add_event(self, run_id: str, level: str, message: str, data: dict | None = None) -> None:
        with self._lock:
            seq = self._conn.execute(
                "SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE run_id=?", (run_id,)
            ).fetchone()[0]
            self._conn.execute(
                "INSERT INTO events (run_id,seq,at,level,message,data_json) VALUES (?,?,?,?,?,?)",
                (run_id, seq, time.time(), level, message, json.dumps(data or {}, sort_keys=True, ensure_ascii=False)),
            )

    def events(self, run_id: str) -> list[dict]:
        rows = self._exec("SELECT * FROM events WHERE run_id=? ORDER BY seq", (run_id,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["data"] = json.loads(d.pop("data_json"))
            out.append(d)
        return out


def _run(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["usage"] = json.loads(d.pop("usage_json") or "{}")
    d["cancel_requested"] = bool(d["cancel_requested"])
    return d
