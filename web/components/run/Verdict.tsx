"use client";

import Link from "next/link";
import { api, findingEngine, type Finding, type RunDetail, type ScanComparison } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { fill } from "@/lib/i18n-live";
import { formatNumber, formatTime, formatUsd } from "@/app/ui";
import { Icon } from "@/components/Icon";
import { clock } from "@/components/live/Panels";

export const titleOf = (f: Pick<Finding, "title" | "text">, lang: "en" | "ar") => f.text?.[lang]?.title ?? f.title;
const RANK = { critical: 0, high: 1, medium: 2, low: 3, info: 4 } as const;
const ENGINE = { functional: 0, security: 1, performance: 2 } as const;
/** The most serious first; at equal severity, what a customer runs into comes before a missing header. */
export const byWeight = (a: Finding, b: Finding) =>
  RANK[a.severity] - RANK[b.severity] || ENGINE[findingEngine(a)] - ENGINE[findingEngine(b)] || (a.step_idx ?? 0) - (b.step_idx ?? 0);

/** The result in one look: how good the site is, how many problems weigh how much, and which one to fix first. */
export function Verdict({ run, comparison, onOpen }: { run: RunDetail; comparison: ScanComparison | null; onOpen: (fingerprint: string) => void }) {
  const { t, lang } = usePrefs();
  const n = (v: number) => formatNumber(v, lang);
  const comma = lang === "ar" ? "،" : ",";
  const problems = run.findings.filter((f) => f.severity !== "info").sort(byWeight);
  const count = (...s: Finding["severity"][]) => problems.filter((f) => s.includes(f.severity)).length;
  const complete = run.status === "completed";
  const band = !complete ? run.status : run.score === null ? "noScore" : run.score >= 90 ? "great" : run.score >= 60 ? "fair" : "poor";
  const first = problems[0];
  const pose = !complete ? "w_idle" : band === "great" ? "w_cheer" : band === "poor" ? "w_shock" : "w_look";
  const since = comparison && comparison.new_run.id === run.id ? comparison : null;
  const stop = run.stop_reason ? t(`stop.${run.stop_reason}`) : null;

  return (
    <section className="verdict" data-band={band} aria-labelledby="verdict-h" data-testid="verdict">
      <div className="verdict-score">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={`/owl/${pose}.webp`} alt="" width={120} height={120} />
        {run.score !== null && (
          <p className="score-line" dir="ltr" data-testid="score">
            {/* Western digits in both languages: the Arabic-Indic zero is a single dot, which does not read as a score. */}
            <strong>{run.score}</strong> <span>/ 100<span className="visually-hidden"> {t("score")}</span></span>
          </p>
        )}
      </div>
      <div className="verdict-text">
        <h2 id="verdict-h" tabIndex={-1}>{t(`v.${band}`)}</h2>
        {!complete && <p>{t("v.partial")}</p>}
        {complete && problems.length === 0 && <p>{t("v.clean")}</p>}
        {first && (
          <p className="verdict-first">
            {t("v.first")} <button type="button" className="link-button" onClick={() => onOpen(first.fingerprint)} data-testid="fix-first"><bdi>{titleOf(first, lang)}</bdi></button>
          </p>
        )}
        {problems.length > 0 && (
          <dl className="weights" aria-label={t("v.count")}>
            <div data-sev="high"><dt>{t("v.serious")}</dt><dd>{n(count("critical", "high"))}</dd></div>
            <div data-sev="medium"><dt>{t("sev.medium")}</dt><dd>{n(count("medium"))}</dd></div>
            <div data-sev="low"><dt>{t("sev.low")}</dt><dd>{n(count("low"))}</dd></div>
          </dl>
        )}
        {since && (
          <p className="verdict-since">
            {fill(t("v.since"), { date: formatTime(since.old_run.created_at, lang) })}:{" "}
            <b className="good">{t("v.fixed")} {n(since.resolved_issues)}</b>{comma} <b className={since.new_issues ? "bad" : ""}>{t("v.new")} {n(since.new_issues)}</b>{comma} {t("v.open")} {n(since.summary.persisted_issues)}
          </p>
        )}
        {run.agent?.site?.purpose && <p className="verdict-site" dir="auto"><b>{t("v.site")}:</b> {run.agent.site.purpose}</p>}
      </div>
      <div className="verdict-actions">
        <a className="button" href={api.reportPdfUrl(run.id, lang)} download data-testid="pdf-report"><Icon name="report" size={18} /> {t("pdfReport")}</a>
        {complete && <Link className="button secondary" href={`/assistant?run=${run.id}`} data-testid="ask-assistant"><Icon name="chatbot" size={18} /> {t("ai.open")}</Link>}
        <Link className="button secondary" href={`/runs/new?url=${encodeURIComponent(run.target_url)}`} data-testid="scan-again">{t("v.again")}</Link>
        <details className="menu">
          <summary>{t("v.more")}</summary>
          <ul>
            <li><a href={api.reportHtmlUrl(run.id, lang)} target="_blank" rel="noopener" data-testid="open-report">{t("v.html")}</a></li>
            <li><a href={`/api/runs/${run.id}/report-pro.html?lang=${lang}`} target="_blank" rel="noopener">{t("v.proHtml")}</a></li>
            <li><a href={api.reportUrl(run.id)} download>{t("v.json")}</a></li>
          </ul>
        </details>
      </div>
      <dl className="verdict-facts">
        <div><dt>{t("v.by")}</dt><dd>{t(`by.${run.planner}`)}{run.agent?.model?.provider === "none" ? <> <span className="help">{t("by.noAi")}</span></> : run.agent?.model?.name && <> <bdi className="help">{run.agent.model.name}</bdi></>}</dd></div>
        <div><dt>{t("v.steps")}</dt><dd>{n(run.steps.length)}</dd></div>
        <div><dt>{t("v.duration")}</dt><dd>{run.started_at && run.finished_at ? clock(run.finished_at - run.started_at, lang) : "—"}</dd></div>
        {typeof run.usage.ai_cost_usd === "number" && run.planner !== "heuristic" && <div><dt>{t("budget.cost")}</dt><dd>{formatUsd(run.usage.ai_cost_usd, lang)}</dd></div>}
        {run.stop_reason && (
          <div data-testid="stop-reason"><dt>{t("v.ended")}</dt><dd>{stop === `stop.${run.stop_reason}` ? <code>{run.stop_reason}</code> : stop}</dd></div>
        )}
      </dl>
    </section>
  );
}
