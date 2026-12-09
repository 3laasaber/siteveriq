export type Usage = Record<string, unknown> & {
  steps?: number;
  ai_cost_usd?: number;
  skipped?: { url?: string; form?: string; reason: string }[];
};

export type Run = {
  id: string;
  target_url: string;
  origin: string;
  planner: "heuristic" | "ai";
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

export type Finding = {
  fingerprint: string;
  kind: string;
  severity: "high" | "medium" | "low" | "info";
  title: string;
  detail: string;
  url: string | null;
  step_idx: number | null;
  evidence: Record<string, unknown>;
  occurrences: number;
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
    new_findings: number;
    candidate_id: string;
    kind: string;
    title?: string;
  };
  url: string | null;
  status_code: number | null;
  screenshot: string | null;
  duration_ms: number;
};

export type RunEvent = { seq: number; at: number; level: string; message: string; data: Record<string, unknown> };
export type RunDetail = Run & { steps: Step[]; findings: Finding[]; events: RunEvent[] };

export type ApiConfig = {
  ai: { provider: string; model: string; configured: boolean; missing: string[] };
  limits: { max_steps: number; max_seconds: number; max_ai_cost_usd: number };
  auth_required: boolean;
};

export type SeverityCounts = { high: number; medium: number; low: number; info: number };
export type Overview = {
  status_counts: Record<string, number>;
  totals: { runs: number; steps: number; browser_seconds: number; ai_cost_usd: number; ai_calls: number; links_checked: number; blocked_requests: number };
  findings_by_severity: SeverityCounts;
  recent: { id: string; target_url: string; status: Run["status"]; planner: string; created_at: number; stop_reason: string | null; steps: number; ai_cost_usd: number; findings: SeverityCounts }[];
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { ...init, headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) }, cache: "no-store" });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      const d = body.detail;
      message = typeof d === "string" ? d : d?.message ? `${d.message} ${(d.missing ?? []).join("; ")}` : JSON.stringify(d);
    } catch {
      /* keep status text */
    }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  config: () => request<ApiConfig>("/api/config"),
  overview: () => request<Overview>("/api/overview"),
  runs: () => request<{ runs: Run[] }>("/api/runs"),
  run: (id: string) => request<RunDetail>(`/api/runs/${encodeURIComponent(id)}`),
  create: (body: Record<string, unknown>) => request<Run>("/api/runs", { method: "POST", body: JSON.stringify(body) }),
  cancel: (id: string) => request<Run>(`/api/runs/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  artifactUrl: (id: string, name: string) => `/api/runs/${encodeURIComponent(id)}/artifacts/${encodeURIComponent(name)}`,
  reportUrl: (id: string) => `/api/runs/${encodeURIComponent(id)}/report.json`,
};

export const ACTIVE = new Set(["queued", "running"]);
