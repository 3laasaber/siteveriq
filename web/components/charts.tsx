"use client";

import { useEffect, useRef, useState } from "react";
import type { SeverityCounts } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { formatNumber, formatPercent, formatTime } from "@/app/ui";

export const SEVS = ["critical", "high", "medium", "low", "info"] as const;

export function total(counts: SeverityCounts): number {
  return SEVS.reduce((a, s) => a + (counts[s] ?? 0), 0);
}

/** Labelled breakdown: one row per severity with its count, share and a proportional bar. */
export function SeverityBreakdown({ counts }: { counts: SeverityCounts }) {
  const { t, lang } = usePrefs();
  const sum = total(counts);
  return (
    <ul className="sevlist" data-testid="severity-breakdown">
      {SEVS.filter((s) => s !== "critical" || counts.critical).map((s) => {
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

/** Score of one site, oldest to newest, on a fixed 0 to 100 scale. Each point names its own value and date. */
export function ScoreTrend({ points }: { points: { run_id: string; at: number; score: number | null }[] }) {
  const { t, lang } = usePrefs();
  const data = points.filter((p): p is { run_id: string; at: number; score: number } => p.score !== null);
  // Drawn at its real width, so that the labels keep their size on a phone.
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(720);
  useEffect(() => {
    const o = new ResizeObserver(([e]) => e.contentRect.width && setW(Math.round(e.contentRect.width)));
    o.observe(box.current!);
    return () => o.disconnect();
  }, []);
  const H = 220, top = 26, bottom = 26, side = 36;
  const x = (i: number) => side + (i * (W - side * 2)) / Math.max(1, data.length - 1);
  const y = (v: number) => top + ((100 - v) / 100) * (H - top - bottom);
  const last = data.length - 1;
  return (
    <div ref={box}>
      <svg className="chart trend" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${t("dash.trend")}: ${data.map((p) => p.score).join(", ")}`}
        style={{ direction: "ltr" }}>
        {[0, 50, 100].map((v) => (
          <g key={v}>
            <line x1={side} x2={W - side} y1={y(v)} y2={y(v)} stroke="var(--line)" />
            <text x={side - 8} y={y(v) + 4} textAnchor="end" fontSize="12" fill="var(--muted)">{formatNumber(v, lang)}</text>
          </g>
        ))}
        <polyline points={data.map((p, i) => `${x(i)},${y(p.score)}`).join(" ")} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" />
        {data.map((p, i) => (
          <g key={p.run_id} className="trend-point">
            <title>{`${p.score} · ${formatTime(p.at, lang)}`}</title>
            <circle cx={x(i)} cy={y(p.score)} r="18" fill="transparent" />
            <circle cx={x(i)} cy={y(p.score)} r="5" fill="var(--accent)" stroke="var(--surface)" strokeWidth="2" />
            {(i === 0 || i === last) && (
              <text x={x(i)} y={y(p.score) - 12} textAnchor="middle" fontSize="14" fontWeight="700" fill="var(--text)">{p.score}</text>
            )}
          </g>
        ))}
      </svg>
      <details>
        <summary>{t("dash.table")}</summary>
        <table className="checks-table">
          <thead><tr><th>{t("dash.date")}</th><th>{t("score")}</th></tr></thead>
          <tbody>{data.map((p) => <tr key={p.run_id}><td>{formatTime(p.at, lang)}</td><td>{p.score}</td></tr>)}</tbody>
        </table>
      </details>
    </div>
  );
}
