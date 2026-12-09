"use client";

import type { SeverityCounts } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { formatNumber, formatPercent } from "@/app/ui";

export const SEVS = ["high", "medium", "low", "info"] as const;
export const MIN_RUNS_FOR_TREND = 3;

export function total(counts: SeverityCounts): number {
  return SEVS.reduce((a, s) => a + (counts[s] ?? 0), 0);
}

/** Labelled breakdown: one row per severity with its count, share and a proportional bar. */
export function SeverityBreakdown({ counts }: { counts: SeverityCounts }) {
  const { t, lang } = usePrefs();
  const sum = total(counts);
  return (
    <ul className="sevlist" data-testid="severity-breakdown">
      {SEVS.map((s) => {
        const n = counts[s] ?? 0;
        const pct = sum ? Math.round((n / sum) * 100) : 0;
        return (
          <li key={s}>
            <span className="sevlist-label">
              <i className={`dot dot-${s}`} aria-hidden="true" />
              {t(`sev.${s}`)}
            </span>
            <span className="sevlist-track" aria-hidden="true">
              <span style={{ width: `${pct}%`, background: `var(--chart-${s})` }} />
            </span>
            <span className="sevlist-value">
              <strong>{formatNumber(n, lang)}</strong>
              <span className="muted"> · {formatPercent(pct, lang)}</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Compact per-run counts, e.g. "3 high · 4 medium". Only non-zero severities are listed. */
export function SeverityChips({ counts }: { counts: SeverityCounts }) {
  const { t, lang } = usePrefs();
  const parts = SEVS.filter((s) => (counts[s] ?? 0) > 0);
  if (!parts.length) return <span className="muted">{t("noFindings")}</span>;
  return (
    <span className="chips">
      {parts.map((s) => (
        <span key={s} className={`chip chip-${s}`}>
          <i className={`dot dot-${s}`} aria-hidden="true" />
          {formatNumber(counts[s], lang)} {t(`sev.${s}`)}
        </span>
      ))}
    </span>
  );
}

/** Findings per finished run, oldest to newest. Rendered only with enough history (see MIN_RUNS_FOR_TREND). */
export function RunsChart({ runs }: { runs: { id: string; findings: SeverityCounts; created_at: number }[] }) {
  const { t, lang } = usePrefs();
  const data = [...runs].reverse();
  const W = 720, H = 160, top = 22, bottom = 22, side = 12;
  const max = Math.max(1, ...data.map((r) => total(r.findings)));
  const step = (W - side * 2) / data.length;
  const bw = Math.min(40, step * 0.56);
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby="runs-chart-title" style={{ direction: "ltr" }}>
      <title id="runs-chart-title">
        {t("trendTitle")}: {data.map((r) => formatNumber(total(r.findings), lang)).join(", ")}
      </title>
      <line x1={side} x2={W - side} y1={H - bottom} y2={H - bottom} stroke="var(--line)" />
      {data.map((r, i) => {
        const x = side + i * step + (step - bw) / 2;
        let y = H - bottom;
        const sum = total(r.findings);
        return (
          <g key={r.id}>
            {SEVS.map((s) => {
              const h = ((r.findings[s] ?? 0) / max) * (H - top - bottom);
              y -= h;
              return <rect key={s} x={x} y={y} width={bw} height={h} fill={`var(--chart-${s})`} />;
            })}
            <text x={x + bw / 2} y={y - 6} textAnchor="middle" fontSize="12" fill="var(--text)" fontWeight="600">
              {formatNumber(sum, lang)}
            </text>
            <text x={x + bw / 2} y={H - 6} textAnchor="middle" fontSize="11" fill="var(--muted)">
              #{formatNumber(i + 1, lang)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
