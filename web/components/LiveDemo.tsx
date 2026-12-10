"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { SeverityBadge, formatNumber, formatTime, formatUsd } from "@/app/ui";
import { api, type Showcase } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { Icon } from "./Icon";

export type ShowcaseState = { state: "loading" } | { state: "off" } | { state: "ready"; data: Showcase };

/** Loads the public live demo only where the API says it exists, so other deployments make no failing request. */
export function useShowcase(): ShowcaseState {
  const [s, setS] = useState<ShowcaseState>({ state: "loading" });
  useEffect(() => {
    let alive = true;
    fetch("/api/health", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((h) => (h?.showcase ? api.showcase() : null))
      .then((data) => alive && setS(data ? { state: "ready", data } : { state: "off" }))
      .catch(() => alive && setS({ state: "off" }));
    return () => {
      alive = false;
    };
  }, []);
  return s;
}

const REPLAY_MS = 650;

export function LiveDemo({ state }: { state: ShowcaseState }) {
  const { t, lang } = usePrefs();
  const [sel, setSel] = useState(0);
  const [replaying, setReplaying] = useState(false);
  const [allFindings, setAllFindings] = useState(false);
  const list = useRef<HTMLOListElement>(null);
  const data = state.state === "ready" ? state.data : null;
  const steps = useMemo(() => data?.steps ?? [], [data]);

  useEffect(() => {
    if (!replaying) return;
    const id = setInterval(() => {
      setSel((i) => {
        if (i >= steps.length - 1) {
          setReplaying(false);
          return i;
        }
        return i + 1;
      });
    }, REPLAY_MS);
    return () => clearInterval(id);
  }, [replaying, steps.length]);

  // Keep the selected step visible inside the timeline (not the page).
  useEffect(() => {
    const ol = list.current;
    const li = ol?.querySelector<HTMLElement>(`[data-idx="${sel}"]`);
    if (ol && li) {
      const top = li.offsetTop - ol.offsetTop;
      if (top < ol.scrollTop || top + li.offsetHeight > ol.scrollTop + ol.clientHeight) {
        ol.scrollTo({ top: top - ol.clientHeight / 2 + li.offsetHeight / 2 });
      }
    }
  }, [sel]);

  if (state.state === "loading") {
    return (
      <div className="demo-shell demo-empty" aria-live="polite">
        <p className="muted">{t("land.demo.loading")}</p>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="demo-shell demo-empty" data-testid="demo-off">
        <p>{t("land.demo.unavailable")}</p>
        <Link className="button" href="/register">
          {t("land.start")}
        </Link>
      </div>
    );
  }

  const u = data.run.usage;
  const counts = data.findings.reduce<Record<string, number>>((a, f) => ((a[f.severity] = (a[f.severity] ?? 0) + 1), a), {});
  const step = steps[sel];
  const stepFindings = data.findings.filter((f) => f.step_idx === step?.idx);
  const recs = data.monitor?.recommendations ?? [];

  return (
    <div className="demo-shell" data-testid="live-demo">
      <div className="demo-top">
        <p className="demo-recorded">
          <span className="live-dot" aria-hidden="true" />
          {t("land.demo.recorded")}: <time>{formatTime(data.run.finished_at ?? data.run.created_at, lang)}</time>
          <span className="muted"> · {t("land.demo.planner")}</span>
        </p>
        <button
          type="button"
          className="button secondary small"
          onClick={() => {
            if (replaying) {
              setReplaying(false);
            } else {
              setSel(0);
              setReplaying(true);
            }
          }}
          aria-pressed={replaying}
          data-testid="demo-replay"
        >
          <Icon name={replaying ? "stop" : "replay"} size={16} />
          {t(replaying ? "land.demo.stop" : "land.demo.replay")}
        </button>
      </div>

      <dl className="demo-stats">
        <div>
          <dt>{t("land.demo.findings")}</dt>
          <dd data-testid="demo-findings-count">{formatNumber(data.findings.length, lang)}</dd>
        </div>
        <div>
          <dt>{t("land.demo.steps")}</dt>
          <dd>{formatNumber(u.steps ?? steps.length, lang)}</dd>
        </div>
        <div>
          <dt>{t("land.demo.duration")}</dt>
          <dd>
            {formatNumber(Math.round((u.browser_seconds ?? 0) * 10) / 10, lang)} {t("seconds")}
          </dd>
        </div>
        <div>
          <dt>{t("land.demo.intact")}</dt>
          <dd>
            {formatNumber(data.evidence.intact, lang)} / {formatNumber(data.evidence.screenshots, lang)}
          </dd>
        </div>
        <div>
          <dt>{t("land.demo.blocked")}</dt>
          <dd>{formatNumber(u.blocked_requests ?? 0, lang)}</dd>
        </div>
        <div>
          <dt>{t("land.demo.cost")}</dt>
          <dd>{formatUsd(u.ai_cost_usd ?? 0, lang)}</dd>
        </div>
      </dl>

      <div className="demo-grid">
        <div className="demo-timeline">
          <h3 className="small-title">{t("land.demo.timeline")}</h3>
          <ol ref={list} aria-label={t("land.demo.timeline")}>
            {steps.map((s, i) => (
              <li key={s.idx} data-idx={i}>
                <button
                  type="button"
                  aria-current={i === sel ? "step" : undefined}
                  onClick={() => {
                    setReplaying(false);
                    setSel(i);
                  }}
                >
                  <span className="tl-dot" data-found={s.new_findings > 0 || undefined} aria-hidden="true" />
                  <span className="tl-main">
                    <span className="tl-title">
                      {t("land.demo.step")} {formatNumber(s.idx, lang)} · <code dir="ltr">{s.kind}</code>
                    </span>
                    <span className="tl-path" dir="ltr">
                      {s.path ?? ""}
                    </span>
                  </span>
                  {s.new_findings > 0 && <span className="tl-count">+{formatNumber(s.new_findings, lang)}</span>}
                </button>
              </li>
            ))}
          </ol>
        </div>

        <div className="demo-viewer" aria-live={replaying ? "off" : "polite"}>
          {step && (
            <>
              <div className="browser-frame">
                <div className="browser-bar" aria-hidden="true">
                  <i />
                  <i />
                  <i />
                  <span dir="ltr">demo-shop{step.path ?? ""}</span>
                </div>
                {step.screenshot ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    key={step.screenshot}
                    src={api.showcaseArtifactUrl(step.screenshot)}
                    alt={`${t("land.demo.evidenceFor")} ${step.idx}: ${step.title ?? step.path ?? ""}`}
                    data-testid="demo-shot"
                  />
                ) : (
                  <div className="browser-empty" />
                )}
                <span className="scan-sweep" aria-hidden="true" key={`sweep-${sel}`} />
              </div>
              <dl className="kv demo-kv">
                <dt>HTTP</dt>
                <dd>{step.status_code ?? "—"}</dd>
                <dt>{t("tl.checks")}</dt>
                <dd>{formatNumber(step.passed_checks, lang)}</dd>
                <dt>SHA-256</dt>
                <dd className="mono" dir="ltr">
                  {step.sha256 ? `${step.sha256.slice(0, 32)}…` : "—"}
                </dd>
              </dl>
              {stepFindings.length > 0 && (
                <ul className="demo-step-findings">
                  {stepFindings.map((f) => (
                    <li key={f.kind + f.path}>
                      <SeverityBadge severity={f.severity} /> {f.text[lang]?.title ?? f.text.en?.title}
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>
      </div>

      <div className="demo-bottom">
        <div>
          <h3 className="small-title">{t("run.findingsBySeverity")}</h3>
          <p className="chips">
            {(["high", "medium", "low", "info"] as const)
              .filter((s) => counts[s])
              .map((s) => (
                <span key={s} className="chip">
                  <i className={`dot dot-${s}`} aria-hidden="true" />
                  {formatNumber(counts[s], lang)} {t(`sev.${s}`)}
                </span>
              ))}
          </p>
          <ul className="demo-findings" data-testid="demo-findings">
            {(allFindings ? data.findings : data.findings.slice(0, 6)).map((f) => (
              <li key={f.kind + (f.path ?? "")}>
                <SeverityBadge severity={f.severity} />
                <span>
                  <strong>{f.text[lang]?.title ?? f.text.en?.title}</strong>
                  <span className="help">{f.text[lang]?.detail ?? f.text.en?.detail}</span>
                </span>
              </li>
            ))}
          </ul>
          {data.findings.length > 6 && (
            <button type="button" className="button secondary small demo-more" aria-expanded={allFindings}
              onClick={() => setAllFindings((v) => !v)} data-testid="demo-more">
              {t(allFindings ? "land.demo.fewer" : "land.demo.all")} ({formatNumber(data.findings.length, lang)})
            </button>
          )}
        </div>
        {data.monitor && (
          <div>
            <h3 className="small-title">{t("land.demo.defense")}</h3>
            <p className="help">
              {t("land.demo.monitor")}: <span className={`mon-${data.monitor.status}`}>{t(`mon.status.${data.monitor.status}`)}</span>
            </p>
            <ul className="demo-recs">
              {recs.map((r) => (
                <li key={r.key}>
                  <span className={`badge rec-${r.status}`}>{t(`mon.recStatus.${r.status}`)}</span>
                  <span>{t(`mon.rec.${r.key}`)}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
