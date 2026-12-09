"use client";

import type { SeverityCounts } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { formatNumber } from "@/app/ui";

const SEVS = ["high", "medium", "low", "info"] as const;

export function SeverityBar({ counts }: { counts: SeverityCounts }) {
  const { t, lang } = usePrefs();
  const total = SEVS.reduce((a, s) => a + counts[s], 0);
  return (
    <div>
      <div className="sevbar" role="img" aria-label={SEVS.map((s) => `${t(`sev.${s}`)} ${counts[s]}`).join(", ")}>
        {SEVS.map((s) => (
          <span key={s} style={{ flexGrow: total ? counts[s] : 0, background: `var(--chart-${s})` }} />
        ))}
      </div>
      <div className="legend">
        {SEVS.map((s) => (
          <span key={s}>
            <i style={{ background: `var(--chart-${s})` }} aria-hidden="true" />
            {t(`sev.${s}`)} <strong>{formatNumber(counts[s], lang)}</strong>
          </span>
        ))}
      </div>
    </div>
  );
}

/** Stacked bars of findings per run, oldest to newest. Bars animate only when real data changes. */
export function RunsChart({ runs }: { runs: { id: string; findings: SeverityCounts; created_at: number }[] }) {
  const { t, lang } = usePrefs();
  const data = [...runs].reverse();
  const W = 640, H = 180, pad = 24;
  const max = Math.max(1, ...data.map((r) => SEVS.reduce((a, s) => a + r.findings[s], 0)));
  const bw = data.length ? Math.min(44, (W - pad * 2) / data.length - 10) : 0;
  const step = data.length ? (W - pad * 2) / data.length : 0;
  return (
    <figure style={{ margin: 0 }}>
      <svg className="chart" viewBox={`0 0 ${W} ${H + 20}`} role="img" aria-labelledby="runs-chart-title" style={{ direction: "ltr" }}>
        <title id="runs-chart-title">
          {t("findingsPerRun")}: {data.map((r) => SEVS.reduce((a, s) => a + r.findings[s], 0)).join(", ")}
        </title>
        <line x1={pad} x2={W - pad} y1={H} y2={H} stroke="var(--line)" />
        {data.map((r, i) => {
          let y = H;
          const x = pad + i * step + (step - bw) / 2;
          return (
            <g key={r.id}>
              {SEVS.map((s) => {
                const h = (r.findings[s] / max) * (H - pad);
                y -= h;
                return <rect key={s} x={x} y={y} width={bw} height={h} rx={3} fill={`var(--chart-${s})`} />;
              })}
            </g>
          );
        })}
        <text x={pad} y={H + 16} fontSize="11" fill="var(--muted)">
          {formatNumber(0, lang)}
        </text>
        <text x={pad} y={pad - 6} fontSize="11" fill="var(--muted)">
          {formatNumber(max, lang)}
        </text>
      </svg>
    </figure>
  );
}
