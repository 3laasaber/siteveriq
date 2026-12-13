"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { ACTIVE, ApiError, api, findingEngine, type DefenseRec, type Engine, type Finding, type RunDetail, type Step } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { SeverityBadge, StatusBadge, formatNumber, formatTime } from "../../ui";
import { EvidenceViewer, ScanTimeline, defaultStep, type TimelineFinding, type TimelineStep } from "@/components/Evidence";
import { OwlPatrol, patrolStops } from "@/components/OwlPatrol";

const USAGE_KEYS = [
  "steps", "pages_observed", "links_checked", "browser_seconds", "blocked_requests",
  "ai_calls", "ai_input_tokens", "ai_output_tokens", "ai_cost_usd", "artifact_bytes",
];
const POLL_MS = 1500;

export default function RunPage() {
  const { id } = useParams<{ id: string }>();
  const { t, lang } = usePrefs();
  const [run, setRun] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);
  // Until someone picks a step, the viewer follows the newest step of a live run (or the worst finding after).
  const [picked, setPicked] = useState<number | null>(null);
  const [engineFilter, setEngineFilter] = useState<Engine | "all">("all");
  const [defenseRecs, setDefenseRecs] = useState<DefenseRec[]>([]);
  const [defenseLoaded, setDefenseLoaded] = useState(false);
  const [historyRuns, setHistoryRuns] = useState<{ id: string; target: string; created_at: string; status: string }[]>([]);
  const [comparison, setComparison] = useState<{ summary: any; score_change: any; text: any } | null>(null);
  const [comparingWith, setComparingWith] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const load = useCallback(async () => {
    try {
      const r = await api.run(id);
      setRun(r);
      setError(null);
      if (ACTIVE.has(r.status)) timer.current = setTimeout(load, POLL_MS);
    } catch (e) {
      const missing = e instanceof ApiError && e.status === 404;
      setError(missing ? t("notFound") : t("apiDown"));
      // A run that is not in this workspace stays not found; only transient failures are retried.
      if (!missing) timer.current = setTimeout(load, POLL_MS * 3);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  useEffect(() => {
    load();
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [load]);

  useEffect(() => {
    if (!run || ACTIVE.has(run.status) || defenseLoaded) return;
    api.defense(run.id).then((d) => { setDefenseRecs(d.recommendations); setDefenseLoaded(true); }).catch(() => {});
  }, [run, defenseLoaded]);

  useEffect(() => {
    if (!run || ACTIVE.has(run.status)) return;
    fetch(`/api/runs/${run.id}/history`, { credentials: "include" })
      .then((r) => r.json())
      .then((d) => setHistoryRuns(d.runs || []))
      .catch(() => {});
  }, [run?.id, run?.status]);

  async function compareWith(otherId: string) {
    setComparingWith(otherId);
    setComparison(null);
    try {
      const res = await fetch(`/api/runs/${id}/compare/${otherId}?lang=${lang}`, { credentials: "include" });
      if (!res.ok) throw new Error("Compare failed");
      const data = await res.json();
      setComparison(data);
    } catch {
      setComparison(null);
    }
  }

  async function cancel() {
    setCancelling(true);
    try {
      await api.cancel(id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
    if (timer.current) clearTimeout(timer.current);
    load();
  }

  if (!run) {
    return error ? (
      <p className="alert" role="alert" data-testid="run-error">
        {error}
      </p>
    ) : (
      <p>{t("loading")}</p>
    );
  }

  const active = ACTIVE.has(run.status);
  const stops = patrolStops(run.findings, run.steps, lang);
  const counts = run.findings.reduce<Record<string, number>>((acc, f) => ((acc[f.severity] = (acc[f.severity] ?? 0) + 1), acc), {});

  const engineCounts = run.findings.reduce<Record<string, number>>((acc, f) => {
    const eng = findingEngine(f);
    acc[eng] = (acc[eng] ?? 0) + 1;
    return acc;
  }, {});
  const filteredFindings = engineFilter === "all" ? run.findings : run.findings.filter((f) => findingEngine(f) === engineFilter);
  const engines: (Engine | "all")[] = ["all", "functional", "security", "performance"];

  return (
    <>
      <p>
        <Link href="/runs">{lang === "ar" ? "→" : "←"} {t("back")}</Link>
      </p>
      <h2 className="subject">
        <span className="mono" dir="ltr">
          {run.target_url}
        </span>
      </h2>
      <div className="toolbar">
        <StatusBadge status={run.status} />
        {run.stop_reason && (
          <span data-testid="stop-reason">
            {t("stopReason")}: <code>{run.stop_reason}</code>
          </span>
        )}
        {active && <span className="help">{t("live")}</span>}
        {active && (
          <button className="button danger" onClick={cancel} disabled={cancelling || run.cancel_requested}>
            {cancelling ? t("cancelling") : t("cancel")}
          </button>
        )}
        {!active && (
          <a className="button secondary" href={api.reportUrl(run.id)} download>
            {t("downloadReport")}
          </a>
        )}
        {!active && (
          <a className="button secondary" href={api.reportHtmlUrl(run.id, lang)} target="_blank" rel="noopener" data-testid="open-report">
            {t("openReport")}
          </a>
        )}
        {!active && (
          <a className="button secondary" href={`/api/runs/${run.id}/report-pro.html?lang=${lang}`} target="_blank" rel="noopener">
            {t("proReport")}
          </a>
        )}
      </div>
      <div aria-live="polite" className="visually-hidden">
        {t(`status.${run.status}`)} · {run.steps.length} {t("steps")} · {run.findings.length} {t("findings")}
      </div>
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
      {run.error && (
        <p className="alert" role="alert">
          {t("error")}: <code>{run.error}</code>
        </p>
      )}

      {run.score !== null && (
        <div data-testid="score">
          <p className="score-line">
            <strong>{formatNumber(run.score, lang)}</strong> <span>/ {formatNumber(100, lang)} · {t("score")}</span>
          </p>
          <p className="help">
            {t("scoreNote").replace("{high}", formatNumber(run.score_points.high, lang))
              .replace("{medium}", formatNumber(run.score_points.medium, lang)).replace("{low}", formatNumber(run.score_points.low, lang))}
          </p>
        </div>
      )}

      {run.score !== null && (engineCounts.security || engineCounts.performance) && (
        <div className="engine-scores" data-testid="engine-scores" style={{ display: "flex", gap: 16, flexWrap: "wrap", marginBlock: 12 }}>
          {(["functional", "security", "performance"] as const).map((eng) => {
            const engFindings = run.findings.filter((f) => findingEngine(f) === eng);
            if (eng !== "functional" && engFindings.length === 0) return null;
            const pts = engFindings.reduce((sum, f) => sum + (f.severity === "high" ? 25 : f.severity === "medium" ? 10 : f.severity === "low" ? 3 : 0), 0);
            const s = Math.max(0, 100 - pts);
            return (
              <div key={eng} className="card" style={{ flex: "1 1 140px", textAlign: "center", padding: 12 }}>
                <div style={{ fontSize: "1.5em", fontWeight: 700 }}>{formatNumber(s, lang)}</div>
                <div className="help">{t(`engine.${eng}`)}</div>
              </div>
            );
          })}
        </div>
      )}

      {run.steps.length > 0 && (active || stops.length > 0) && (
        <section className="card" aria-labelledby="patrol-h" data-testid="run-patrol" style={{ marginBlock: 24 }}>
          <h2 id="patrol-h">{t(active ? "patrol.titleLive" : "patrol.title")}</h2>
          {/* A new key when the run ends: the owl starts her round again over everything that was found. */}
          <OwlPatrol key={String(active)} stops={stops} steps={run.steps} src={(n) => api.artifactUrl(run.id, n)} live={active} />
        </section>
      )}

      <h2>{t("usage")}</h2>
      <dl className="summary" data-testid="usage">
        <div className="metric">
          <dt>{t("findings")}</dt>
          <dd>
            {(["high", "medium", "low", "info"] as const).map((s) => (
              <span key={s} style={{ marginInlineEnd: 8 }}>
                {t(`sev.${s}`)} {formatNumber(counts[s] ?? 0, lang)}
              </span>
            ))}
          </dd>
        </div>
        {USAGE_KEYS.map((k) => (
          <div className="metric" key={k}>
            <dt>{t(`usage.${k}`)}</dt>
            <dd>{formatNumber(run.usage[k], lang)}</dd>
          </div>
        ))}
        <div className="metric">
          <dt>{t("created")}</dt>
          <dd>{formatTime(run.created_at, lang)}</dd>
        </div>
      </dl>

      {run.steps.length > 0 && (
        <section className="card run-evidence" aria-labelledby="timeline-h" data-testid="run-timeline">
          <h2 id="timeline-h">{t("timeline")}</h2>
          <p className="help">{t("timelineHelp")}</p>
          <RunTimeline run={run} active={active} picked={picked} onPick={setPicked} lang={lang} />
        </section>
      )}

      <h2>
        {t("findings")} ({formatNumber(run.findings.length, lang)})
      </h2>

      {run.findings.length > 0 && (engineCounts.security || engineCounts.performance) && (
        <div className="engine-tabs" role="tablist" data-testid="engine-tabs" style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
          {engines.map((eng) => {
            const n = eng === "all" ? run.findings.length : (engineCounts[eng] ?? 0);
            if (eng !== "all" && n === 0) return null;
            const active = engineFilter === eng;
            return (
              <button key={eng} role="tab" aria-selected={active} className={`button ${active ? "" : "secondary"}`}
                style={{ fontSize: "0.85em" }} onClick={() => setEngineFilter(eng)}>
                {t(`engine.${eng}`)} ({formatNumber(n, lang)})
              </button>
            );
          })}
        </div>
      )}

      {filteredFindings.length === 0 ? (
        <p>{t("noFindings")}</p>
      ) : (
        <ul className="list enter" data-testid="findings">
          {filteredFindings.map((f, i) => (
            <FindingCard key={f.fingerprint} f={f} runId={run.id} i={i} />
          ))}
        </ul>
      )}

      {run.usage.skipped && run.usage.skipped.length > 0 && (
        <>
          <h2>{t("skipped")}</h2>
          <ul>
            {run.usage.skipped.map((s, i) => (
              <li key={i}>
                <code dir="ltr">{s.url ?? s.form}</code> — {s.reason}
              </li>
            ))}
          </ul>
        </>
      )}

      {defenseRecs.length > 0 && (
        <section data-testid="defense-recs" style={{ marginBlock: 24 }}>
          <h2>{t("defense.title")} ({formatNumber(defenseRecs.length, lang)})</h2>
          <p className="help">{t("defense.lead")}</p>
          <ul className="list">
            {defenseRecs.map((rec) => (
              <li key={rec.id} className="card" style={{ ["--i" as string]: 0 }}>
                <header style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <SeverityBadge severity={rec.severity} />
                  <span className="badge sev-info" style={{ fontSize: "0.72em" }}>{t(`defense.${rec.effort}`)}</span>
                  <h3 style={{ margin: 0 }}>{rec.text[lang]?.title ?? rec.text.en?.title}</h3>
                </header>
                <p>{rec.text[lang]?.detail ?? rec.text.en?.detail}</p>
                {rec.snippets && rec.snippets.length > 0 && (
                  <details style={{ marginTop: 8 }}>
                    <summary style={{ cursor: "pointer", fontWeight: 500, fontSize: "0.85em" }}>
                      {t("defense.codeExamples")} ({rec.snippets.length})
                    </summary>
                    <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 8 }}>
                      {rec.snippets.map((s, si) => (
                        <div key={si}>
                          <span style={{ fontSize: "0.75em", fontWeight: 600, textTransform: "uppercase", opacity: 0.7 }}>{s.technology}</span>
                          <pre style={{ margin: "4px 0", padding: 10, borderRadius: 6, background: "var(--bg-code, #1e1e2e)", color: "var(--fg-code, #cdd6f4)", fontSize: "0.8em", overflowX: "auto", whiteSpace: "pre-wrap" }}><code>{s.code}</code></pre>
                        </div>
                      ))}
                    </div>
                  </details>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {!active && <VulnSection runId={run.id} />}

      {!active && historyRuns.length > 0 && (
        <section data-testid="history-compare" style={{ marginBlock: 24 }}>
          <h2>{t("history")}</h2>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
            {historyRuns.map((hr) => (
              <button
                key={hr.id}
                className={`button small ${comparingWith === hr.id ? "primary" : "secondary"}`}
                onClick={() => compareWith(hr.id)}
              >
                {t("compareWith")} {formatTime(Number(hr.created_at) || Date.parse(hr.created_at) / 1000, lang)}
              </button>
            ))}
          </div>
          {comparison && (
            <div className="card" style={{ padding: 16 }}>
              <h3>{t("compareResult")}</h3>
              <p style={{ fontWeight: 600, fontSize: "1.1em" }}>{comparison.text?.headline}</p>
              <p className="help">{comparison.text?.details}</p>
              <div style={{ display: "flex", gap: 16, flexWrap: "wrap", marginTop: 12 }}>
                <span className="badge sev-high">{t("newIssues")}: {comparison.summary?.new_issues}</span>
                <span className="badge sev-low">{t("resolvedIssues")}: {comparison.summary?.resolved_issues}</span>
                <span className="badge sev-medium">{t("regressedIssues")}: {comparison.summary?.regressed_issues}</span>
                <span className="badge sev-info">{t("improvedIssues")}: {comparison.summary?.improved_issues}</span>
              </div>
            </div>
          )}
        </section>
      )}

      <h2>
        {t("steps")} ({formatNumber(run.steps.length, lang)} / {formatNumber(run.max_steps, lang)})
      </h2>
      <ol className="list" data-testid="steps">
        {run.steps.map((s) => (
          <StepCard key={s.idx} s={s} runId={run.id} />
        ))}
      </ol>

      <h2>{t("events")}</h2>
      <ul>
        {run.events.map((e) => (
          <li key={e.seq}>
            <span className="help">{formatTime(e.at, lang)}</span> <strong>{e.level}</strong> {e.message}
          </li>
        ))}
      </ul>

      {!active && <OwlAssistant runId={run.id} />}
    </>
  );
}

function RunTimeline({ run, active, picked, onPick, lang }: {
  run: RunDetail; active: boolean; picked: number | null; onPick: (idx: number) => void; lang: "en" | "ar";
}) {
  const steps: TimelineStep[] = run.steps.map((s) => ({
    idx: s.idx, kind: s.outcome.kind, url: s.url, status_code: s.status_code, duration_ms: s.duration_ms,
    screenshot: s.screenshot, screenshot_sha256: s.screenshot_sha256 ?? null,
  }));
  const findings: TimelineFinding[] = run.findings.map((f) => ({
    fingerprint: f.fingerprint, severity: f.severity, step_idx: f.step_idx, url: f.url,
    title: f.text?.[lang]?.title ?? f.title, detail: f.text?.[lang]?.detail ?? f.detail,
  }));
  const selected = picked ?? (active ? steps[steps.length - 1]?.idx ?? null : defaultStep(steps, findings));
  return (
    <>
      <ScanTimeline steps={steps} findings={findings} selected={selected} onSelect={onPick} live={active} maxSteps={run.max_steps} />
      <EvidenceViewer step={steps.find((s) => s.idx === selected) ?? null} findings={findings}
        src={(n) => api.artifactUrl(run.id, n)} />
    </>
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
      <button type="button" className="button secondary" onClick={() => setOpen(!open)}>
        {open ? "▼" : "▶"} {t("vulnCheck")}
      </button>
      {open && (
        loading ? <p className="muted" style={{ marginTop: 8 }}>Checking vulnerabilities…</p> :
        data && data.technologies.length === 0 ? (
          <p className="help" style={{ marginTop: 8 }}>{t("vulnNoTech")}</p>
        ) : data && data.total_vulns === 0 ? (
          <p className="help" style={{ marginTop: 8 }}>{t("vulnClean")}</p>
        ) : data ? (
          <div style={{ marginTop: 8 }}>
            <p style={{ fontWeight: 600 }}>
              {data.total_vulns} {lang === "ar" ? "ثغرة معروفة" : "known vulnerabilities"} ({data.high_count} high, {data.medium_count} medium, {data.low_count} low)
            </p>
            {data.vulnerabilities.map((group) => (
              <details key={group.technology} style={{ marginTop: 8 }}>
                <summary style={{ cursor: "pointer", fontWeight: 600 }}>
                  {group.technology} — {group.count} {lang === "ar" ? "ثغرة" : "vulns"}
                </summary>
                <ul style={{ listStyle: "none", padding: 0, margin: "4px 0" }}>
                  {group.vulnerabilities.map((v) => (
                    <li key={v.id} style={{ padding: "4px 0", borderBottom: "1px solid var(--border)", fontSize: "0.85rem" }}>
                      <span className={`badge sev-${v.severity}`}>{v.severity}</span>{" "}
                      <strong>{v.cve || v.id}</strong>
                      {v.cvss_score !== null && <span style={{ opacity: 0.6 }}> (CVSS {v.cvss_score})</span>}
                      <br />
                      <span style={{ opacity: 0.8 }}>{v.summary}</span>
                      {v.references.length > 0 && (
                        <span style={{ marginInlineStart: 8 }}>
                          {v.references.slice(0, 1).map((url, i) => (
                            <a key={i} href={url} target="_blank" rel="noopener" style={{ fontSize: "0.75rem" }}>ref</a>
                          ))}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </details>
            ))}
          </div>
        ) : null
      )}
    </section>
  );
}

function FindingCard({ f, runId, i }: { f: Finding; runId: string; i: number }) {
  const { t, lang } = usePrefs();
  const title = f.text?.[lang]?.title ?? f.title;
  const detail = f.text?.[lang]?.detail ?? f.detail;
  const ev = f.evidence as Record<string, unknown>;
  const shot = typeof ev.screenshot === "string" ? ev.screenshot : null;
  const eng = findingEngine(f);
  const cat = typeof ev.category === "string" ? ev.category : null;
  return (
    <li className="card finding" data-kind={f.kind} data-engine={eng} style={{ ["--i" as string]: i }}>
      <header>
        <SeverityBadge severity={f.severity} />
        {eng !== "functional" && <span className={`badge engine-${eng}`}>{t(`engine.${eng}`)}</span>}
        {cat && <span className="badge sev-info" style={{ fontSize: "0.75em" }}>{t(`cat.${cat}`)}</span>}
        <h3>{title}</h3>
        {f.occurrences > 1 && (
          <span className="help">
            ×{f.occurrences} {t("occurrences")}
          </span>
        )}
      </header>
      <p style={{ margin: 0 }}>{detail}</p>
      {f.text?.[lang]?.why && <p style={{ margin: 0 }}><b>{t("whyItMatters")}</b> {f.text[lang].why}</p>}
      {f.text?.[lang]?.fix && <p className="finding-fix"><b>{t("howToFix")}</b> {f.text[lang].fix}</p>}
      <dl className="kv">
        {f.url && (
          <>
            <dt>URL</dt>
            <dd className="mono" dir="ltr">{f.url}</dd>
          </>
        )}
        {f.step_idx && (
          <>
            <dt>{t("step")}</dt>
            <dd>{f.step_idx}</dd>
          </>
        )}
        {"expected" in ev && (
          <>
            <dt>{t("expected")}</dt>
            <dd className="mono">{String(ev.expected)}</dd>
            <dt>{t("actual")}</dt>
            <dd className="mono">{String(ev.actual)}</dd>
          </>
        )}
      </dl>
      <details>
        <summary>{t("evidence")}</summary>
        <pre className="mono" dir="ltr" style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(ev, null, 2)}</pre>
      </details>
      {shot && (
        <a href={api.artifactUrl(runId, shot)} target="_blank" rel="noopener noreferrer">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={api.artifactUrl(runId, shot)} alt={`${t("screenshot")}: ${title}`} loading="lazy" />
          <span className="visually-hidden">{t("openScreenshot")}</span>
        </a>
      )}
    </li>
  );
}

function StepCard({ s, runId }: { s: Step; runId: string }) {
  const { t } = usePrefs();
  return (
    <li className="card step">
      <div>
        <h3>
          {t("step")} {s.idx}: <code dir="ltr">{s.outcome.kind}</code>{" "}
          {s.status_code !== null && <span className="badge sev-info">HTTP {s.status_code}</span>}
        </h3>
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

function OwlAssistant({ runId }: { runId: string }) {
  const { t, lang } = usePrefs();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<{ role: "user" | "owl"; text: string }[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  const send = async () => {
    const q = input.trim();
    if (!q || loading) return;
    setMessages((prev) => [...prev, { role: "user", text: q }]);
    setInput("");
    setLoading(true);
    try {
      const r = await api.assistantChat(runId, q, lang);
      setMessages((prev) => [...prev, { role: "owl", text: r.answer }]);
    } catch {
      setMessages((prev) => [...prev, { role: "owl", text: lang === "ar" ? "عذراً، حدث خطأ." : "Sorry, an error occurred." }]);
    }
    setLoading(false);
  };

  return (
    <>
      <button className="owl-chat-fab" onClick={() => setOpen(!open)} aria-label={lang === "ar" ? "مساعد البومة" : "Owl Assistant"}
        style={{ position: "fixed", bottom: 24, [lang === "ar" ? "left" : "right"]: 24, zIndex: 1000, width: 56, height: 56,
          borderRadius: "50%", border: "none", background: "var(--accent, #6c5ce7)", color: "#fff", fontSize: "1.6em",
          cursor: "pointer", boxShadow: "0 4px 16px rgba(0,0,0,.25)", transition: "transform .2s" }}>
        {open ? "✕" : "🦉"}
      </button>
      {open && (
        <div className="owl-chat-panel card" data-testid="owl-assistant" style={{
          position: "fixed", bottom: 90, [lang === "ar" ? "left" : "right"]: 24, zIndex: 1000,
          width: "min(380px, calc(100vw - 48px))", maxHeight: "50vh", display: "flex", flexDirection: "column",
          borderRadius: 16, overflow: "hidden", boxShadow: "0 8px 32px rgba(0,0,0,.2)",
        }}>
          <div style={{ padding: "12px 16px", background: "var(--accent, #6c5ce7)", color: "#fff", fontWeight: 700 }}>
            🦉 {lang === "ar" ? "مساعد الأمان" : "Security Assistant"}
          </div>
          <div style={{ flex: 1, overflowY: "auto", padding: 12, display: "flex", flexDirection: "column", gap: 8 }}>
            {messages.length === 0 && (
              <p className="help" style={{ textAlign: "center", padding: 16 }}>
                {lang === "ar" ? "اسألني عن نتائج فحصك!" : "Ask me about your scan findings!"}
              </p>
            )}
            {messages.map((m, i) => (
              <div key={i} style={{
                alignSelf: m.role === "user" ? "flex-end" : "flex-start",
                background: m.role === "user" ? "var(--accent, #6c5ce7)" : "var(--surface, #f0f0f0)",
                color: m.role === "user" ? "#fff" : "inherit",
                padding: "8px 12px", borderRadius: 12, maxWidth: "85%", whiteSpace: "pre-wrap",
              }}>
                {m.text}
              </div>
            ))}
            {loading && <div className="help" style={{ textAlign: "center" }}>...</div>}
          </div>
          <form onSubmit={(e) => { e.preventDefault(); send(); }} style={{ display: "flex", gap: 8, padding: 12, borderTop: "1px solid var(--border, #ddd)" }}>
            <input value={input} onChange={(e) => setInput(e.target.value)} placeholder={lang === "ar" ? "اسأل سؤالاً..." : "Ask a question..."}
              style={{ flex: 1, padding: "8px 12px", borderRadius: 8, border: "1px solid var(--border, #ccc)", background: "inherit", color: "inherit" }} />
            <button type="submit" className="button" disabled={loading || !input.trim()}>
              {lang === "ar" ? "أرسل" : "Send"}
            </button>
          </form>
        </div>
      )}
    </>
  );
}
