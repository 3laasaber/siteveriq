"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { ACTIVE, ApiError, api, type Finding, type RunDetail, type Step } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { EvidenceViewer } from "@/components/EvidenceViewer";
import { Icon } from "@/components/Icon";
import { SeverityBadge, StatusBadge, formatNumber, formatTime } from "../../ui";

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
  const [viewer, setViewer] = useState<number | null>(null);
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
  const counts = run.findings.reduce<Record<string, number>>((acc, f) => ((acc[f.severity] = (acc[f.severity] ?? 0) + 1), acc), {});
  const shots = run.steps.filter((s) => s.screenshot);
  const openStep = (idx: number | null | undefined) => {
    const i = shots.findIndex((s) => s.idx === idx);
    if (i >= 0) setViewer(i);
  };
  const totalMs = run.steps.reduce((a, s) => a + (s.duration_ms || 0), 0) || 1;

  return (
    <>
      <p className="back-link">
        <Link href="/runs">{lang === "ar" ? "→" : "←"} {t("back")}</Link>
      </p>
      <section className="card run-hero" aria-label={t("run.summary")}>
        <div className="run-hero-main">
          <h2 className="subject">
            <span className="mono" dir="ltr">
              {run.target_url}
            </span>
          </h2>
          <div className="meta-row">
            <StatusBadge status={run.status} />
            {run.stop_reason && (
              <span data-testid="stop-reason">
                {t("stopReason")}: <code>{run.stop_reason}</code>
              </span>
            )}
            {active && (
              <span className="live-pill">
                <span className="live-dot" aria-hidden="true" /> {t("live")}
              </span>
            )}
            <span>{formatTime(run.created_at, lang)}</span>
          </div>
          <p className="chips run-sev">
            {(["high", "medium", "low", "info"] as const).map((s) => (
              <span key={s} className="chip">
                <i className={`dot dot-${s}`} aria-hidden="true" />
                {formatNumber(counts[s] ?? 0, lang)} {t(`sev.${s}`)}
              </span>
            ))}
          </p>
        </div>
        <div className="toolbar run-actions">
          {active && (
            <button className="button danger" onClick={cancel} disabled={cancelling || run.cancel_requested}>
              {cancelling ? t("cancelling") : t("cancel")}
            </button>
          )}
          {!active && shots.length > 0 && (
            <button type="button" className="button" onClick={() => setViewer(0)} data-testid="open-viewer">
              <Icon name="eye" size={18} />
              {t("ev.title")}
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
      </section>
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

      <h2 className="section-title">{t("usage")}</h2>
      <dl className="summary" data-testid="usage">
        {USAGE_KEYS.map((k) => (
          <div className="metric" key={k}>
            <dt>{t(`usage.${k}`)}</dt>
            <dd>{formatNumber(run.usage[k], lang)}</dd>
          </div>
        ))}
      </dl>

      <div className="run-layout">
        <section aria-labelledby="findings-h" className="run-findings">
          <h2 id="findings-h" className="section-title">
            {t("findings")} ({formatNumber(run.findings.length, lang)})
          </h2>
          {run.findings.length === 0 ? (
            <p>{t("noFindings")}</p>
          ) : (
            <ul className="list enter" data-testid="findings">
              {run.findings.map((f, i) => (
                <FindingCard key={f.fingerprint} f={f} runId={run.id} i={i} onEvidence={() => openStep(f.step_idx)} canView={shots.some((s) => s.idx === f.step_idx)} />
              ))}
            </ul>
          )}

          {run.usage.skipped && run.usage.skipped.length > 0 && (
            <>
              <h2 className="section-title">{t("skipped")}</h2>
              <ul>
                {run.usage.skipped.map((s, i) => (
                  <li key={i}>
                    <code dir="ltr">{s.url ?? s.form}</code> — {s.reason}
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        <section aria-labelledby="tl-h" className="card run-timeline">
          <h2 id="tl-h" className="small-title">
            {t("tl.title")} ({formatNumber(run.steps.length, lang)} / {formatNumber(run.max_steps, lang)})
          </h2>
          <p className="help">{t("tl.lead")}</p>
          <ol className="timeline" data-testid="steps">
            {run.steps.map((s) => (
              <StepItem key={s.idx} s={s} runId={run.id} share={(s.duration_ms || 0) / totalMs} onOpen={() => openStep(s.idx)} />
            ))}
          </ol>
        </section>
      </div>

      <details className="card events">
        <summary>
          {t("events")} ({formatNumber(run.events.length, lang)})
        </summary>
        <ul>
          {run.events.map((e) => (
            <li key={e.seq}>
              <span className="help">{formatTime(e.at, lang)}</span> <strong>{e.level}</strong> {e.message}
            </li>
          ))}
        </ul>
      </details>

      {viewer !== null && (
        <EvidenceViewer runId={run.id} steps={shots} index={viewer} onIndex={setViewer} onClose={() => setViewer(null)} />
      )}
    </>
  );
}

function FindingCard({ f, runId, i, onEvidence, canView }: { f: Finding; runId: string; i: number; onEvidence: () => void; canView: boolean }) {
  const { t, lang } = usePrefs();
  // The server renders each finding in both languages from a message catalogue; older rows fall back to English.
  const title = f.text?.[lang]?.title ?? f.title;
  const detail = f.text?.[lang]?.detail ?? f.detail;
  const ev = f.evidence as Record<string, unknown>;
  const shot = typeof ev.screenshot === "string" ? ev.screenshot : null;
  return (
    <li className={`card finding finding-${f.severity}`} data-kind={f.kind} style={{ ["--i" as string]: i }}>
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
      <div className="finding-actions">
        {canView && (
          <button type="button" className="button secondary small" onClick={onEvidence}>
            <Icon name="eye" size={16} />
            {t("ev.open")}
          </button>
        )}
        <details>
          <summary>{t("evidence")}</summary>
          <pre className="mono" dir="ltr" style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(ev, null, 2)}</pre>
        </details>
      </div>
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

function StepItem({ s, runId, share, onOpen }: { s: Step; runId: string; share: number; onOpen: () => void }) {
  const { t, lang } = usePrefs();
  const found = s.outcome.new_findings > 0;
  return (
    <li className="tl-item step" data-found={found || undefined}>
      <span className="tl-node" aria-hidden="true" />
      <div className="tl-body">
        <p className="tl-head">
          <strong>
            {t("step")} {formatNumber(s.idx, lang)}
          </strong>{" "}
          <code dir="ltr">{s.outcome.kind}</code>
          {s.status_code !== null && <span className={`badge ${s.status_code >= 400 ? "sev-high" : "sev-info"}`}>HTTP {s.status_code}</span>}
          {found && (
            <span className="tl-count">
              +{formatNumber(s.outcome.new_findings, lang)} <span className="visually-hidden">{t("tl.newFindings")}</span>
            </span>
          )}
        </p>
        <p className="mono tl-url" dir="ltr">
          {s.url}
        </p>
        <p className="tl-meta help">
          <span className="tl-bar" aria-hidden="true">
            <span style={{ inlineSize: `${Math.max(4, Math.round(share * 100))}%` }} />
          </span>
          {formatNumber(s.duration_ms, lang)} ms · {formatNumber(s.outcome.passed_checks.length, lang)} {t("tl.checks")}
        </p>
        {s.outcome.error && (
          <p className="tl-error">
            {t("error")}: <code dir="ltr">{s.outcome.error}</code>
          </p>
        )}
        <details className="tl-why">
          <summary>
            {t("rationale")} ({s.planner})
          </summary>
          <p className="help">{s.rationale}</p>
          {s.outcome.passed_checks.length > 0 && (
            <ul className="passed" aria-label={t("passedChecks")}>
              {s.outcome.passed_checks.map((p, i) => (
                <li key={i}>✓ {p}</li>
              ))}
            </ul>
          )}
        </details>
      </div>
      {s.screenshot && (
        <button type="button" className="tl-thumb" onClick={onOpen} aria-label={`${t("ev.open")}: ${t("step")} ${s.idx}`}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={api.artifactUrl(runId, s.screenshot)} alt="" loading={s.idx <= 3 ? "eager" : "lazy"} />
        </button>
      )}
    </li>
  );
}
