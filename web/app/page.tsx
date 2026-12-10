"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { MIN_RUNS_FOR_TREND, RunsChart, SeverityBreakdown, SeverityChips, total } from "@/components/charts";
import { Icon } from "@/components/Icon";
import { ACTIVE, api, type ApiConfig, type Overview, type RunDetail } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { StatusBadge, formatNumber, formatTime, formatUsd } from "./ui";

function Kpi({ icon, label, value, testId }: { icon: string; label: string; value: string; testId?: string }) {
  return (
    <div className="kpi">
      <span className="kpi-icon">
        <Icon name={icon} size={18} />
      </span>
      <span className="kpi-label">{label}</span>
      <span className="kpi-value" data-testid={testId}>
        {value}
      </span>
    </div>
  );
}

function Service({ icon, name, state, note, ok, testId }: { icon: string; name: string; state: string; note: string; ok: boolean; testId: string }) {
  return (
    <li className="service" data-testid={testId} data-ok={ok}>
      <span className="kpi-icon">
        <Icon name={icon} size={18} />
      </span>
      <span className="service-text">
        <span className="service-name">
          {name} <span className={`pill ${ok ? "pill-ok" : "pill-off"}`}>{state}</span>
        </span>
        <span className="help">{note}</span>
      </span>
    </li>
  );
}

/** The latest run as a strip of steps: one segment per step, sized by its duration, red where it found something. */
function ScanStrip({ runId, active }: { runId: string; active: boolean }) {
  const { t, lang } = usePrefs();
  const [run, setRun] = useState<RunDetail | null>(null);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | null = null;
    let alive = true;
    const load = () =>
      api
        .run(runId)
        .then((r) => {
          if (!alive) return;
          setRun(r);
          if (ACTIVE.has(r.status)) timer = setTimeout(load, 2000);
        })
        .catch(() => undefined);
    load();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, [runId, active]);
  if (!run) return null;
  const total = run.steps.reduce((a, s) => a + (s.duration_ms || 0), 0) || 1;
  return (
    <section className="card area-strip" aria-labelledby="strip-h" data-testid="scan-strip">
      <div className="card-head">
        <h2 id="strip-h">{t("ov.timeline")}</h2>
        <span className="help">
          {formatNumber(run.steps.length, lang)} / {formatNumber(run.max_steps, lang)} {t("steps")}
        </span>
      </div>
      <ol className="strip" aria-label={t("ov.timeline")}>
        {run.steps.map((s) => (
          <li
            key={s.idx}
            style={{ flexGrow: Math.max(1, Math.round(((s.duration_ms || 0) / total) * 100)) }}
            data-found={s.outcome.new_findings > 0 || undefined}
            title={`${t("step")} ${s.idx} · ${s.outcome.kind} · ${s.duration_ms} ms`}
          >
            <span className="visually-hidden">
              {t("step")} {s.idx}: {s.outcome.kind}
              {s.outcome.new_findings > 0 ? `, +${s.outcome.new_findings} ${t("tl.newFindings")}` : ""}
            </span>
          </li>
        ))}
        {ACTIVE.has(run.status) &&
          Array.from({ length: Math.max(0, run.max_steps - run.steps.length) }, (_, i) => <li key={`p${i}`} className="pending" aria-hidden="true" />)}
      </ol>
      <p className="strip-legend help">
        <span><i className="dot dot-high" aria-hidden="true" /> {t("tl.newFindings")}</span>
        <Link href={`/runs/${run.id}`} className="text-link">{t("ev.title")}</Link>
      </p>
    </section>
  );
}

export default function OverviewPage() {
  const { t, lang } = usePrefs();
  const [data, setData] = useState<Overview | null>(null);
  const [config, setConfig] = useState<ApiConfig | null>(null);
  const [payProvider, setPayProvider] = useState<string | null>(null);
  const [monitoring, setMonitoring] = useState<{ used: number; allowed: number } | null>(null);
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
    api.config().then(setConfig).catch(() => setConfig(null));
    // The Services card reports what the API says is connected, never a fixed label.
    api.billing().then((b) => setPayProvider(b.provider)).catch(() => setPayProvider(null));
    api.monitors().then((m) => setMonitoring({ used: m.used, allowed: m.allowed })).catch(() => setMonitoring(null));
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [load]);

  const latest = data?.recent[0];
  const finished = data?.recent.filter((r) => !ACTIVE.has(r.status)) ?? [];
  const findingsTotal = data ? total(data.findings_by_severity) : 0;
  const aiOn = config?.ai.configured ?? false;
  const payTest = payProvider === "sandbox" || payProvider === "stripe_test";
  const monOn = (monitoring?.used ?? 0) > 0;

  return (
    <>
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
      {!data && !error && <p className="muted">{t("loading")}</p>}
      {data && data.totals.runs === 0 && (
        <section className="card spotlight empty-state">
          <h2>{t("noData")}</h2>
          <Link className="button" href="/runs/new">
            <Icon name="play" size={18} />
            {t("startFirst")}
          </Link>
        </section>
      )}
      {data && data.totals.runs > 0 && (
        <div className="dash enter" data-testid="overview">
          <section className="card spotlight area-latest" style={{ ["--i" as string]: 0 }} aria-labelledby="latest-h">
            <div className="spotlight-head">
              <h2 id="latest-h" className="eyebrow">
                {t("latestRun")}
              </h2>
              <Link className="button" href="/runs/new">
                <Icon name="play" size={18} />
                {t("newRun")}
              </Link>
            </div>
            {latest && (
              <>
                <Link href={`/runs/${latest.id}`} className="latest-target mono" dir="ltr">
                  {latest.target_url}
                </Link>
                <div className="meta-row">
                  <StatusBadge status={latest.status} />
                  <span>{formatTime(latest.created_at, lang)}</span>
                  <span>
                    {formatNumber(latest.steps, lang)} {t("steps")}
                  </span>
                </div>
                <SeverityChips counts={latest.findings} />
              </>
            )}
          </section>

          <section className="card kpis area-kpis" style={{ ["--i" as string]: 1 }} aria-label={t("totals")}>
            <Kpi icon="runs" label={t("totalRuns")} value={formatNumber(data.totals.runs, lang)} testId="total-runs" />
            <Kpi icon="steps" label={t("totalSteps")} value={formatNumber(data.totals.steps, lang)} />
            <Kpi
              icon="clock"
              label={t("totalBrowser")}
              value={`${formatNumber(Math.round(data.totals.browser_seconds), lang)} ${t("seconds")}`}
            />
            <Kpi icon="coin" label={t("totalAiCost")} value={formatUsd(data.totals.ai_cost_usd, lang)} />
          </section>

          <section className="card area-severity" style={{ ["--i" as string]: 2 }} aria-labelledby="sev-h">
            <div className="card-head">
              <h2 id="sev-h">{t("findingsBySeverity")}</h2>
              <span className="card-figure">{formatNumber(findingsTotal, lang)}</span>
            </div>
            <SeverityBreakdown counts={data.findings_by_severity} />
          </section>

          {latest && <ScanStrip runId={latest.id} active={ACTIVE.has(latest.status)} />}

          <section className="card area-recent" style={{ ["--i" as string]: 3 }} aria-labelledby="recent-h">
            <div className="card-head">
              <h2 id="recent-h">{t("earlierRuns")}</h2>
              <Link href="/runs" className="text-link">
                {t("viewAll")}
              </Link>
            </div>
            {data.recent.length < 2 && <p className="help">{t("noEarlierRuns")}</p>}
            <ol className="runlist">
              {data.recent.slice(1, 6).map((r) => (
                <li key={r.id}>
                  <Link href={`/runs/${r.id}`} className="runlist-target mono" dir="ltr">
                    {r.target_url}
                  </Link>
                  <span className="runlist-meta">
                    <StatusBadge status={r.status} />
                    <span>{formatTime(r.created_at, lang)}</span>
                    <span>
                      {formatNumber(r.steps, lang)} {t("steps")}
                    </span>
                  </span>
                  <SeverityChips counts={r.findings} />
                </li>
              ))}
            </ol>
            {finished.length < MIN_RUNS_FOR_TREND && (
              <p className="help" data-testid="trend-pending">
                {t("trendNeedsData")}
              </p>
            )}
          </section>

          <section className="card area-services" style={{ ["--i" as string]: 4 }} aria-labelledby="svc-h">
            <h2 id="svc-h">{t("services")}</h2>
            <ul className="services">
              <Service
                icon="sparkle"
                testId="svc-ai"
                name={t("svc.ai")}
                ok={aiOn}
                state={aiOn ? t("configured") : t("unavailable")}
                note={aiOn ? t("svcAiOn") : t("svcAiOff")}
              />
              <Service
                icon="card"
                testId="svc-payments"
                name={t("svc.payments")}
                ok={payTest}
                state={payTest ? t("svcTestMode") : t("unavailable")}
                note={payProvider === "sandbox" ? t("svcPaymentsSandbox") : payProvider === "stripe_test" ? t("svcPaymentsStripeTest") : t("svcPaymentsOff")}
              />
              <Service
                icon="shield"
                testId="svc-defense"
                name={t("svc.defense")}
                ok={monOn}
                state={monOn ? t("svcActive") : t("svcIdle")}
                note={
                  monOn && monitoring
                    ? t("svcDefenseOn").replace("{used}", formatNumber(monitoring.used, lang)).replace("{allowed}", formatNumber(monitoring.allowed, lang))
                    : t("svcDefenseNone")
                }
              />
            </ul>
          </section>

          {finished.length >= MIN_RUNS_FOR_TREND && (
            <section className="card area-trend" style={{ ["--i" as string]: 5 }} aria-labelledby="trend-h">
              <h2 id="trend-h">{t("trendTitle")}</h2>
              <RunsChart runs={finished} />
            </section>
          )}
        </div>
      )}
    </>
  );
}
