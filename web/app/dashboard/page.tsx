"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { Icon } from "@/components/Icon";
import { formatTime } from "../ui";

type DashboardData = {
  total_runs: number;
  completed_runs: number;
  total_findings_last_10: number;
  severity_breakdown: Record<string, number>;
  engine_breakdown: Record<string, number>;
  recent_runs: {
    id: string;
    target: string;
    status: string;
    created_at: number;
    finding_count: number | null;
  }[];
};

const SEV_COLORS: Record<string, string> = {
  high: "#ef4444",
  medium: "#f59e0b",
  low: "#3b82f6",
  info: "#6b7280",
};

function StatCard({ label, value, icon }: { label: string; value: string | number; icon: string }) {
  return (
    <div className="card" style={{ padding: "1rem", textAlign: "center", flex: "1 1 150px" }}>
      <Icon name={icon} size={20} />
      <div style={{ fontSize: "1.5rem", fontWeight: 700, marginTop: 4 }}>{value}</div>
      <div style={{ fontSize: "0.8rem", opacity: 0.6 }}>{label}</div>
    </div>
  );
}

export default function DashboardPage() {
  const { t, lang } = usePrefs();
  const [data, setData] = useState<DashboardData | null>(null);

  useEffect(() => {
    api.dashboard().then(setData).catch(() => {});
  }, []);

  if (!data) {
    return (
      <main className="page-narrow">
        <header className="page-header">
          <h1><Icon name="dashboard" size={24} /> {t("dashboard")}</h1>
        </header>
        <p style={{ opacity: 0.5, textAlign: "center" }}>Loading…</p>
      </main>
    );
  }

  const sevEntries = Object.entries(data.severity_breakdown);
  const sevTotal = sevEntries.reduce((s, [, v]) => s + v, 0) || 1;

  return (
    <main className="page-narrow" style={{ maxWidth: 800 }}>
      <header className="page-header">
        <h1><Icon name="dashboard" size={24} /> {t("dashboard")}</h1>
      </header>

      <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", marginBottom: "1.5rem" }}>
        <StatCard label={t("totalRuns")} value={data.total_runs} icon="play" />
        <StatCard label={t("completedRuns")} value={data.completed_runs} icon="check" />
        <StatCard
          label={t("findingsOverview")}
          value={data.total_findings_last_10}
          icon="alert-triangle"
        />
      </div>

      {sevEntries.length > 0 && (
        <div className="card" style={{ padding: "1rem", marginBottom: "1.5rem" }}>
          <h3 style={{ fontSize: "0.9rem", marginBottom: "0.75rem" }}>{t("findingsOverview")}</h3>
          <div style={{ display: "flex", borderRadius: 6, overflow: "hidden", height: 24 }}>
            {sevEntries.map(([sev, count]) => (
              <div
                key={sev}
                style={{
                  width: `${(count / sevTotal) * 100}%`,
                  background: SEV_COLORS[sev] || "#888",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  color: "#fff",
                  fontSize: "0.7rem",
                  fontWeight: 600,
                  minWidth: count > 0 ? 20 : 0,
                }}
                title={`${sev}: ${count}`}
              >
                {count > 0 ? count : ""}
              </div>
            ))}
          </div>
          <div style={{ display: "flex", gap: "1rem", marginTop: 8, fontSize: "0.75rem" }}>
            {sevEntries.map(([sev, count]) => (
              <span key={sev}>
                <span style={{ color: SEV_COLORS[sev] || "#888" }}>●</span> {sev}: {count}
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="card" style={{ padding: "1rem" }}>
        <h3 style={{ fontSize: "0.9rem", marginBottom: "0.75rem" }}>{t("recentRuns")}</h3>
        {data.recent_runs.length === 0 ? (
          <p style={{ opacity: 0.5 }}>{lang === "ar" ? "لا توجد عمليات فحص بعد." : "No runs yet."}</p>
        ) : (
          <table style={{ width: "100%", fontSize: "0.85rem", borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ borderBottom: "1px solid var(--border)", opacity: 0.7 }}>
                <th style={{ textAlign: "start", padding: "0.25rem 0" }}>Target</th>
                <th style={{ textAlign: "start", padding: "0.25rem 0" }}>Status</th>
                <th style={{ textAlign: "end", padding: "0.25rem 0" }}>Findings</th>
                <th style={{ textAlign: "end", padding: "0.25rem 0" }}>Date</th>
              </tr>
            </thead>
            <tbody>
              {data.recent_runs.map((r) => (
                <tr key={r.id} style={{ borderBottom: "1px solid var(--border)" }}>
                  <td style={{ padding: "0.4rem 0" }}>
                    <Link href={`/runs/${r.id}`} style={{ color: "var(--accent)" }}>
                      {(r.target || r.id).length > 30 ? (r.target || r.id).slice(0, 30) + "…" : r.target || r.id}
                    </Link>
                  </td>
                  <td style={{ padding: "0.4rem 0" }}>
                    <span style={{
                      padding: "2px 8px",
                      borderRadius: 4,
                      fontSize: "0.75rem",
                      background: r.status === "completed" ? "#22c55e20" : "#f59e0b20",
                      color: r.status === "completed" ? "#22c55e" : "#f59e0b",
                    }}>
                      {r.status}
                    </span>
                  </td>
                  <td style={{ textAlign: "end", padding: "0.4rem 0" }}>
                    {r.finding_count ?? "—"}
                  </td>
                  <td style={{ textAlign: "end", padding: "0.4rem 0", fontSize: "0.8rem", opacity: 0.6 }}>
                    {r.created_at ? formatTime(r.created_at, lang) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </main>
  );
}
