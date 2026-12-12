"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { ACTIVE, ApiError, api, type Finding, type RunDetail, type Step } from "@/lib/api";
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
      {run.findings.length === 0 ? (
        <p>{t("noFindings")}</p>
      ) : (
        <ul className="list enter" data-testid="findings">
          {run.findings.map((f, i) => (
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

function FindingCard({ f, runId, i }: { f: Finding; runId: string; i: number }) {
  const { t, lang } = usePrefs();
  // The server renders each finding in both languages from a message catalogue; older rows fall back to English.
  const title = f.text?.[lang]?.title ?? f.title;
  const detail = f.text?.[lang]?.detail ?? f.detail;
  const ev = f.evidence as Record<string, unknown>;
  const shot = typeof ev.screenshot === "string" ? ev.screenshot : null;
  return (
    <li className="card finding" data-kind={f.kind} style={{ ["--i" as string]: i }}>
      <header>
        <SeverityBadge severity={f.severity} />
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
