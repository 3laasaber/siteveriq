"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Delta } from "@/components/Comparison";
import { Icon } from "@/components/Icon";
import { ScoreTrend, SeverityBreakdown } from "@/components/charts";
import { api, type Dashboard, type SeverityCounts } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { SeverityBadge, formatNumber, formatTime } from "../ui";

const ENGINES = ["functional", "security", "performance"] as const;
const NONE: SeverityCounts = { critical: 0, high: 0, medium: 0, low: 0, info: 0 };

function Kpi({ icon, label, value, testId }: { icon: string; label: string; value: string; testId: string }) {
  return (
    <div className="kpi">
      <span className="kpi-icon"><Icon name={icon} size={18} /></span>
      <span className="kpi-label">{label}</span>
      <span className="kpi-value" data-testid={testId}>{value}</span>
    </div>
  );
}

export default function DashboardPage() {
  const { t, lang } = usePrefs();
  const [data, setData] = useState<Dashboard | null>(null);
  const [failed, setFailed] = useState(false);
  const [target, setTarget] = useState("");

  useEffect(() => {
    api.dashboard().then(setData).catch(() => setFailed(true));
  }, []);

  if (failed) return <p className="alert" role="alert">{t("apiDown")}</p>;
  if (!data) return <p className="muted">{t("loading")}</p>;
  if (!data.sites.length) {
    return (
      <section className="card spotlight empty-state">
        <h2>{t("noData")}</h2>
        <Link className="button" href="/runs/new"><Icon name="play" size={18} />{t("startFirst")}</Link>
      </section>
    );
  }
  const n = (v: number) => formatNumber(v, lang);
  const site = data.sites.find((s) => s.target === target) ?? data.sites[0];
  const open = data.sites.reduce((a, s) => a + s.open, 0);

  return (
    <div className="exec enter" data-testid="dashboard">
      <section className="card exec-hero" aria-labelledby="exec-h">
        <div className="exec-score">
          <h2 id="exec-h" className="eyebrow">{t("dash.health")}</h2>
          {data.sites.length > 1 ? (
            <select aria-label={t("dash.site")} value={site.target} dir="ltr" onChange={(e) => setTarget(e.target.value)}>
              {data.sites.map((s) => <option key={s.target}>{s.target}</option>)}
            </select>
          ) : <p className="mono" dir="ltr">{site.target}</p>}
          <p className="exec-figure" data-testid="dash-score">
            <strong>{site.score === null ? "—" : n(site.score)}</strong><span> / {n(100)}</span>
          </p>
          {site.score !== null && site.previous_score !== null && (
            <p><Delta value={site.score - site.previous_score} /> <span className="help">{t("dash.sincePrevious")}</span></p>
          )}
          <p className="help">{t("dash.lastScan")}: {formatTime(site.scanned_at, lang)}</p>
          <div className="toolbar">
            <Link className="button small" href={`/runs/${site.run_id}`}>{t("dash.openScan")}</Link>
            <a className="button secondary small" href={api.reportPdfUrl(site.run_id, lang)} download>{t("pdfReport")}</a>
          </div>
        </div>
        <div className="exec-engines">
          {ENGINES.map((e) => (
            <div className="meter" key={e}>
              <div className="meter-head"><span>{t(`engine.${e}`)}</span><strong>{n(site.engine_scores[e])}</strong></div>
              <div className="meter-track" aria-hidden="true"><span style={{ inlineSize: `${site.engine_scores[e]}%` }} /></div>
              <p className="help">{t(`engine.${e}.desc`)}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="card kpis exec-kpis" aria-label={t("totals")}>
        <Kpi icon="domains" testId="kpi-sites" label={t("dash.sites")} value={n(data.sites.length)} />
        <Kpi icon="runs" testId="kpi-scans" label={t("completedRuns")} value={n(data.completed_runs)} />
        <Kpi icon="shield" testId="kpi-open" label={t("dash.open")} value={n(open)} />
        <Kpi icon="check" testId="kpi-fixed" label={t("dash.fixed")} value={n(data.resolved)} />
        <Kpi icon="report" testId="kpi-pages" label={t("dash.pages")} value={n(data.pages_observed)} />
        <Kpi icon="link" testId="kpi-links" label={t("dash.links")} value={n(data.checks.links)} />
      </section>

      <section className="card exec-trend" aria-labelledby="trend-h">
        <h2 id="trend-h">{t("dash.trend")}</h2>
        {site.history.filter((h) => h.score !== null).length > 1
          ? <ScoreTrend points={site.history} /> : <p className="help">{t("dash.trendNeeds")}</p>}
      </section>

      <section className="card exec-sev" aria-labelledby="sev-h">
        <h2 id="sev-h">{t("dash.bySeverity")}</h2>
        <SeverityBreakdown counts={{ ...NONE, ...data.severity_breakdown }} />
      </section>

      <section className="card exec-urgent" aria-labelledby="urgent-h">
        <h2 id="urgent-h">{t("dash.urgent")}</h2>
        {site.urgent.length === 0 ? <p className="help">{t("dash.noUrgent")}</p> : (
          <ol className="runlist">
            {site.urgent.map((f) => (
              <li key={f.fingerprint}>
                <span className="runlist-meta"><SeverityBadge severity={f.severity} /> {t(`engine.${f.engine}`)}</span>
                <b dir="auto">{f.text?.[lang]?.title ?? f.title}</b>
                <Link className="text-link" href={`/assistant?run=${site.run_id}&finding=${encodeURIComponent(f.fingerprint)}`}>{t("ai.askFix")}</Link>
              </li>
            ))}
          </ol>
        )}
      </section>

      {data.sites.length > 1 && (
        <section className="card exec-sites" aria-labelledby="sites-h">
          <h2 id="sites-h">{t("dash.allSites")}</h2>
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="sites-h">
            <table className="checks-table">
              <thead><tr><th>{t("dash.site")}</th><th>{t("score")}</th><th>{t("dash.open")}</th><th>{t("dash.fixed")}</th><th>{t("dash.lastScan")}</th></tr></thead>
              <tbody>
                {data.sites.map((s) => (
                  <tr key={s.target}>
                    <td><Link href={`/runs/${s.run_id}`} className="mono" dir="ltr">{s.target}</Link></td>
                    <td>{s.score === null ? "—" : n(s.score)}</td><td>{n(s.open)}</td><td>{n(s.resolved)}</td>
                    <td>{formatTime(s.scanned_at, lang)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <p className="help exec-note">{t("dash.note")}</p>
    </div>
  );
}
