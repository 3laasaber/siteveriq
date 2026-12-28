"use client";

import { useEffect, useState } from "react";
import { api, type RunDetail, type Step } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { SeverityBadge, formatNumber, formatTime } from "@/app/ui";

const USAGE_KEYS = [
  "steps", "pages_observed", "links_checked", "browser_seconds", "blocked_requests",
  "ai_calls", "ai_input_tokens", "ai_output_tokens", "ai_cost_usd", "artifact_bytes",
];

/** Everything measured and logged, closed by default: for the developer who will do the work. */
export function Technical({ run }: { run: RunDetail }) {
  const { t, lang } = usePrefs();
  return (
    <details className="technical" data-testid="technical">
      <summary><span><b>{t("tech.title")}</b> <span className="help">{t("tech.lead")}</span></span></summary>
      <div className="technical-body">
        {run.score !== null && (
          <section>
            <h3>{t("v.howScore")}</h3>
            <p className="help">
              {t("scoreNote").replace("{high}", formatNumber(run.score_points.high, lang))
                .replace("{medium}", formatNumber(run.score_points.medium, lang)).replace("{low}", formatNumber(run.score_points.low, lang))}
            </p>
            <dl className="summary" data-testid="engine-scores">
              {(["functional", "security", "performance"] as const).map((e) => (
                <div className="metric" key={e}><dt>{t(`engine.${e}`)}</dt><dd>{formatNumber(run.engine_scores[e], lang)} / {formatNumber(100, lang)}</dd></div>
              ))}
            </dl>
          </section>
        )}
        <VulnSection runId={run.id} />
        <section>
          <h3>{t("usage")}</h3>
          <dl className="summary" data-testid="usage">
            {USAGE_KEYS.map((k) => (
              <div className="metric" key={k}><dt>{t(`usage.${k}`)}</dt><dd>{formatNumber(run.usage[k], lang)}</dd></div>
            ))}
            <div className="metric"><dt>{t("created")}</dt><dd>{formatTime(run.created_at, lang)}</dd></div>
          </dl>
        </section>
        {run.usage.skipped && run.usage.skipped.length > 0 && (
          <section>
            <h3>{t("skipped")}</h3>
            <ul>{run.usage.skipped.map((s, i) => <li key={i}><code dir="ltr">{s.url ?? s.form}</code> <bdi>{s.reason}</bdi></li>)}</ul>
          </section>
        )}
        <section>
          <h3>{t("steps")} ({formatNumber(run.steps.length, lang)} / {formatNumber(run.max_steps, lang)})</h3>
          <ol className="list" data-testid="steps">{run.steps.map((s) => <StepCard key={s.idx} s={s} runId={run.id} />)}</ol>
        </section>
        <section>
          <h3>{t("events")}</h3>
          <ul className="event-log">
            {run.events.map((e) => <li key={e.seq}><span className="help">{formatTime(e.at, lang)}</span> <bdi>{e.message}</bdi></li>)}
          </ul>
        </section>
      </div>
    </details>
  );
}

function VulnSection({ runId }: { runId: string }) {
  const { t, lang } = usePrefs();
  const [data, setData] = useState<{
    technologies: { name: string; version: string; source: string }[];
    vulnerabilities: { technology: string; count: number; vulnerabilities: { id: string; cve: string | null; summary: string; severity: string; cvss_score: number | null; references: string[] }[] }[];
    total_vulns: number; high_count: number; medium_count: number; low_count: number;
  } | null>(null);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (open && !data && !loading) {
      setLoading(true);
      api.vulnerabilities(runId).then(setData).catch(() => setData(null)).finally(() => setLoading(false));
    }
  }, [open, data, loading, runId]);

  return (
    <section data-testid="vuln-section" style={{ marginBlock: 24 }}>
      <button type="button" className="button secondary" aria-expanded={open} onClick={() => setOpen(!open)}>
        {t("vulnCheck")}
      </button>
      <p className="help">{t("vuln.sends")}</p>
      {open && (
        loading ? <p className="muted" style={{ marginTop: 8 }}>{t("vuln.loading")}</p> :
        data && data.technologies.length === 0 ? (
          <p className="help" style={{ marginTop: 8 }}>{t("vulnNoTech")}</p>
        ) : data && data.total_vulns === 0 ? (
          <p className="help" style={{ marginTop: 8 }}>{t("vulnClean")}</p>
        ) : data ? (
          <div style={{ marginTop: 8 }}>
            <p style={{ fontWeight: 600 }}>
              {formatNumber(data.total_vulns, lang)} {t("vuln.known")} ({t("sev.high")} {formatNumber(data.high_count, lang)} · {t("sev.medium")} {formatNumber(data.medium_count, lang)} · {t("sev.low")} {formatNumber(data.low_count, lang)})
            </p>
            {data.vulnerabilities.map((group) => (
              <details key={group.technology} style={{ marginTop: 8 }}>
                <summary style={{ cursor: "pointer", fontWeight: 600 }}>
                  <span dir="ltr">{group.technology}</span> ({formatNumber(group.count, lang)})
                </summary>
                <ul style={{ listStyle: "none", padding: 0, margin: "4px 0" }}>
                  {group.vulnerabilities.map((v) => (
                    <li key={v.id} style={{ padding: "4px 0", borderBottom: "1px solid var(--line)", fontSize: "0.85rem" }}>
                      <SeverityBadge severity={v.severity} />{" "}
                      <strong>{v.cve || v.id}</strong>
                      {v.cvss_score !== null && <span style={{ opacity: 0.6 }}> (CVSS {v.cvss_score})</span>}
                      <br />
                      <span style={{ opacity: 0.8 }}>{v.summary}</span>
                      {v.references.length > 0 && (
                        <span style={{ marginInlineStart: 8 }}>
                          {v.references.slice(0, 1).map((url, i) => (
                            <a key={i} href={url} target="_blank" rel="noopener" style={{ fontSize: "0.75rem" }}>{t("vuln.ref")}</a>
                          ))}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </details>
            ))}
          </div>
        ) : <p className="help" style={{ marginTop: 8 }}>{t("vuln.failed")}</p>
      )}
    </section>
  );
}

function StepCard({ s, runId }: { s: Step; runId: string }) {
  const { t } = usePrefs();
  return (
    <li className="card step">
      <div>
        <h4>
          {t("step")} {s.idx}: <code dir="ltr">{s.outcome.kind}</code>{" "}
          {s.status_code !== null && <span className="badge sev-info">HTTP {s.status_code}</span>}
        </h4>
        <p className="mono" dir="ltr" style={{ margin: 0 }}>
          {s.url}
        </p>
        <p className="help" style={{ margin: "4px 0" }}>
          {t("rationale")} ({s.planner}): {s.rationale}
        </p>
        {s.outcome.error && (
          <p style={{ margin: 0 }}>
            {t("error")}: <code dir="ltr">{s.outcome.error}</code>
          </p>
        )}
        {s.outcome.passed_checks.length > 0 && (
          <ul className="passed" aria-label={t("passedChecks")}>
            {s.outcome.passed_checks.map((p, i) => (
              <li key={i}>✓ {p}</li>
            ))}
          </ul>
        )}
      </div>
      {s.screenshot && (
        <a href={api.artifactUrl(runId, s.screenshot)} target="_blank" rel="noopener noreferrer">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={api.artifactUrl(runId, s.screenshot)} alt={`${t("screenshot")} ${t("step")} ${s.idx}: ${s.outcome.title ?? s.url ?? ""}`} loading="lazy" />
        </a>
      )}
    </li>
  );
}
