import data from "@/public/demo/snapshot.json";
import type { TimelineStep } from "@/components/Evidence";

/** Shape of public/demo/snapshot.json, written by `python -m siteveriq.demo_snapshot` from a real run. */
export type Snapshot = {
  /** Set by the preview's /api/showcase: the seeded run read at request time instead of the committed export. */
  live?: boolean;
  provenance: { run_id?: string; finished_at: number; created_at: number; exported_at?: number; planner: string };
  evidence?: { screenshots: number; intact: number };
  run: { status: string; max_steps: number; max_seconds: number;
    usage: { steps: number; browser_seconds: number; ai_cost_usd: number; [k: string]: unknown } };
  score: number;
  cost: { run_usd: number; ai_usd: number };
  steps: TimelineStep[];
  findings: {
    fingerprint: string; kind: string; severity: "high" | "medium" | "low" | "info"; url: string | null;
    step_idx: number | null; text: Record<"en" | "ar", { title: string; detail: string; why?: string; fix?: string }>;
    evidence: { screenshot?: string; [k: string]: unknown };
  }[];
  defects: { key: string; description: string; found: boolean; finding: string | null }[];
  monitor: null | {
    status: string;
    recommendations: { key: string; status: string; proposal: { change: string; rollback: string } | null }[];
  };
};

export const snapshot = data as unknown as Snapshot;
