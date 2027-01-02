export type Usage = Record<string, unknown> & {
  steps?: number;
  ai_cost_usd?: number;
  skipped?: { url?: string; form?: string; reason: string }[];
};

export type Run = {
  id: string;
  target_url: string;
  origin: string;
  planner: "heuristic" | "ai" | "agent";
  status: "queued" | "running" | "completed" | "cancelled" | "failed";
  stop_reason: string | null;
  error: string | null;
  max_steps: number;
  max_seconds: number;
  max_ai_cost_usd: number;
  usage: Usage;
  created_at: number;
  started_at: number | null;
  finished_at: number | null;
  cancel_requested: boolean;
};

/** A scan in a list: its result without its steps. */
export type RunSummary = Run & { findings: SeverityCounts; score: number | null };

export type Standing = "confirmed" | "suspected" | "unverified" | "false_positive" | "fixed" | "regression";

export type Finding = {
  fingerprint: string;
  kind: string;
  severity: "critical" | "high" | "medium" | "low" | "info";
  title: string;
  detail: string;
  url: string | null;
  step_idx: number | null;
  evidence: Record<string, unknown>;
  occurrences: number;
  /** Where the problem stands. Absent in the public demo and while a scan is running from an older server. */
  standing?: Standing;
  /** A person called it no problem. */
  mark?: { note: string; at: number };
  /** False when only a new scan can show whether it is gone. */
  can_recheck?: boolean;
  /** Reviewed fix code for this kind of problem. */
  code?: CodeSnippet[];
  /** Server-rendered text per language (same parameters, one catalogue). Absent for legacy findings. */
  text?: Partial<Record<"en" | "ar", { title: string; detail: string; why?: string; fix?: string }>>;
};

export type Step = {
  idx: number;
  action: Record<string, unknown>;
  planner: string;
  rationale: string;
  outcome: {
    ok: boolean;
    error: string | null;
    passed_checks: string[];
    /** Amounts on the page that were calculated again and are right. */
    calculated?: string | null;
    new_findings: number;
    candidate_id: string;
    kind: string;
    title?: string;
  };
  url: string | null;
  status_code: number | null;
  screenshot: string | null;
  /** SHA-256 of the screenshot, recorded when it was captured. */
  screenshot_sha256?: string | null;
  duration_ms: number;
};

export type RunEvent = { seq: number; at: number; level: string; message: string; data: Record<string, unknown> };
export type CodeSnippet = {
  technology: string;
  language: string;
  code: string;
};

export type DefenseRec = {
  id: string;
  priority: number;
  severity: string;
  effort: "quick" | "moderate" | "significant";
  impact: "high" | "medium" | "low";
  text: Partial<Record<"en" | "ar", { title: string; detail: string }>>;
  finding_kind: string;
  snippets?: CodeSnippet[];
};

export type Engine = "functional" | "security" | "performance";
export type Two = { en: string; ar: string };
export type AreaCheck = {
  id: string; weight: number; text: Two; result: "passed" | "failed" | "unclear" | "not_run" | "not_applicable";
  /** Pages where it ran, of the pages where there was something to check. */
  pages: number; of: number; why: string; findings: string[]; worst: Finding["severity"] | null; value?: string | number | null;
};
export type Area = {
  id: string; weight: number; group: "browse" | "lab" | "connect" | "watch"; name: Two;
  state: "measured" | "partial" | "connect" | "unavailable" | "not_applicable"; state_text: Two;
  score: number | null; limited_to: number | null; coverage: number; counts: Record<AreaCheck["result"], number>; checks: AreaCheck[];
  numbers: { id: string; name?: string; label?: Two; text?: Two; value: string | number | null; lost_percent?: number | null; status?: string; device?: string; loads?: number; lcp_ms?: number | null; cls?: number | null; page_kb?: number | null; from?: number }[];
  reasons: { id: string; text: Two }[]; limit: Two | null; findings: string[];
};
/** GET /api/runs/{id}/report: the integrated report as data. */
export type Report = {
  method: string; rules: { caps: Record<string, number>; overall_caps: Record<string, number>; min_coverage: number; enough_pages: number; enough_percent: number };
  scope: { read_only: boolean | null; pages: number; known_pages: number; page_percent: number; links: { answered: number; silent: number }; connected: string[] };
  overall: { score: number | null; withheld: { id: string; text: Two }[]; coverage: number; weights: Record<string, number> };
  counts: Record<AreaCheck["result"], number>;
  site: { title: string | null; says: string | null; model_says: string | null; languages: string[]; functions: { id: string; text: Two }[]; pages: { path: string; title: string | null }[] };
  areas: Area[]; suggestions: { id: string; text: Two; pages: string[]; count: number }[];
  why: Record<string, Two>;
  /** What the scan found and how each thing ended. Null for scans from before this was counted. */
  tried: Tried | null;
};

export type Ending = "ok" | "problem" | "unclear" | "blocked" | "stopped" | "left_out" | "untried";
export type Tried = {
  rows: { group: string; name: Two; total: number; results: Partial<Record<Ending, number>>; reasons: { result: Ending; why: string; n: number }[] }[];
  items: { group: string; result: Ending; why: string; label: string; url: string; role: string }[]; more: number;
  results: Record<Ending, Two>; why: Record<string, Two>;
};

export type ComparedFinding = Pick<Finding, "fingerprint" | "kind" | "severity" | "title" | "text">;
export type ScanComparison = {
  old_run: { id: string; created_at: number };
  new_run: { id: string; created_at: number };
  summary: { new_issues: number; resolved_issues: number; persisted_issues: number };
  /** By area and "overall"; empty when the two scans did not look at the same things. */
  score_change: Record<string, { old: number; new: number; delta: number }>;
  names: Record<string, Two>;
  not_checked_issues: number;
  not_checked_findings: ComparedFinding[];
  new_issues: number;
  resolved_issues: number;
  new_findings: ComparedFinding[];
  resolved_findings: ComparedFinding[];
  persisted_findings: ComparedFinding[];
};

export type AssistantStatus = { provider: string; model: string | null; ready: boolean; local: boolean; reason: string | null };
export type AssistantModels = {
  choice: string | null;
  default: string | null;
  options: { id: string; provider: "ollama" | "anthropic" | "none"; name: string | null; bytes?: number; parameters?: string | null; compression?: string | null }[];
  processor: { model: string; gpu_percent: number } | null;
  status: AssistantStatus;
};
export type AssistantEvent =
  | { type: "start"; source: string; model: string | null; local: boolean; reason?: string | null; solution: CodeSnippet[] }
  | { type: "text"; text: string }
  | { type: "ping" }
  | { type: "done"; interrupted?: boolean; reason?: string };

export type VulnLookup = {
  /** "failed": OSV.dev gave no answer, so nothing is known about this product. */
  technologies: { name: string; version: string; ecosystem: string; source: string; status: "checked" | "failed" }[];
  vulnerabilities: { technology: string; ecosystem: string; count: number; vulnerabilities: { id: string; cve: string | null; summary: string; severity: string; references: string[] }[] }[];
  failed_count: number; total_vulns: number; high_count: number; medium_count: number; low_count: number;
};

export type DemoState = { enabled: false } | { enabled: true; shop_url: string; fixed: boolean };

export type Dashboard = {
  completed_runs: number;
  sites: {
    target: string; run_id: string; scanned_at: number; previous_run_id: string | null;
    score: number | null; previous_score: number | null; areas: { id: string; name: Two; score: number }[]; open: number; resolved: number;
    urgent: (ComparedFinding & { engine: Engine })[];
    first: (ComparedFinding & { engine: Engine })[];
    severities: SeverityCounts;
    history: { run_id: string; at: number; score: number | null }[];
  }[];
  severity_breakdown: Partial<SeverityCounts>;
  resolved: number;
  pages_observed: number;
  checks: { links: number; blocked: number };
  demo: boolean;
};

export function findingEngine(f: Finding): Engine {
  const e = (f.evidence as Record<string, unknown>)?.engine;
  if (e === "security") return "security";
  if (e === "performance") return "performance";
  return "functional";
}

export type SiteInfo = { type?: string; purpose?: string };
/** What code read from the page when the model said that the goal is reached. `ok` null: the page gives nothing to judge by. */
export type GoalCheck = { name: string; ok: boolean | null; params: Record<string, string> };
export type Mission = {
  id: string; title: string; why?: string; status: "pending" | "running" | "passed" | "problem" | "blocked" | "skipped";
  result?: string | null; page?: string | null;
  /** Set once the model has tried to reach it by itself, step by step. */
  goal?: { reached: boolean; steps: number; by?: string; result?: string; checks?: GoalCheck[] } | null;
  /** "person": somebody typed it while the scan was running. */
  by?: string;
};
export type Suspect = {
  id: string; title: string; expected?: string; observed?: string;
  status: "suspected" | "checking" | "confirmed" | "rejected"; severity?: Finding["severity"]; reason?: string | null; standing?: Standing;
};
export type MapNode = { id: string; url: string; title: string; shot: string | null; visits: number; tests: number; problems: number };
export type MapEdge = { from: string; to: string; label?: string | null };
export type AgentResult = {
  model?: { provider: string; name: string } | null; site?: SiteInfo | null; missions?: Mission[];
  map?: { nodes: MapNode[]; edges: MapEdge[] } | null; suspects?: Suspect[];
};
export type LiveControl = { wanted: "running" | "paused" | "user_control"; state: string; mine: boolean };
export type LiveInput = { kind: "click" | "move" | "text" | "key" | "scroll" | "back" | "tab" | "close_tab"; x?: number; y?: number; text?: string; key?: string; dy?: number; tab?: number };

/** A second look at one problem. `verdict` is null while it runs. */
export type Recheck = { id: string; status: Run["status"]; at: number; verdict: "closed" | "still" | "unclear" | null; reason: string | null };

export type RunDetail = Run & {
  /** The latest second look per finding. */
  rechecks?: Record<string, Recheck>;
  /** Present while the scan runs. */
  live?: { state: string } | null;
  /** True when the finished scan has a recording. */
  recording?: boolean;
  /** Only for scans led by the AI agent. */
  agent?: AgentResult | null;
  steps: Step[]; findings: Finding[]; events: RunEvent[];
  /** The overall score of the report; null when too little was checked. */
  score: number | null;
};

/** Public price list entry (GET /api/public/plans). */
export type PublicPlan = {
  code: string; kind: "trial" | "plan" | "pack"; price_cents: number; runs: number; period_days: number;
  max_steps: number; max_seconds: number; agent_max_seconds: number; monitoring_domains: number; ai_budget_usd: number;
};

/** Which AI leads an autonomous scan. Listed only when the server has it. */
export type AgentMode = { id: "local" | "cloud" | "hybrid" | "none"; available: boolean; model: string | null; local: boolean; reason: string | null };
/** One of the organization's own computers, with the local runner on it. */
type Facts = Record<string, string | number | boolean | null>;
export type ServerKey = { key: string; state: "well" | "problem" | "unknown"; open: boolean; since: number | null; at: number | null; numbers: Facts };
/** The program on a customer's own server (backend/siteveriq/connector_api.py). Its three states never stand for each other. */
export type Connector = {
  id: string; host: string; version: string; created_at: number; seen_at: number | null; looked_at: number | null;
  monitor: "waiting" | "running" | "silent"; provider: string; policy: string; mode: "monitor" | "propose" | "guard" | null; allow: string[]; auto: string[]; stopped: boolean; interval_s: number | null; dropped: number; owned: boolean;
  keys: ServerKey[]; settings: Record<string, number>; proposals: { measure: string; header: string; value: string; possible: boolean }[];
  changes: { id: string; header: string; measure: string; phase: string; why: string; approved_by: string | null; approved_at: number; withdrawn_at: number | null; at: number }[];
};
export type ConnectorDetail = Connector & { events: { n: number; at: number; kind: "opened" | "recovered" | "change"; key: string; detail: Facts }[] };

export type Computer = {
  id: string; name: string; created_at: number; last_seen_at: number | null; version: string; online: boolean; busy: boolean;
  info: { system: string; cpus: number; memory_mb: number; memory_free_mb: number; disk_free_mb: number; allow: string[]; modes: ("local" | "none")[]; model: string; problem: string };
};
/** What a model really did when it was asked. */
export type ModelTrial = { model: string; answers: boolean; reads_pictures: boolean; reason: string | null; seconds: number | null; cost_usd: number };

export type ApiConfig = {
  ai: { provider: string; model: string; configured: boolean; missing: string[] };
  /** Absent when the server has no agent. */
  agent?: { available: boolean; provider?: string | null; model?: string | null; local?: boolean; reason?: string | null; max_seconds?: number; max_steps?: number; modes?: AgentMode[] };
  limits: { max_steps: number; max_seconds: number; max_ai_cost_usd: number; max_active_runs_per_org?: number };
  dev_outbox?: boolean;
};

export type ServerPrefs = {
  lang: "en" | "ar";
  palette: "owl" | "ironeye" | "forest" | "standard" | "enterprise";
  appearance: "system" | "light" | "dark" | "oled";
  accentLight: string | null;
  accentDark: string | null;
  motion: "system" | "reduce";
};

export type Org = {
  id: string;
  name: string;
  role: "owner" | "admin" | "member";
  brand_accent: string | null;
  report_footer: string;
  white_label: boolean;
  logo: string | null;
};

export type Me = {
  user: { email: string; display_name: string; email_verified: boolean; operator?: boolean };
  org: Org;
  orgs: { id: string; name: string; role: Org["role"] }[];
  prefs: ServerPrefs | null;
};
export type Member = {
  user_id: string;
  email: string;
  display_name: string;
  role: Org["role"];
  joined_at: number;
  email_verified: boolean;
};
export type Invitation = { id: string; email: string; role: "admin" | "member"; created_at: number; expires_at: number; accept_url?: string };

export type SeverityCounts = { critical: number; high: number; medium: number; low: number; info: number };

export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string, public info: Record<string, unknown> = {}) {
    super(message);
  }
}

/** The response did not come from the API (no JSON `detail`): the API is down or not deployed here. */
export class ApiUnreachable extends Error {
  constructor(public status: number) {
    super(`API unreachable (HTTP ${status})`);
  }
}

export type Entitlement = {
  plan: string;
  status: "trialing" | "active" | "canceled" | "expired";
  live: boolean;
  period_start: number;
  period_end: number;
  runs_quota: number;
  runs_used: number;
  runs_left: number;
  credit_runs_left: number;
  ai_budget_usd: number;
  ai_spent_usd: number;
  ai_left_usd: number;
  max_steps: number;
  max_seconds: number;
  agent_max_steps: number;
  agent_max_seconds: number;
  monitoring_domains: number;
};
export type Quote = {
  code: string;
  kind: "plan" | "pack";
  price_usd: number;
  runs: number;
  ai_budget_usd: number;
  period_days: number;
  max_steps: number;
  max_seconds: number;
  monitoring_domains: number;
  estimated_cost_usd: number;
  per_run_cost_usd: number;
  cost_basis: "measured" | "worst_case";
  measured_runs: number;
  target_margin: number;
  minimum_price_usd: number;
  margin_ok: boolean;
  worst_case_cost_usd: number;
  margin_ok_worst_case: boolean;
  cost_breakdown: { runs_usd: number; ai_budget_usd: number; email_usd: number; monitoring_usd: number; payment_fee_usd: number };
  recurring_cost_per_30d_usd?: number;
  covers_days_at_margin?: number | null;
};
export type Payment = {
  id: string;
  item: string;
  amount_cents: number;
  currency: string;
  provider: string;
  status: "open" | "paid" | "failed" | "refunded";
  refunded_cents: number | null;
  created_at: number;
  completed_at: number | null;
  refunded_at: number | null;
};

export type Domain = {
  id: string;
  hostname: string;
  status: "pending" | "verified" | "expired";
  method: "dns" | "http" | null;
  created_at: number;
  verified_at: number | null;
  proof_expires_at: number | null;
  last_checked_at: number | null;
  last_result: string | null;
  approved_local_fixture: boolean;
  instructions: { dns: { type: "TXT"; name: string; value: string }; http: { url: string; body: string } };
};

export type MonitorStatus = "pending" | "up" | "degraded" | "down" | "paused" | "unverified" | "over_limit";
export type Severity3 = "info" | "warning" | "critical";

export interface MonitorSummary {
  id: string;
  domain: string;
  interval_min: number;
  enabled: boolean;
  status: MonitorStatus;
  created_at: number;
  last_check_at: number | null;
  next_check_at: number;
  open_alerts: number;
  worst: Severity3 | null;
  open_recommendations: number;
  response_ms: number | null;
  http_status: number | null;
  tls_not_after: number | null;
}

export interface MonitorAlert {
  id: string;
  key: string;
  severity: Severity3;
  params: Record<string, unknown>;
  opened_at: number;
  last_seen_at: number;
  resolved_at: number | null;
}

export type RecStatus = "proposed" | "approved" | "dismissed" | "verified" | "rolled_back";

export interface Recommendation {
  id: string;
  key: string;
  status: RecStatus;
  created_at: number;
  updated_at: number;
  proposal: { change?: string; rollback?: string; note?: string };
  events: {
    action: string;
    from_status: RecStatus | null;
    to_status: RecStatus;
    actor_user_id: string | null;
    actor_name: string | null;
    note: string | null;
    at: number;
  }[];
}

export interface MonitorDetail {
  monitor: MonitorSummary & { baseline: Record<string, string[]> | null };
  checks: { at: number; status: MonitorStatus; http_status: number | null; response_ms: number | null; trigger: string }[];
  latest: {
    at: number;
    http: { url: string; status: number | null; response_ms: number | null; headers: Record<string, string>; error: string | null;
      tls: { not_after?: number; issuer?: string; version?: string; error?: string } | null };
    dns: Record<string, string[]> | null;
    issues: { key: string; severity: Severity3; params: Record<string, unknown> }[];
  } | null;
  alerts: MonitorAlert[];
  recommendations: Recommendation[];
  actions: Record<string, RecStatus[]>;
}

export interface AIStatus {
  provider: string;
  model: string;
  effort: string;
  efforts: string[];
  configured: boolean;
  missing: string[];
  key_source: "environment" | "file" | "none";
  price_in_per_mtok: number | null;
  price_out_per_mtok: number | null;
  max_output_tokens: number;
  max_ai_cost_per_run_usd: number;
  plan_ai_budget_usd: number;
  plan_ai_left_usd: number;
  last_check: { ok: boolean; reason: string; message: string; at: number; display_name?: string } | null;
}

export type RecAction = "approve" | "dismiss" | "reopen" | "rollback";

/**
 * The error a failed response stands for. Every API error carries a JSON `detail`. Anything else (an HTML 404 or 502
 * from the host, a proxy page) means the API itself was not reached, e.g. a web-only deployment: report it like a
 * network failure, so the UI says "Cannot reach the API" instead of a bare status code.
 */
async function failure(res: Response): Promise<ApiError | ApiUnreachable> {
  let body: { detail?: unknown } | null = null;
  try {
    body = await res.json();
  } catch {
    /* not JSON */
  }
  if (!body || typeof body !== "object" || !("detail" in body)) return new ApiUnreachable(res.status);
  const d = body.detail as { message?: string; missing?: string[]; code?: unknown } | string | null;
  const message = typeof d === "string" ? d : d?.message ? `${d.message} ${(d.missing ?? []).join("; ")}`.trim() : JSON.stringify(d);
  const code = typeof d === "object" && d && typeof d.code === "string" ? d.code : undefined;
  return new ApiError(res.status, message, code, typeof d === "object" && d ? d : undefined);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    credentials: "same-origin",
    // The API refuses state-changing requests without this header (CSRF defence in depth).
    headers: { "Content-Type": "application/json", "X-Requested-With": "siteveriq", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) throw await failure(res);
  return res.json() as Promise<T>;
}

type EdgeSeen = { ok: boolean; status: number | null; error: string | null; headers: Record<string, string> };
export type EdgeChange = {
  id: string; hostname: string; measures: string[]; status: "applying" | "active" | "rolled_back" | "failed"; reason: string | null;
  before: EdgeSeen; after: EdgeSeen | null; by_name: string; created_at: number; ended_at: number | null;
};
export type EdgeView = {
  hostname: string; connected: boolean; zone: string | null; until: number | null; seen: EdgeSeen;
  measures: { key: string; header: string; value: string; setting: string; state: string; now: string | null }[]; changes: EdgeChange[];
};

/** The optional online list of the edition on the customer's own computer: everything that is ever sent about a scan. */
export type OnlineSummary = { id: string; site: string; scanned_at: string; score: number | null; checked: number; measured: number; high: number; medium: number; low: number };
export type OnlineList = {
  on: boolean; server: string; sites: Record<string, string>; known: string[]; waiting: OnlineSummary[]; example: OnlineSummary | null;
  sent: number; bytes: number; lost: number; sent_at: number | null; not_before: number | null; why: string;
};
/** The edition on the customer's own computer (backend/siteveriq/local). */
export type LocalState = {
  version: string; address: string; folder: string; first: boolean;
  checks: { only_here: boolean; pages: boolean; browser: boolean; memory_total_mb: number | null; memory_free_mb: number | null; memory_need_mb: number; disk_free_mb: number; disk_need_mb: number };
  data_mb: number; pictures_mb: number; scans: number; days: number; sites: string[];
  practice: { on: boolean; url: string; running: boolean; fixed: boolean | null };
  model: { on: boolean; name: string; reason: string | null; free_mb?: number | null; need_mb?: number };
};

export type MachineSample = {
  at: number; memory_total_mb: number | null; memory_free_mb: number | null; disk_total_mb: number; disk_free_mb: number; load: number | null; cpus: number | null;
};
export type MachineView = {
  now: MachineSample; history: MachineSample[]; scans: { active: number; max_concurrent: number; queued_or_running: number };
  limits: { memory_per_scan_mb: number; min_disk_mb: number; artifact_days: number };
};
export type LoadStage = { visitors: number; requests: number; errors: number; p50: number; p95: number; per_second: number; seconds: number };
export type LoadTest = {
  id: string; hostname: string; pages: string[]; visitors: number; seconds: number; status: "running" | "finished" | "stopped" | "failed"; reason: string | null;
  stages: LoadStage[]; verdict: { served: number | null; limit: number | null; why: "errors" | "slow" | null } | null; by_name: string; created_at: number;
};
export type LoadList = { tests: LoadTest[]; max_visitors: number; max_seconds: number; verified_domains: string[] };

export type AssessmentFinding = {
  kind: string; severity: string; path: string; field: string; observed: string; sent: string; times: number;
  request: { method: string; path: string; headers: Record<string, string> };
};
export type Assessment = {
  id: string; hostname: string; status: "running" | "finished" | "stopped" | "failed"; reason: string | null; by_name: string; created_at: number;
  result: { doing: string; requests: number; pages: number; fields: number; seconds: number; findings: AssessmentFinding[]; tests: Record<string, { places: number; found: number; state: string }> };
};
export type AssessmentList = { assessments: Assessment[]; hosts: string[]; max_requests: number; max_seconds: number; per_second: number };

const edgePath = (host: string) => `/api/edge/${encodeURIComponent(host)}`;

/** A link that opens one report without an account. */
export type ShareLink = { id: string; lang: "en" | "ar"; created_at: number; expires_at: number; opened: number; last_opened_at: number | null };

export const api = {
  machine: () => request<MachineView>("/api/machine"),
  assessments: () => request<AssessmentList>("/api/assessments"),
  startAssessment: (body: { host: string; authorization_confirmed: boolean }) =>
    request<Assessment>("/api/assessments", { method: "POST", body: JSON.stringify(body) }),
  stopAssessment: (id: string) => request<Assessment>(`/api/assessments/${encodeURIComponent(id)}/stop`, { method: "POST" }),
  loadTests: () => request<LoadList>("/api/load"),
  startLoad: (body: { host: string; pages: string[]; visitors: number; seconds: number; authorization_confirmed: boolean }) =>
    request<LoadTest>("/api/load", { method: "POST", body: JSON.stringify(body) }),
  stopLoad: (id: string) => request<LoadTest>(`/api/load/${encodeURIComponent(id)}/stop`, { method: "POST" }),
  edge: (host: string) => request<EdgeView>(edgePath(host)),
  edgeConnect: (host: string, token: string) => request<EdgeView>(`${edgePath(host)}/connect`, { method: "POST", body: JSON.stringify({ token }) }),
  edgeDisconnect: (host: string) => request<EdgeView>(`${edgePath(host)}/connect`, { method: "DELETE" }),
  edgeApply: (host: string, measures: string[]) =>
    request<EdgeView>(`${edgePath(host)}/apply`, { method: "POST", body: JSON.stringify({ measures, approved: true }) }),
  edgeRollback: (id: string) => request<EdgeView>(`/api/edge/changes/${encodeURIComponent(id)}/rollback`, { method: "POST" }),
  authOptions: () => request<{ signup: boolean }>("/api/auth/options"),
  me: () => request<Me>("/api/auth/me"),
  /** Same as me(), but 200 with `null` when signed out (no 401 noise on public pages). */
  session: () => request<{ me: Me | null }>("/api/auth/session"),
  /** Live demo of the preview's seeded synthetic run, in the landing snapshot's shape (404 unless enabled). */
  showcase: () => request<unknown>("/api/showcase"),
  showcaseArtifactUrl: (name: string) => `/api/showcase/artifacts/${encodeURIComponent(name)}`,
  login: (email: string, password: string) =>
    request<Me>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  register: (body: { email: string; password: string; display_name: string; org_name: string }) =>
    request<Me>("/api/auth/register", { method: "POST", body: JSON.stringify(body) }),
  logout: () => request<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  savePrefs: (prefs: ServerPrefs) =>
    request<{ prefs: ServerPrefs; stored: boolean }>("/api/me/prefs", { method: "PUT", body: JSON.stringify(prefs) }),
  updateOrg: (body: Partial<Pick<Org, "name" | "brand_accent" | "report_footer" | "white_label">> & { clear_brand_accent?: boolean }) =>
    request<Org>("/api/org", { method: "PUT", body: JSON.stringify(body) }),
  uploadLogo: (file: Blob) =>
    request<Org>("/api/org/logo", { method: "PUT", body: file, headers: { "Content-Type": "application/octet-stream" } }),
  deleteLogo: () => request<Org>("/api/org/logo", { method: "DELETE" }),
  logoUrl: (version: string) => `/api/org/logo?v=${encodeURIComponent(version)}`,
  reportHtmlUrl: (id: string, lang: string) => `/api/runs/${encodeURIComponent(id)}/report.html?lang=${lang === "ar" ? "ar" : "en"}`,
  config: () => request<ApiConfig>("/api/config"),
  verifyEmail: (token: string) => request<{ verified: boolean }>("/api/auth/verify-email", { method: "POST", body: JSON.stringify({ token }) }),
  resendVerification: () => request<{ sent: boolean }>("/api/auth/resend-verification", { method: "POST" }),
  requestReset: (email: string) => request<{ accepted: boolean }>("/api/auth/password-reset", { method: "POST", body: JSON.stringify({ email }) }),
  confirmReset: (token: string, password: string) =>
    request<{ reset: boolean }>("/api/auth/password-reset/confirm", { method: "POST", body: JSON.stringify({ token, password }) }),
  switchOrg: (org_id: string) => request<Me>("/api/auth/switch-org", { method: "POST", body: JSON.stringify({ org_id }) }),
  createOrg: (name: string) => request<Me>("/api/orgs", { method: "POST", body: JSON.stringify({ name }) }),
  members: () => request<{ members: Member[]; invitations: Invitation[] }>("/api/org/members"),
  invite: (email: string, role: "admin" | "member") =>
    request<Invitation>("/api/org/invitations", { method: "POST", body: JSON.stringify({ email, role }) }),
  revokeInvite: (id: string) => request<{ revoked: boolean }>(`/api/org/invitations/${encodeURIComponent(id)}`, { method: "DELETE" }),
  setRole: (userId: string, role: Org["role"]) =>
    request<{ members: Member[] }>(`/api/org/members/${encodeURIComponent(userId)}`, { method: "PUT", body: JSON.stringify({ role }) }),
  removeMember: (userId: string) => request<{ removed: boolean; left: boolean }>(`/api/org/members/${encodeURIComponent(userId)}`, { method: "DELETE" }),
  lookupInvite: (token: string) =>
    request<{ org_name: string; email: string; role: string; account_exists: boolean }>("/api/invitations/lookup", { method: "POST", body: JSON.stringify({ token }) }),
  acceptInvite: (body: { token: string; display_name?: string; password?: string }) =>
    request<Me>("/api/invitations/accept", { method: "POST", body: JSON.stringify(body) }),
  billing: () =>
    request<{ entitlement: Entitlement; catalogue: Quote[]; payments: Payment[]; provider: string; test_mode: boolean }>("/api/billing"),
  checkout: (item: string) =>
    request<{ payment: Payment; checkout_url: string }>("/api/billing/checkout", { method: "POST", body: JSON.stringify({ item }) }),
  payment: (id: string) => request<Payment>(`/api/billing/payments/${encodeURIComponent(id)}`),
  sandboxComplete: (id: string, outcome: "succeed" | "decline") =>
    request<{ payment: Payment; entitlement: Entitlement }>(`/api/billing/sandbox/${encodeURIComponent(id)}/complete`, {
      method: "POST",
      body: JSON.stringify({ outcome }),
    }),
  refund: (id: string) =>
    request<{ payment: Payment; entitlement: Entitlement }>(`/api/billing/payments/${encodeURIComponent(id)}/refund`, { method: "POST" }),
  domains: () => request<{ domains: Domain[]; required: boolean }>("/api/domains"),
  addDomain: (domain: string) => request<Domain>("/api/domains", { method: "POST", body: JSON.stringify({ domain }) }),
  verifyDomain: (id: string, method: "dns" | "http") =>
    request<Domain>(`/api/domains/${encodeURIComponent(id)}/verify`, { method: "POST", body: JSON.stringify({ method }) }),
  deleteDomain: (id: string) => request<{ deleted: boolean }>(`/api/domains/${encodeURIComponent(id)}`, { method: "DELETE" }),
  monitors: () =>
    request<{ monitors: MonitorSummary[]; allowed: number; used: number; intervals: number[]; verified_domains: string[] }>("/api/monitors"),
  addMonitor: (domain: string, interval_min: number) =>
    request<MonitorDetail>("/api/monitors", { method: "POST", body: JSON.stringify({ domain, interval_min }) }),
  monitor: (id: string) => request<MonitorDetail>(`/api/monitors/${encodeURIComponent(id)}`),
  updateMonitor: (id: string, body: { enabled?: boolean; interval_min?: number }) =>
    request<MonitorDetail>(`/api/monitors/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(body) }),
  deleteMonitor: async (id: string) => {
    const res = await fetch(`/api/monitors/${encodeURIComponent(id)}`, {
      method: "DELETE", credentials: "same-origin", headers: { "X-Requested-With": "siteveriq" },
    });
    if (!res.ok) throw await failure(res);
  },
  checkMonitor: (id: string) => request<MonitorDetail>(`/api/monitors/${encodeURIComponent(id)}/check`, { method: "POST" }),
  acceptBaseline: (id: string) => request<MonitorDetail>(`/api/monitors/${encodeURIComponent(id)}/baseline`, { method: "POST" }),
  recAction: (id: string, action: RecAction, note?: string) =>
    request<MonitorDetail>(`/api/recommendations/${encodeURIComponent(id)}/${action}`, {
      method: "POST",
      body: JSON.stringify({ note: note || null }),
    }),
  outbox: (to: string) =>
    request<{ messages: { subject: string; body: string; kind: string; created_at: number }[] }>(
      `/api/dev/outbox?to=${encodeURIComponent(to)}`,
    ),
  publicPlans: () => request<{ plans: PublicPlan[]; currency: string; test_mode: boolean }>("/api/public/plans"),
  exportUrl: "/api/org/export",
  deleteAccount: (password: string) =>
    request<{ deleted: boolean }>("/api/me/delete", { method: "POST", body: JSON.stringify({ password }) }),
  health: () => request<{ status: string; version: string; demo_inbox?: boolean; fixture_only?: boolean; showcase?: boolean; local?: boolean }>("/api/health"),
  local: () => request<LocalState>("/api/local"),
  localSession: (code: string) => request<Me>("/api/local/session", { method: "POST", body: JSON.stringify({ code }) }),
  localSeen: () => request("/api/local/seen", { method: "POST" }),
  localPractice: (on: boolean) => request<{ on: boolean; url: string }>("/api/local/practice", { method: "PUT", body: JSON.stringify({ on }) }),
  localRepaired: (on: boolean) => request("/api/local/practice/repaired", { method: "PUT", body: JSON.stringify({ on }) }),
  localOpenSite: (url: string) => request("/api/local/sites", { method: "POST", body: JSON.stringify({ url }) }),
  localCloseSite: (url: string) => request("/api/local/sites", { method: "DELETE", body: JSON.stringify({ url }) }),
  localModel: (on: boolean, model: string) => request("/api/local/model", { method: "PUT", body: JSON.stringify({ on, model }) }),
  localDays: (days: number) => request<{ forgotten: number }>("/api/local/days", { method: "PUT", body: JSON.stringify({ days }) }),
  localWipe: (confirm: string) => request("/api/local/wipe", { method: "POST", body: JSON.stringify({ confirm }) }),
  online: () => request<OnlineList>("/api/local/online"),
  onlineLook: (line: string) => request<{ server: string }>("/api/local/online/look", { method: "POST", body: JSON.stringify({ line }) }),
  onlineJoin: (body: { line: string; name: string; sites: Record<string, string>; agreed: boolean }) => request<OnlineList>("/api/local/online", { method: "POST", body: JSON.stringify(body) }),
  onlineChoose: (sites: Record<string, string>) => request<OnlineList>("/api/local/online", { method: "PUT", body: JSON.stringify({ sites }) }),
  onlineSend: () => request<OnlineList>("/api/local/online/send", { method: "POST" }),
  onlineLeave: (erase: boolean) => request<OnlineList & { heard: boolean }>(`/api/local/online?erase=${erase}`, { method: "DELETE" }),
  localStop: () => request("/api/local/stop", { method: "POST" }),
  deleteRun: (id: string) => request<{ deleted: number }>(`/api/runs/${encodeURIComponent(id)}`, { method: "DELETE" }),
  aiStatus: () => request<AIStatus>("/api/ai/status"),
  aiCheck: () => request<AIStatus>("/api/ai/check", { method: "POST" }),
  runs: () => request<{ runs: RunSummary[] }>("/api/runs"),
  run: (id: string) => request<RunDetail>(`/api/runs/${encodeURIComponent(id)}`),
  create: (body: Record<string, unknown>) => request<Run>("/api/runs", { method: "POST", body: JSON.stringify(body) }),
  cancel: (id: string) => request<Run>(`/api/runs/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  shares: (id: string) => request<{ shares: ShareLink[] }>(`/api/runs/${encodeURIComponent(id)}/shares`),
  share: (id: string, days: number, lang: "en" | "ar") =>
    request<{ share: ShareLink; path: string }>(`/api/runs/${encodeURIComponent(id)}/shares`, { method: "POST", body: JSON.stringify({ days, lang }) }),
  stopShare: (id: string, share: string) =>
    request<{ ok: boolean }>(`/api/runs/${encodeURIComponent(id)}/shares/${encodeURIComponent(share)}`, { method: "DELETE" }),
  connectors: () => request<{ connectors: Connector[]; max: number }>("/api/connectors"),
  connector: (id: string) => request<ConnectorDetail>(`/api/connectors/${encodeURIComponent(id)}`),
  connectorCode: (host: string) => request<{ code: string; host: string; expires_at: number }>("/api/connectors/codes", { method: "POST", body: JSON.stringify({ host }) }),
  tuneConnector: (id: string, body: Record<string, number>) => request<Connector>(`/api/connectors/${encodeURIComponent(id)}/settings`, { method: "PUT", body: JSON.stringify(body) }),
  acceptHeader: (id: string, header: string) => request<{ ok: boolean }>(`/api/connectors/${encodeURIComponent(id)}/accept`, { method: "POST", body: JSON.stringify({ header }) }),
  approveChange: (id: string, measure: string) => request<Connector>(`/api/connectors/${encodeURIComponent(id)}/changes`, { method: "POST", body: JSON.stringify({ measure }) }),
  withdrawChange: (id: string, change: string) => request<Connector>(`/api/connectors/${encodeURIComponent(id)}/changes/${encodeURIComponent(change)}`, { method: "DELETE" }),
  removeConnector: (id: string) => request<{ ok: boolean }>(`/api/connectors/${encodeURIComponent(id)}`, { method: "DELETE" }),
  computers: () => request<{ devices: Computer[]; max: number }>("/api/devices"),
  pairCode: () => request<{ code: string; expires_at: number }>("/api/devices/codes", { method: "POST" }),
  removeComputer: (id: string) => request<{ ok: boolean }>(`/api/devices/${encodeURIComponent(id)}`, { method: "DELETE" }),
  checkAgent: (mode: AgentMode["id"]) => request<{ models: ModelTrial[] }>("/api/agent/check", { method: "POST", body: JSON.stringify({ mode }) }),
  /** A further goal for the agent, or what it should leave out. */
  guide: (id: string, wish: { goal: string } | { skip: "test" | "goal" }) =>
    request<{ ok: boolean }>(`/api/runs/${id}/guide`, { method: "POST", body: JSON.stringify(wish) }),
  control: (id: string, action: "pause" | "resume" | "takeover" | "release") =>
    request<LiveControl>(`/api/runs/${encodeURIComponent(id)}/control`, { method: "POST", body: JSON.stringify({ action }) }),
  input: (id: string, event: LiveInput) =>
    request<{ ok: boolean }>(`/api/runs/${encodeURIComponent(id)}/input`, { method: "POST", body: JSON.stringify(event) }),
  artifactUrl: (id: string, name: string) => `/api/runs/${encodeURIComponent(id)}/artifacts/${encodeURIComponent(name)}`,
  fixPrompt: (id: string, lang: string, of: { finding?: string; engine?: string }) =>
    request<{ prompt: string; count: number; left_out: number }>(`/api/runs/${encodeURIComponent(id)}/fix-prompt?${new URLSearchParams({ lang, ...of })}`),
  recheck: (id: string, fingerprint: string) =>
    request<Recheck>(`/api/runs/${encodeURIComponent(id)}/findings/${encodeURIComponent(fingerprint)}/recheck`, { method: "POST" }),
  markFinding: (id: string, fingerprint: string, false_positive: boolean, note = "") =>
    request<{ standing: Standing; mark: Finding["mark"] | null }>(`/api/runs/${encodeURIComponent(id)}/findings/${encodeURIComponent(fingerprint)}/mark`,
      { method: "PUT", body: JSON.stringify({ false_positive, note }) }),
  rechecks: (id: string) => request<{ rechecks: Record<string, Recheck> }>(`/api/runs/${encodeURIComponent(id)}/rechecks`),
  reportUrl: (id: string) => `/api/runs/${encodeURIComponent(id)}/report.json`,
  defense: (id: string) => request<{ recommendations: DefenseRec[]; count: number }>(`/api/runs/${encodeURIComponent(id)}/defense`),
  intelligence: (id: string) => request<{ correlations: unknown[]; prioritized_order: string[]; summary: { text: Record<string, string>; stats: Record<string, unknown> } }>(`/api/runs/${encodeURIComponent(id)}/intelligence`),
  report: (id: string) => request<Report>(`/api/runs/${encodeURIComponent(id)}/report`),
  connectSource: (host: string, kind: string, data: unknown) =>
    request<unknown>(`/api/sites/${encodeURIComponent(host)}/sources/${kind}`, { method: "PUT", body: JSON.stringify(data) }),
  disconnectSource: (host: string, kind: string) => request<unknown>(`/api/sites/${encodeURIComponent(host)}/sources/${kind}`, { method: "DELETE" }),
  compare: (id: string, otherId: string) =>
    request<ScanComparison>(`/api/runs/${encodeURIComponent(id)}/compare/${encodeURIComponent(otherId)}`),
  history: (id: string) => request<{ runs: Run[] }>(`/api/runs/${encodeURIComponent(id)}/history`),
  reportPdfUrl: (id: string, lang: string) => `/api/runs/${encodeURIComponent(id)}/report.pdf?lang=${lang === "ar" ? "ar" : "en"}`,
  assistantModels: () => request<AssistantModels>("/api/assistant/models"),
  chooseModel: (choice: string | null) =>
    request<AssistantModels>("/api/assistant/models", { method: "PUT", body: JSON.stringify({ choice }) }),
  assistantStatus: () => request<AssistantStatus>("/api/assistant/status"),
  /** The answer as it is written: one JSON event per line. */
  assistantStream: async function* (body: Record<string, unknown>, signal: AbortSignal): AsyncGenerator<AssistantEvent> {
    const res = await fetch("/api/assistant/stream", {
      method: "POST", credentials: "same-origin", signal, body: JSON.stringify(body),
      headers: { "Content-Type": "application/json", "X-Requested-With": "siteveriq" },
    });
    if (!res.ok || !res.body) throw await failure(res);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let rest = "";
    for (;;) {
      const { done, value } = await reader.read();
      rest += decoder.decode(value, { stream: !done });
      const lines = rest.split("\n");
      rest = lines.pop() ?? "";
      for (const line of lines) if (line.trim()) yield JSON.parse(line) as AssistantEvent;
      if (done) return;
    }
  },
  dashboard: () => request<Dashboard>("/api/dashboard"),
  demo: () => request<DemoState>("/api/demo"),
  setDemoShop: (fixed: boolean) => request<DemoState>("/api/demo/shop", { method: "POST", body: JSON.stringify({ fixed }) }),
  monitorTimeline: (mid: string) => request<{
    monitor_id: string; domain: string; total_alerts: number; open_alerts: number;
    events: { type: string; at: number; key?: string; severity?: string; status?: string; by?: string; note?: string; trigger?: string; response_ms?: number; http_status?: number; params?: Record<string, unknown> }[];
  }>(`/api/monitors/${encodeURIComponent(mid)}/timeline`),
  vulnerabilities: (runId: string) => request<VulnLookup>(`/api/runs/${encodeURIComponent(runId)}/vulnerabilities`),

  // Phase 4: Schedules
  schedules: () => request<{ schedules: Schedule[] }>("/api/schedules"),
  createSchedule: (body: { domain: string; cron_expr: string; authorization_confirmed: boolean }) =>
    request<Schedule>("/api/schedules", { method: "POST", body: JSON.stringify(body) }),
  deleteSchedule: async (id: string) => {
    const res = await fetch(`/api/schedules/${encodeURIComponent(id)}`, {
      method: "DELETE", credentials: "same-origin", headers: { "X-Requested-With": "siteveriq" },
    });
    if (!res.ok) throw await failure(res);
  },

  // Phase 4: Audit log
  auditLog: (params?: { action?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params?.action) qs.set("action", params.action);
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.offset) qs.set("offset", String(params.offset));
    return request<{ events: AuditEvent[]; count: number }>(`/api/audit?${qs}`);
  },

  // Phase 4: Queue status
  queueStatus: () => request<{ active: number; max_concurrent: number; org_active: number; max_per_org: number }>("/api/queue"),
};

export type Schedule = {
  id: string;
  org_id: string;
  domain: string;
  cron_expr: string;
  next_run: number;
  enabled: boolean;
  created_at: number;
  last_run_id: string | null;
  /** Why the last firing did not start a scan. */
  last_error: string | null;
};

export type AuditEvent = {
  id: string;
  ts: number;
  action: string;
  user_id: string | null;
  resource_type: string | null;
  resource_id: string | null;
  detail: string | null;
  ip: string | null;
};

export const ACTIVE = new Set(["queued", "running"]);
