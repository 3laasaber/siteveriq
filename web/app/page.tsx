"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { RunsChart, SeverityBar } from "@/components/charts";
import { api, type Overview } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { StatusBadge, formatNumber, formatTime } from "./ui";

export default function OverviewPage() {
  const { t, lang } = usePrefs();
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const load = useCallback(async () => {
    try {
      const o = await api.overview();
      setData(o);
      setError(null);
      const active = (o.status_counts.running ?? 0) + (o.status_counts.queued ?? 0);
      if (active) timer.current = setTimeout(load, 2500);
    } catch {
      setError(t("apiDown"));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    load();
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [load]);

  const latest = data?.recent[0];
  return (
    <>
      <h1>{t("overviewTitle")}</h1>
      <p className="muted">{t("overviewLead")}</p>
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
      {!data && !error && <p>{t("loading")}</p>}
      {data && data.totals.runs === 0 && (
        <section className="card hero" style={{ marginTop: 16 }}>
          <p>{t("noData")}</p>
          <Link className="button" href="/runs/new">
            {t("startFirst")}
          </Link>
        </section>
      )}
      {data && data.totals.runs > 0 && (
        <div className="bento enter" style={{ marginTop: 18 }} data-testid="overview">
          <section className="card hero span-5" style={{ ["--i" as string]: 0 }}>
            <span className="eyebrow">{t("findingsBySeverity")}</span>
            <div className="metric-value" style={{ margin: "8px 0 12px" }}>
              {formatNumber(Object.values(data.findings_by_severity).reduce((a, b) => a + b, 0), lang)}
            </div>
            <SeverityBar counts={data.findings_by_severity} />
          </section>
          <section className="card span-7" style={{ ["--i" as string]: 1 }}>
            <span className="eyebrow">{t("findingsPerRun")}</span>
            <RunsChart runs={data.recent} />
          </section>
          <section className="card span-3" style={{ ["--i" as string]: 2 }}>
            <div className="metric-label">{t("totalRuns")}</div>
            <div className="metric-value" data-testid="total-runs">{formatNumber(data.totals.runs, lang)}</div>
          </section>
          <section className="card span-3" style={{ ["--i" as string]: 3 }}>
            <div className="metric-label">{t("totalSteps")}</div>
            <div className="metric-value">{formatNumber(data.totals.steps, lang)}</div>
          </section>
          <section className="card span-3" style={{ ["--i" as string]: 4 }}>
            <div className="metric-label">{t("totalBrowser")}</div>
            <div className="metric-value">
              {formatNumber(Math.round(data.totals.browser_seconds), lang)} {t("seconds")}
            </div>
          </section>
          <section className="card span-3" style={{ ["--i" as string]: 5 }}>
            <div className="metric-label">{t("totalAiCost")}</div>
            <div className="metric-value">${formatNumber(data.totals.ai_cost_usd, lang)}</div>
          </section>
          {latest && (
            <section className="card span-8" style={{ ["--i" as string]: 6 }}>
              <span className="eyebrow">{t("latestRun")}</span>
              <h2 style={{ marginTop: 6 }}>
                <Link href={`/runs/${latest.id}`} className="mono" dir="ltr">
                  {latest.target_url}
                </Link>
              </h2>
              <div className="toolbar">
                <StatusBadge status={latest.status} />
                <span className="muted">{formatTime(latest.created_at, lang)}</span>
                <span className="muted">
                  {formatNumber(latest.steps, lang)} {t("steps")}
                </span>
              </div>
              <SeverityBar counts={latest.findings} />
              <p style={{ marginTop: 12 }}>
                <Link href="/runs">{t("viewAll")}</Link>
              </p>
            </section>
          )}
          <section className="card span-4" style={{ ["--i" as string]: 7 }}>
            <span className="eyebrow">{t("defense")}</span>
            <p style={{ marginTop: 8 }} className="muted">
              {t("defenseNote")}
            </p>
            <span className="eyebrow" style={{ display: "block", marginTop: 12 }}>
              {t("costs")}
            </span>
            <p className="muted" style={{ marginTop: 6 }}>
              {t("costsNote")}
            </p>
          </section>
        </div>
      )}
    </>
  );
}
