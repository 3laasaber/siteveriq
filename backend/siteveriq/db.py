"""SQLite persistence. One file, no server: cheap to operate for a local slice."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .messages import engine_of, localized
from .brand import actor_display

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
CREATE TABLE IF NOT EXISTS domains (
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL REFERENCES orgs(id),
  hostname TEXT NOT NULL,
  token TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','verified')),
  method TEXT,
  created_by TEXT,
  created_at REAL NOT NULL,
  verified_at REAL,
  last_checked_at REAL,
  last_result TEXT,
  proof_expires_at REAL,
  UNIQUE (org_id, hostname)
);
CREATE TABLE IF NOT EXISTS email_tokens (
  token_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id),
  purpose TEXT NOT NULL CHECK (purpose IN ('verify','reset')),
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL,
  used_at REAL
);
CREATE TABLE IF NOT EXISTS invitations (
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL REFERENCES orgs(id),
  email TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin','member')),
  token_hash TEXT NOT NULL UNIQUE,
  invited_by TEXT NOT NULL,
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL,
  accepted_at REAL,
  revoked_at REAL
);
CREATE TABLE IF NOT EXISTS outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  to_addr TEXT NOT NULL,
  subject TEXT NOT NULL,
  body TEXT NOT NULL,
  kind TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS subscriptions (
  org_id TEXT PRIMARY KEY REFERENCES orgs(id),
  plan TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('trialing','active','canceled')),
  period_start REAL NOT NULL,
  period_end REAL NOT NULL,
  runs_quota INTEGER NOT NULL,
  ai_budget_usd REAL NOT NULL,
  max_steps INTEGER NOT NULL,
  max_seconds INTEGER NOT NULL,
  monitoring_domains INTEGER NOT NULL DEFAULT 0,
  payment_id TEXT,
  updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS credits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  org_id TEXT NOT NULL REFERENCES orgs(id),
  kind TEXT NOT NULL CHECK (kind IN ('runs','ai_usd','monitoring_domains')),
  amount REAL NOT NULL,
  reason TEXT NOT NULL,
  ref TEXT,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS run_charges (
  run_id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('quota','credit')),
  ai_reserved_usd REAL NOT NULL DEFAULT 0,
  created_at REAL NOT NULL,
  refunded_at REAL,
  refund_reason TEXT
);
CREATE TABLE IF NOT EXISTS payments (
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL REFERENCES orgs(id),
  item TEXT NOT NULL,
  amount_cents INTEGER NOT NULL,
  currency TEXT NOT NULL DEFAULT 'usd',
  provider TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('open','paid','failed','refunded')),
  created_by TEXT NOT NULL,
  created_at REAL NOT NULL,
  completed_at REAL,
  refunded_at REAL
);
CREATE TABLE IF NOT EXISTS webhook_events (
  id TEXT PRIMARY KEY,
  provider TEXT NOT NULL,
  type TEXT NOT NULL,
  received_at REAL NOT NULL,
  result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS monitors (
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL REFERENCES orgs(id),
  domain TEXT NOT NULL,
  interval_min INTEGER NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'pending',
  baseline_json TEXT,
  created_by TEXT,
  created_at REAL NOT NULL,
  last_check_at REAL,
  next_check_at REAL NOT NULL,
  UNIQUE (org_id, domain)
);
CREATE TABLE IF NOT EXISTS monitor_checks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  monitor_id TEXT NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
  org_id TEXT NOT NULL,
  at REAL NOT NULL,
  status TEXT NOT NULL,
  http_status INTEGER,
  response_ms INTEGER,
  tls_not_after REAL,
  trigger TEXT NOT NULL,
  observation_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS monitor_checks_monitor ON monitor_checks(monitor_id, at);
CREATE TABLE IF NOT EXISTS monitor_alerts (
  id TEXT PRIMARY KEY,
  monitor_id TEXT NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
  org_id TEXT NOT NULL,
  key TEXT NOT NULL,
  severity TEXT NOT NULL,
  params_json TEXT NOT NULL DEFAULT '{}',
  opened_at REAL NOT NULL,
  last_seen_at REAL NOT NULL,
  resolved_at REAL
);
CREATE INDEX IF NOT EXISTS monitor_alerts_open ON monitor_alerts(monitor_id, resolved_at);
CREATE TABLE IF NOT EXISTS recommendations (
  id TEXT PRIMARY KEY,
  monitor_id TEXT NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
  org_id TEXT NOT NULL,
  key TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('proposed','approved','dismissed','verified','rolled_back')),
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  UNIQUE (monitor_id, key)
);
CREATE TABLE IF NOT EXISTS recommendation_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rec_id TEXT NOT NULL REFERENCES recommendations(id) ON DELETE CASCADE,
  org_id TEXT NOT NULL,
  action TEXT NOT NULL,
  from_status TEXT,
  to_status TEXT NOT NULL,
  actor_user_id TEXT,
  actor_name TEXT,
  note TEXT,
  at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS edge_changes (
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL,
  hostname TEXT NOT NULL,
  zone_id TEXT NOT NULL,
  measures_json TEXT NOT NULL,
  undo_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('applying','active','rolled_back','failed')),
  reason TEXT,
  before_json TEXT NOT NULL,
  after_json TEXT,
  by_user TEXT NOT NULL,
  by_name TEXT NOT NULL,
  created_at REAL NOT NULL,
  ended_at REAL
);
CREATE INDEX IF NOT EXISTS edge_changes_host ON edge_changes(org_id, hostname, created_at);
CREATE TABLE IF NOT EXISTS load_tests (
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL,
  hostname TEXT NOT NULL,
  pages_json TEXT NOT NULL,
  visitors INTEGER NOT NULL,
  seconds INTEGER NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('running','finished','stopped','failed')),
  reason TEXT,
  stages_json TEXT NOT NULL,
  by_user TEXT NOT NULL,
  by_name TEXT NOT NULL,
  created_at REAL NOT NULL,
  ended_at REAL
);
CREATE INDEX IF NOT EXISTS load_tests_org ON load_tests(org_id, created_at);
CREATE TABLE IF NOT EXISTS assessments (
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL,
  hostname TEXT NOT NULL,
  status TEXT NOT NULL,
  reason TEXT,
  result_json TEXT NOT NULL,
  by_user TEXT,
  by_name TEXT,
  created_at REAL NOT NULL,
  ended_at REAL
);
CREATE INDEX IF NOT EXISTS assessments_org ON assessments(org_id, created_at);
CREATE TABLE IF NOT EXISTS finding_marks (
  org_id TEXT NOT NULL,
  origin TEXT NOT NULL,
  fingerprint TEXT NOT NULL,
  note TEXT NOT NULL,
  user_id TEXT NOT NULL,
  at REAL NOT NULL,
  PRIMARY KEY (org_id, origin, fingerprint)
);
CREATE TABLE IF NOT EXISTS report_shares (
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL,
  run_id TEXT NOT NULL,
  token_hash TEXT NOT NULL UNIQUE,
  lang TEXT NOT NULL,
  created_by TEXT NOT NULL,
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL,
  opened INTEGER NOT NULL DEFAULT 0,
  last_opened_at REAL
);
CREATE INDEX IF NOT EXISTS report_shares_run ON report_shares(org_id, run_id);
CREATE TABLE IF NOT EXISTS agent_memory (
  org_id TEXT NOT NULL,
  origin TEXT NOT NULL,
  kind TEXT NOT NULL,
  key TEXT NOT NULL,
  value_json TEXT NOT NULL,
  words_json TEXT NOT NULL,
  uses INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL,
  PRIMARY KEY (org_id, origin, kind, key)
);
CREATE TABLE IF NOT EXISTS agent_skill (
  kind TEXT PRIMARY KEY,
  runs INTEGER NOT NULL,
  proved INTEGER NOT NULL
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


class _LockedConnection:
    """Connection-shaped access for modules with their own tables; every statement still takes the lock."""

    def __init__(self, db: "Database"):
        self._db = db

    def execute(self, sql: str, params=()) -> "_Result":
        return self._db._exec(sql, tuple(params))

    def commit(self) -> None:
        """Statements autocommit (isolation_level=None)."""


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.closed, self.on_close = threading.Event(), []  # the second: what else is to be told to stop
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
        if "agent_json" not in cols:
            self._conn.execute("ALTER TABLE runs ADD COLUMN agent_json TEXT")
        for col in ("recheck_of", "recheck_finding"):  # a second look at one finding of an earlier run (recheck.py)
            if col not in cols:
                self._conn.execute(f"ALTER TABLE runs ADD COLUMN {col} TEXT")
        fcols = {r[1] for r in self._conn.execute("PRAGMA table_info(findings)")}
        if "msg" not in fcols:
            self._conn.execute("ALTER TABLE findings ADD COLUMN msg TEXT")
        if "params_json" not in fcols:
            self._conn.execute("ALTER TABLE findings ADD COLUMN params_json TEXT")
        ocols = {r[1] for r in self._conn.execute("PRAGMA table_info(orgs)")}
        for col in ("logo_file", "logo_sha256", "ai_model"):
            if col not in ocols:
                self._conn.execute(f"ALTER TABLE orgs ADD COLUMN {col} TEXT")
        ucols = {r[1] for r in self._conn.execute("PRAGMA table_info(users)")}
        if "email_verified_at" not in ucols:
            self._conn.execute("ALTER TABLE users ADD COLUMN email_verified_at REAL")
        pcols = {r[1] for r in self._conn.execute("PRAGMA table_info(payments)")}
        if "refunded_cents" not in pcols:
            self._conn.execute("ALTER TABLE payments ADD COLUMN refunded_cents INTEGER")
        dcols = {r[1] for r in self._conn.execute("PRAGMA table_info(domains)")}
        if "proof_expires_at" not in dcols:
            # Proofs recorded before expiry existed get the default 30 days from their verification.
            self._conn.execute("ALTER TABLE domains ADD COLUMN proof_expires_at REAL")
            self._conn.execute("UPDATE domains SET proof_expires_at=verified_at+2592000 WHERE status='verified'")
        self._conn.execute("CREATE INDEX IF NOT EXISTS runs_org_created ON runs(org_id, created_at)")
        self._conn.execute("CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id)")

    def close(self) -> None:
        self.closed.set()  # before the connection goes: work in the background that waits for its next turn ends now
        for stop in self.on_close:
            stop.set()
        with self._lock:
            self._conn.close()

    def delete_run(self, run_id: str) -> list[str]:
        """A scan with its second looks, overwritten in the file and not only unlinked; returns what went. Charges stay counted."""
        with self._lock:
            ids = [run_id, *(r[0] for r in self._conn.execute("SELECT id FROM runs WHERE recheck_of=?", (run_id,)).fetchall())]
            self._conn.execute("PRAGMA secure_delete=ON")
            with self.transaction():
                for i in ids:
                    for table in ("events", "findings", "steps", "report_shares"):
                        self._conn.execute(f"DELETE FROM {table} WHERE run_id=?", (i,))
                    self._conn.execute("DELETE FROM runs WHERE id=?", (i,))
            self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        return ids

    def conn(self) -> _LockedConnection:
        return _LockedConnection(self)

    @contextmanager
    def transaction(self):
        """One atomic unit across statements: BEGIN IMMEDIATE takes SQLite's write lock up front, so a
        check-then-write (quota, budget, webhook) cannot interleave with another thread or process."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")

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
                   limits, recheck: tuple[str, str] | None = None, run_id: str | None = None) -> str:
        if not org_id:
            raise ValueError("A run must belong to an organization.")
        run_id = run_id or uuid.uuid4().hex
        self._exec(
            "INSERT INTO runs (id,org_id,created_by,target_url,origin,planner,status,max_steps,max_seconds,"
            "max_ai_cost_usd,created_at,recheck_of,recheck_finding) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, org_id, created_by, target_url, origin, planner, "queued", limits.max_steps,
             limits.max_seconds, limits.max_ai_cost_usd, time.time(), *(recheck or (None, None))),
        )
        return run_id

    def rechecks(self, run_id: str, org_id: str) -> dict[str, dict]:
        """The latest second look at each finding of a run."""
        rows = self._exec("SELECT id,recheck_finding,status,usage_json,created_at,finished_at FROM runs"
                          " WHERE recheck_of=? AND org_id=? ORDER BY created_at", (run_id, org_id)).fetchall()
        out = {}
        for r in rows:
            got = json.loads(r["usage_json"] or "{}").get("recheck") or {}
            done = r["status"] not in ("queued", "running")
            # One that did not finish (stopped, failed) says nothing.
            out[r["recheck_finding"]] = {"id": r["id"], "status": r["status"], "at": r["finished_at"] or r["created_at"],
                                         "verdict": (got.get("verdict") if r["status"] == "completed" else None) or "unclear" if done else None,
                                         "reason": (got.get("reason") if r["status"] == "completed" else None) or "stopped" if done else None}
        return out

    def marks(self, org_id: str, origin: str) -> dict[str, dict]:
        """What people of this organization called no problem on this website. It holds for later scans too."""
        rows = self._exec("SELECT fingerprint,note,at FROM finding_marks WHERE org_id=? AND origin=?", (org_id, origin)).fetchall()
        return {r["fingerprint"]: {"note": r["note"], "at": r["at"]} for r in rows}

    def set_mark(self, org_id: str, origin: str, fingerprint: str, note: str | None, user_id: str) -> None:
        """`note` None takes the mark away."""
        if note is None:
            self._exec("DELETE FROM finding_marks WHERE org_id=? AND origin=? AND fingerprint=?", (org_id, origin, fingerprint))
        else:
            self._exec("INSERT OR REPLACE INTO finding_marks (org_id,origin,fingerprint,note,user_id,at) VALUES (?,?,?,?,?,?)",
                       (org_id, origin, fingerprint, note, user_id, time.time()))

    def runs_before(self, org_id: str, run: dict, limit: int) -> list[dict]:
        """The completed scans of the same address by the same kind of planner before this one, newest first."""
        rows = self._exec("SELECT id FROM runs WHERE org_id=? AND target_url=? AND planner=? AND status='completed' AND recheck_of IS NULL AND created_at<?"
                          " ORDER BY created_at DESC LIMIT ?", (org_id, run["target_url"], run["planner"], run["created_at"], limit)).fetchall()
        return [dict(r) for r in rows]

    def rechecks_since(self, org_id: str, since: float) -> int:
        return self._exec("SELECT COUNT(*) FROM runs WHERE org_id=? AND recheck_of IS NOT NULL AND created_at>=?", (org_id, since)).fetchone()[0]

    def update_run(self, run_id: str, **fields: Any) -> None:
        if "usage" in fields:
            fields["usage_json"] = json.dumps(fields.pop("usage"), sort_keys=True)
        if "agent" in fields:
            fields["agent_json"] = json.dumps(fields.pop("agent"))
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
            "SELECT * FROM runs WHERE org_id=? AND recheck_of IS NULL ORDER BY created_at DESC LIMIT ?", (org_id, limit)
        ).fetchall()
        return [{k: v for k, v in _run(r).items() if k != "agent"} for r in rows]  # the agent's record is long

    def severities(self, ids: list[str]) -> dict[str, dict[str, int]]:
        """How many findings of each severity every one of these runs has."""
        out = {i: {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0} for i in ids}
        if ids:
            marks = ",".join("?" for _ in ids)
            for run_id, sev, n in self._exec(
                f"SELECT run_id, severity, COUNT(*) FROM findings WHERE run_id IN ({marks}) GROUP BY run_id, severity",
                tuple(ids),
            ).fetchall():
                out[run_id][sev] = n
        return out

    def overview(self, org_id: str, limit: int = 12) -> dict:
        """Aggregates for one organization, computed from stored runs and findings only (no estimates)."""
        runs = self.list_runs(org_id, limit)
        per_run = self.severities([r["id"] for r in runs])
        status_counts = {s: n for s, n in self._exec(
            "SELECT status, COUNT(*) FROM runs WHERE org_id=? AND recheck_of IS NULL GROUP BY status", (org_id,)).fetchall()}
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
            "findings_by_severity": {k: sev_totals.get(k, 0) for k in ("critical", "high", "medium", "low", "info")},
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
            "SELECT s.user_id, s.org_id, s.expires_at, u.email, u.display_name, u.email_verified_at, m.role,"
            " o.name AS org_name"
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
        allowed = {"name", "brand_accent", "report_footer", "white_label", "logo_file", "logo_sha256", "ai_model"}
        if not fields or set(fields) - allowed:
            raise ValueError("Unsupported organization fields.")
        cols = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE orgs SET {cols} WHERE id=?", (*fields.values(), org_id))

    # users, email tokens, invitations, members
    def get_user(self, user_id: str) -> dict | None:
        row = self._exec("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(row) if row else None

    def create_user(self, *, email: str, password_hash: str, display_name: str, verified: bool) -> str:
        user_id = uuid.uuid4().hex
        now = time.time()
        self._exec(
            "INSERT INTO users (id,email,password_hash,display_name,created_at,email_verified_at) VALUES (?,?,?,?,?,?)",
            (user_id, email, password_hash, display_name, now, now if verified else None),
        )
        return user_id

    def mark_email_verified(self, user_id: str) -> None:
        self._exec("UPDATE users SET email_verified_at=COALESCE(email_verified_at, ?) WHERE id=?", (time.time(), user_id))

    def set_password(self, user_id: str, password_hash: str) -> None:
        with self._lock:
            self._conn.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash, user_id))
            # A new password signs out every existing session.
            self._conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))

    def create_email_token(self, token_hash: str, user_id: str, purpose: str, ttl_s: float) -> None:
        now = time.time()
        with self._lock:
            # One live token per user and purpose: a new email invalidates the previous link.
            self._conn.execute("DELETE FROM email_tokens WHERE user_id=? AND purpose=? AND used_at IS NULL",
                               (user_id, purpose))
            self._conn.execute(
                "INSERT INTO email_tokens (token_hash,user_id,purpose,created_at,expires_at) VALUES (?,?,?,?,?)",
                (token_hash, user_id, purpose, now, now + ttl_s),
            )

    def consume_email_token(self, token_hash: str, purpose: str) -> str | None:
        """Mark a valid token used and return its user id; None for unknown, used, expired or wrong purpose."""
        now = time.time()
        with self._lock:
            cur = self._conn.execute(
                "UPDATE email_tokens SET used_at=? WHERE token_hash=? AND purpose=? AND used_at IS NULL"
                " AND expires_at>=? RETURNING user_id",
                (now, token_hash, purpose, now),
            )
            row = cur.fetchone()
            return row[0] if row else None

    def last_email_token_at(self, user_id: str, purpose: str) -> float | None:
        row = self._exec("SELECT MAX(created_at) FROM email_tokens WHERE user_id=? AND purpose=?",
                         (user_id, purpose)).fetchone()
        return row[0] if row else None

    def create_invitation(self, *, org_id: str, email: str, role: str, token_hash: str, invited_by: str,
                          ttl_s: float) -> dict:
        inv_id, now = uuid.uuid4().hex, time.time()
        with self._lock:
            # Re-inviting replaces any open invitation for the same address.
            self._conn.execute(
                "UPDATE invitations SET revoked_at=? WHERE org_id=? AND email=? AND accepted_at IS NULL"
                " AND revoked_at IS NULL", (now, org_id, email))
            self._conn.execute(
                "INSERT INTO invitations (id,org_id,email,role,token_hash,invited_by,created_at,expires_at)"
                " VALUES (?,?,?,?,?,?,?,?)", (inv_id, org_id, email, role, token_hash, invited_by, now, now + ttl_s))
        return self.get_invitation(org_id, inv_id)  # type: ignore[return-value]

    def get_invitation(self, org_id: str, inv_id: str) -> dict | None:
        row = self._exec("SELECT * FROM invitations WHERE id=? AND org_id=?", (inv_id, org_id)).fetchone()
        return dict(row) if row else None

    def open_invitation(self, token_hash: str) -> dict | None:
        row = self._exec(
            "SELECT i.*, o.name AS org_name FROM invitations i JOIN orgs o ON o.id=i.org_id"
            " WHERE i.token_hash=? AND i.accepted_at IS NULL AND i.revoked_at IS NULL AND i.expires_at>=?",
            (token_hash, time.time())).fetchone()
        return dict(row) if row else None

    def list_invitations(self, org_id: str) -> list[dict]:
        rows = self._exec(
            "SELECT id,email,role,created_at,expires_at FROM invitations WHERE org_id=? AND accepted_at IS NULL"
            " AND revoked_at IS NULL AND expires_at>=? ORDER BY created_at DESC", (org_id, time.time())).fetchall()
        return [dict(r) for r in rows]

    def revoke_invitation(self, org_id: str, inv_id: str) -> bool:
        return self._exec(
            "UPDATE invitations SET revoked_at=? WHERE id=? AND org_id=? AND accepted_at IS NULL AND revoked_at IS NULL",
            (time.time(), inv_id, org_id)).rowcount > 0

    def accept_invitation(self, inv: dict, user_id: str) -> None:
        now = time.time()
        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                cur = self._conn.execute(
                    "UPDATE invitations SET accepted_at=? WHERE id=? AND accepted_at IS NULL AND revoked_at IS NULL",
                    (now, inv["id"]))
                if cur.rowcount != 1:
                    raise ValueError("invitation no longer open")
                self._conn.execute(
                    "INSERT INTO memberships (user_id,org_id,role,created_at) VALUES (?,?,?,?)"
                    " ON CONFLICT(user_id,org_id) DO NOTHING", (user_id, inv["org_id"], inv["role"], now))
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def members(self, org_id: str) -> list[dict]:
        rows = self._exec(
            "SELECT u.id AS user_id, u.email, u.display_name, m.role, m.created_at AS joined_at,"
            " u.email_verified_at IS NOT NULL AS email_verified FROM memberships m JOIN users u ON u.id=m.user_id"
            " WHERE m.org_id=? ORDER BY m.created_at", (org_id,)).fetchall()
        return [dict(r) | {"email_verified": bool(r["email_verified"])} for r in rows]

    def membership(self, user_id: str, org_id: str) -> dict | None:
        row = self._exec("SELECT * FROM memberships WHERE user_id=? AND org_id=?", (user_id, org_id)).fetchone()
        return dict(row) if row else None

    def memberships_of(self, user_id: str) -> list[dict]:
        rows = self._exec(
            "SELECT m.org_id, m.role, o.name FROM memberships m JOIN orgs o ON o.id=m.org_id WHERE m.user_id=?"
            " ORDER BY m.created_at", (user_id,)).fetchall()
        return [dict(r) for r in rows]

    def count_owners(self, org_id: str) -> int:
        return self._exec("SELECT COUNT(*) FROM memberships WHERE org_id=? AND role='owner'", (org_id,)).fetchone()[0]

    def set_role(self, user_id: str, org_id: str, role: str) -> None:
        self._exec("UPDATE memberships SET role=? WHERE user_id=? AND org_id=?", (role, user_id, org_id))

    def remove_member(self, user_id: str, org_id: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM memberships WHERE user_id=? AND org_id=?", (user_id, org_id))
            self._conn.execute("DELETE FROM sessions WHERE user_id=? AND org_id=?", (user_id, org_id))

    def create_org_for(self, user_id: str, name: str) -> str:
        org_id, now = uuid.uuid4().hex, time.time()
        with self._lock:
            self._conn.execute("INSERT INTO orgs (id,name,created_at) VALUES (?,?,?)", (org_id, name, now))
            self._conn.execute("INSERT INTO memberships (user_id,org_id,role,created_at) VALUES (?,?,?,?)",
                               (user_id, org_id, "owner", now))
        return org_id

    # billing (always scoped by org_id)
    def subscription(self, org_id: str) -> dict | None:
        row = self._exec("SELECT * FROM subscriptions WHERE org_id=?", (org_id,)).fetchone()
        return dict(row) if row else None

    def put_subscription(self, org_id: str, **f: Any) -> None:
        cols = ["org_id", *f.keys(), "updated_at"]
        vals = [org_id, *f.values(), time.time()]
        updates = ", ".join(f"{c}=excluded.{c}" for c in cols[1:])
        self._exec(f"INSERT INTO subscriptions ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})"
                   f" ON CONFLICT(org_id) DO UPDATE SET {updates}", tuple(vals))

    def update_subscription(self, org_id: str, **f: Any) -> None:
        allowed = {"status", "period_end"}
        if not f or set(f) - allowed:
            raise ValueError("Unsupported subscription fields.")
        cols = ", ".join(f"{k}=?" for k in f)
        self._exec(f"UPDATE subscriptions SET {cols}, updated_at=? WHERE org_id=?", (*f.values(), time.time(), org_id))

    def org_created_at(self, org_id: str) -> float:
        row = self._exec("SELECT created_at FROM orgs WHERE id=?", (org_id,)).fetchone()
        return row[0] if row else time.time()

    def add_credit(self, org_id: str, kind: str, amount: float, reason: str, ref: str | None = None) -> None:
        self._exec("INSERT INTO credits (org_id,kind,amount,reason,ref,created_at) VALUES (?,?,?,?,?,?)",
                   (org_id, kind, amount, reason, ref, time.time()))

    def credit_total(self, org_id: str, kind: str) -> float:
        return self._exec("SELECT COALESCE(SUM(amount),0) FROM credits WHERE org_id=? AND kind=?",
                          (org_id, kind)).fetchone()[0]

    def credits_for_ref(self, org_id: str, ref: str) -> list[dict]:
        rows = self._exec("SELECT * FROM credits WHERE org_id=? AND ref=?", (org_id, ref)).fetchall()
        return [dict(r) for r in rows]

    def charge_counts(self, org_id: str, since: float) -> dict:
        q = self._exec(
            "SELECT COALESCE(SUM(source='quota' AND created_at>=?),0),"
            " COALESCE(SUM(source='credit'),0) FROM run_charges WHERE org_id=? AND refunded_at IS NULL",
            (since, org_id)).fetchone()
        return {"quota": int(q[0]), "credit": int(q[1])}

    def add_charge(self, run_id: str, org_id: str, source: str, ai_reserved_usd: float) -> None:
        self._exec("INSERT INTO run_charges (run_id,org_id,source,ai_reserved_usd,created_at) VALUES (?,?,?,?,?)",
                   (run_id, org_id, source, ai_reserved_usd, time.time()))

    def get_charge(self, run_id: str) -> dict | None:
        row = self._exec("SELECT * FROM run_charges WHERE run_id=?", (run_id,)).fetchone()
        return dict(row) if row else None

    def refund_charge(self, run_id: str, reason: str) -> bool:
        return self._exec("UPDATE run_charges SET refunded_at=?, refund_reason=? WHERE run_id=? AND refunded_at IS NULL",
                          (time.time(), reason, run_id)).rowcount > 0

    def ai_spent_since(self, org_id: str, since: float) -> float:
        """Settled AI spend of finished runs plus reservations of active ones, in the period."""
        total = 0.0
        rows = self._exec(
            "SELECT r.status, r.usage_json, c.ai_reserved_usd FROM run_charges c JOIN runs r ON r.id=c.run_id"
            " WHERE c.org_id=? AND c.created_at>=? AND c.refunded_at IS NULL", (org_id, since)).fetchall()
        for status, usage_json, reserved in rows:
            if status in ("queued", "running"):
                total += reserved or 0.0
            else:
                total += float(json.loads(usage_json or "{}").get("ai_cost_usd") or 0.0)
        return round(total, 6)

    def finished_usages(self, org_id: str, limit: int = 50) -> list[dict]:
        rows = self._exec("SELECT usage_json FROM runs WHERE org_id=? AND status='completed' AND recheck_of IS NULL"
                          " ORDER BY created_at DESC LIMIT ?", (org_id, limit)).fetchall()
        return [json.loads(r[0] or "{}") for r in rows]

    def create_payment(self, *, org_id: str, item: str, amount_cents: int, provider: str, created_by: str) -> dict:
        pid = "pay_" + uuid.uuid4().hex
        self._exec("INSERT INTO payments (id,org_id,item,amount_cents,provider,status,created_by,created_at)"
                   " VALUES (?,?,?,?,?,?,?,?)", (pid, org_id, item, amount_cents, provider, "open", created_by, time.time()))
        return self.get_payment(org_id, pid)  # type: ignore[return-value]

    def get_payment(self, org_id: str, pid: str) -> dict | None:
        row = self._exec("SELECT * FROM payments WHERE id=? AND org_id=?", (pid, org_id)).fetchone()
        return dict(row) if row else None

    def payment_any_org(self, pid: str) -> dict | None:
        """Webhook path only: the event names a payment; its org comes from our own record."""
        row = self._exec("SELECT * FROM payments WHERE id=?", (pid,)).fetchone()
        return dict(row) if row else None

    def set_refunded_cents(self, pid: str, cents: int) -> None:
        self._exec("UPDATE payments SET refunded_cents=? WHERE id=?", (cents, pid))

    def set_webhook_result(self, event_id: str, result: str) -> None:
        self._exec("UPDATE webhook_events SET result=? WHERE id=?", (result[:200], event_id))

    def interrupted_unrefunded_charges(self) -> list[str]:
        rows = self._exec("SELECT c.run_id FROM run_charges c JOIN runs r ON r.id=c.run_id WHERE c.refunded_at IS NULL"
                          " AND r.status='failed' AND r.error='interrupted by API restart'").fetchall()
        return [r[0] for r in rows]

    def set_payment_status(self, pid: str, frm: str, to: str) -> bool:
        col = {"paid": "completed_at", "failed": "completed_at", "refunded": "refunded_at"}[to]
        return self._exec(f"UPDATE payments SET status=?, {col}=? WHERE id=? AND status=?",
                          (to, time.time(), pid, frm)).rowcount > 0

    def list_payments(self, org_id: str) -> list[dict]:
        rows = self._exec("SELECT * FROM payments WHERE org_id=? ORDER BY created_at DESC LIMIT 100", (org_id,))
        return [dict(r) for r in rows.fetchall()]

    def record_webhook_event(self, event_id: str, provider: str, kind: str, result: str) -> bool:
        """False when the event was already processed (idempotency)."""
        try:
            self._exec("INSERT INTO webhook_events (id,provider,type,received_at,result) VALUES (?,?,?,?,?)",
                       (event_id, provider, kind, time.time(), result))
            return True
        except sqlite3.IntegrityError:
            return False

    # outbox (local/demo mail backend)
    def store_mail(self, to: str, subject: str, body: str, kind: str) -> None:
        self._exec("INSERT INTO outbox (to_addr,subject,body,kind,created_at) VALUES (?,?,?,?,?)",
                   (to, subject, body, kind, time.time()))

    def outbox(self, to: str | None = None, limit: int = 50) -> list[dict]:
        if to:
            rows = self._exec("SELECT * FROM outbox WHERE to_addr=? ORDER BY id DESC LIMIT ?", (to, limit))
        else:
            rows = self._exec("SELECT * FROM outbox ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows.fetchall()]

    # domains (always scoped by org_id)
    def add_domain(self, org_id: str, hostname: str, token: str, created_by: str) -> dict:
        domain_id = uuid.uuid4().hex
        try:
            self._exec(
                "INSERT INTO domains (id,org_id,hostname,token,created_by,created_at) VALUES (?,?,?,?,?,?)",
                (domain_id, org_id, hostname, token, created_by, time.time()),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("duplicate") from exc
        return self.get_domain(org_id, domain_id)  # type: ignore[return-value]

    def get_domain(self, org_id: str, domain_id: str) -> dict | None:
        row = self._exec("SELECT * FROM domains WHERE id=? AND org_id=?", (domain_id, org_id)).fetchone()
        return dict(row) if row else None

    def list_domains(self, org_id: str) -> list[dict]:
        rows = self._exec("SELECT * FROM domains WHERE org_id=? ORDER BY hostname", (org_id,)).fetchall()
        return [dict(r) for r in rows]

    def verified_hostnames(self, org_id: str, now: float | None = None) -> list[str]:
        """Hostnames this organization has proven it controls and whose proof has not expired."""
        rows = self._exec("SELECT hostname FROM domains WHERE org_id=? AND status='verified' AND proof_expires_at>?",
                          (org_id, time.time() if now is None else now))
        return [r[0] for r in rows.fetchall()]

    def record_domain_check(self, org_id: str, domain_id: str, ok: bool, method: str, detail: str,
                            ttl_s: float = 30 * 86400.0) -> None:
        """A passing check (re)starts the proof's validity; a failing one revokes any earlier proof."""
        now = time.time()
        if ok:
            self._exec(
                "UPDATE domains SET status='verified', method=?, verified_at=?, last_checked_at=?, last_result=?,"
                " proof_expires_at=? WHERE id=? AND org_id=?",
                (method, now, now, detail, now + ttl_s, domain_id, org_id),
            )
        else:
            self._exec("UPDATE domains SET status='pending', proof_expires_at=NULL, last_checked_at=?, last_result=?"
                       " WHERE id=? AND org_id=?", (now, detail, domain_id, org_id))

    def delete_domain(self, org_id: str, domain_id: str) -> bool:
        host = self._exec("SELECT hostname FROM domains WHERE id=? AND org_id=?", (domain_id, org_id)).fetchone()
        if host:  # what the agent learned about this website goes with it
            for scheme in ("http", "https"):
                for table in ("agent_memory", "finding_marks"):
                    self._exec(f"DELETE FROM {table} WHERE org_id=? AND (origin=? OR origin LIKE ?)",
                               (org_id, f"{scheme}://{host[0]}", f"{scheme}://{host[0]}:%"))
        return self._exec("DELETE FROM domains WHERE id=? AND org_id=?", (domain_id, org_id)).rowcount > 0

    # monitoring (always scoped by org_id)
    def add_monitor(self, org_id: str, domain: str, interval_min: int, created_by: str) -> dict:
        mid = uuid.uuid4().hex
        now = time.time()
        try:
            self._exec("INSERT INTO monitors (id,org_id,domain,interval_min,created_by,created_at,next_check_at)"
                       " VALUES (?,?,?,?,?,?,?)", (mid, org_id, domain, interval_min, created_by, now, now))
        except sqlite3.IntegrityError as exc:
            raise ValueError("duplicate") from exc
        return self.get_monitor(org_id, mid)  # type: ignore[return-value]

    def get_monitor(self, org_id: str, mid: str) -> dict | None:
        row = self._exec("SELECT * FROM monitors WHERE id=? AND org_id=?", (mid, org_id)).fetchone()
        return self._monitor(row) if row else None

    @staticmethod
    def _monitor(row) -> dict:
        d = dict(row)
        d["enabled"] = bool(d["enabled"])
        d["baseline"] = json.loads(d.pop("baseline_json") or "null")
        return d

    def list_monitors(self, org_id: str) -> list[dict]:
        rows = self._exec("SELECT * FROM monitors WHERE org_id=? ORDER BY created_at, id", (org_id,)).fetchall()
        return [self._monitor(r) for r in rows]

    def due_monitors(self, now: float, limit: int) -> list[dict]:
        rows = self._exec("SELECT * FROM monitors WHERE enabled=1 AND next_check_at<=? ORDER BY next_check_at LIMIT ?",
                          (now, limit)).fetchall()
        return [self._monitor(r) for r in rows]

    def claim_monitor(self, mid: str, due_at: float, now: float, lease_s: float) -> bool:
        """Compare-and-set claim of one due check: of several schedulers (threads, processes, or an old and a
        new process around a restart), exactly one wins. The lease makes an abandoned claim due again."""
        return self._exec("UPDATE monitors SET next_check_at=? WHERE id=? AND enabled=1 AND next_check_at=?"
                          " AND next_check_at<=?", (now + lease_s, mid, due_at, now)).rowcount == 1

    def update_monitor(self, org_id: str, mid: str, **f: Any) -> None:
        allowed = {"interval_min", "enabled", "status", "last_check_at", "next_check_at", "baseline"}
        if not f or set(f) - allowed:
            raise ValueError("Unsupported monitor fields.")
        if "baseline" in f:
            f["baseline_json"] = json.dumps(f.pop("baseline"), sort_keys=True)
        if "enabled" in f:
            f["enabled"] = int(bool(f["enabled"]))
        cols = ", ".join(f"{k}=?" for k in f)
        self._exec(f"UPDATE monitors SET {cols} WHERE id=? AND org_id=?", (*f.values(), mid, org_id))

    def delete_monitor(self, org_id: str, mid: str) -> bool:
        with self._lock:
            for table in ("recommendation_events", ):
                self._exec(f"DELETE FROM {table} WHERE rec_id IN (SELECT id FROM recommendations WHERE monitor_id=?"
                           " AND org_id=?)", (mid, org_id))
            for table in ("recommendations", "monitor_alerts", "monitor_checks"):
                self._exec(f"DELETE FROM {table} WHERE monitor_id=? AND org_id=?", (mid, org_id))
            return self._exec("DELETE FROM monitors WHERE id=? AND org_id=?", (mid, org_id)).rowcount > 0

    def monitors_for_domain(self, org_id: str, hostname: str) -> list[dict]:
        rows = self._exec("SELECT * FROM monitors WHERE org_id=? AND (domain=? OR domain LIKE ?)",
                          (org_id, hostname, "%." + hostname)).fetchall()
        return [self._monitor(r) for r in rows]

    def add_monitor_check(self, org_id: str, mid: str, status: str, observation: dict, trigger: str,
                          keep: int = 500) -> int:
        http = observation.get("http", {})
        tls = http.get("tls") or {}
        with self._lock:
            r = self._exec("INSERT INTO monitor_checks (monitor_id,org_id,at,status,http_status,response_ms,tls_not_after,"
                           "trigger,observation_json) VALUES (?,?,?,?,?,?,?,?,?)",
                           (mid, org_id, observation["at"], status, http.get("status"), http.get("response_ms"),
                            tls.get("not_after"), trigger, json.dumps(observation, sort_keys=True)))
            self._exec("DELETE FROM monitor_checks WHERE monitor_id=? AND id NOT IN (SELECT id FROM monitor_checks"
                       " WHERE monitor_id=? ORDER BY id DESC LIMIT ?)", (mid, mid, keep))
            return r.lastrowid  # type: ignore[return-value]

    def monitor_checks(self, org_id: str, mid: str, limit: int = 50) -> list[dict]:
        rows = self._exec("SELECT * FROM monitor_checks WHERE monitor_id=? AND org_id=? ORDER BY id DESC LIMIT ?",
                          (mid, org_id, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["observation"] = json.loads(d.pop("observation_json"))
            out.append(d)
        return out

    def open_alerts(self, org_id: str, mid: str) -> list[dict]:
        rows = self._exec("SELECT * FROM monitor_alerts WHERE monitor_id=? AND org_id=? AND resolved_at IS NULL"
                          " ORDER BY opened_at", (mid, org_id)).fetchall()
        return [dict(r) | {"params": json.loads(r["params_json"])} for r in rows]

    def recent_alerts(self, org_id: str, mid: str, limit: int = 50) -> list[dict]:
        rows = self._exec("SELECT * FROM monitor_alerts WHERE monitor_id=? AND org_id=? ORDER BY opened_at DESC LIMIT ?",
                          (mid, org_id, limit)).fetchall()
        return [{k: r[k] for k in r.keys() if k != "params_json"} | {"params": json.loads(r["params_json"])}
                for r in rows]

    def open_alert(self, org_id: str, mid: str, key: str, severity: str, params: dict, now: float) -> str:
        aid = uuid.uuid4().hex
        self._exec("INSERT INTO monitor_alerts (id,monitor_id,org_id,key,severity,params_json,opened_at,last_seen_at)"
                   " VALUES (?,?,?,?,?,?,?,?)", (aid, mid, org_id, key, severity, json.dumps(params, sort_keys=True),
                                                 now, now))
        return aid

    def touch_alert(self, alert_id: str, severity: str, params: dict, now: float) -> None:
        self._exec("UPDATE monitor_alerts SET severity=?, params_json=?, last_seen_at=? WHERE id=?",
                   (severity, json.dumps(params, sort_keys=True), now, alert_id))

    def resolve_alert(self, alert_id: str, now: float) -> None:
        self._exec("UPDATE monitor_alerts SET resolved_at=? WHERE id=? AND resolved_at IS NULL", (now, alert_id))

    def recommendations(self, org_id: str, mid: str) -> list[dict]:
        rows = self._exec("SELECT * FROM recommendations WHERE monitor_id=? AND org_id=? ORDER BY created_at, key",
                          (mid, org_id)).fetchall()
        recs = [dict(r) for r in rows]
        for rec in recs:
            rec["events"] = self.recommendation_events(org_id, rec["id"])
        return recs

    def get_recommendation(self, org_id: str, rec_id: str) -> dict | None:
        row = self._exec("SELECT * FROM recommendations WHERE id=? AND org_id=?", (rec_id, org_id)).fetchone()
        return dict(row) if row else None

    def recommendation_events(self, org_id: str, rec_id: str) -> list[dict]:
        rows = self._exec("SELECT action, from_status, to_status, actor_user_id, actor_name, note, at"
                          " FROM recommendation_events WHERE rec_id=? AND org_id=? ORDER BY id", (rec_id, org_id))
        return [dict(r) | {"actor_name": actor_display(r["actor_name"], r["actor_user_id"])} for r in rows.fetchall()]

    def add_recommendation(self, org_id: str, mid: str, key: str, now: float) -> str:
        rid = uuid.uuid4().hex
        with self._lock:
            self._exec("INSERT INTO recommendations (id,monitor_id,org_id,key,status,created_at,updated_at)"
                       " VALUES (?,?,?,?,'proposed',?,?)", (rid, mid, org_id, key, now, now))
            self._exec("INSERT INTO recommendation_events (rec_id,org_id,action,from_status,to_status,actor_name,at)"
                       " VALUES (?,?,'proposed',NULL,'proposed','system',?)", (rid, org_id, now))
        return rid

    def transition_recommendation(self, org_id: str, rec_id: str, from_status: str, to_status: str, action: str,
                                  actor_user_id: str | None, actor_name: str, note: str | None, now: float) -> bool:
        """Compare-and-set: the change happens only if the status is still `from_status`."""
        with self._lock:
            r = self._exec("UPDATE recommendations SET status=?, updated_at=? WHERE id=? AND org_id=? AND status=?",
                           (to_status, now, rec_id, org_id, from_status))
            if r.rowcount != 1:
                return False
            self._exec("INSERT INTO recommendation_events (rec_id,org_id,action,from_status,to_status,actor_user_id,"
                       "actor_name,note,at) VALUES (?,?,?,?,?,?,?,?,?)",
                       (rec_id, org_id, action, from_status, to_status, actor_user_id, actor_name, note, now))
            return True

    def alert_recipients(self, org_id: str) -> list[str]:
        rows = self._exec("SELECT u.email FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.org_id=?"
                          " AND m.role IN ('owner','admin') AND u.email_verified_at IS NOT NULL ORDER BY u.email",
                          (org_id,))
        return [r[0] for r in rows.fetchall()]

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
            "SELECT * FROM findings WHERE run_id=? ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1"
            " WHEN 'medium' THEN 2 WHEN 'low' THEN 3 ELSE 4 END, kind, fingerprint",
            (run_id,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["evidence"] = json.loads(d.pop("evidence_json"))
            raw = d.pop("params_json", None)
            d["params"] = json.loads(raw) if raw else None
            d["engine"] = d["evidence"].get("engine") or engine_of(d["kind"])
            d["evidence"]["engine"] = d["engine"]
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
    d["agent"] = json.loads(d.pop("agent_json", None) or "null")
    d["cancel_requested"] = bool(d["cancel_requested"])
    return d
