"use client";

import { useRef, type KeyboardEvent } from "react";
import { usePrefs } from "@/lib/prefs";
import { SeverityBadge, formatNumber } from "@/app/ui";

/** The fields of a step the timeline and viewer need: live runs and the recorded demo both provide them. */
export type TimelineStep = {
  idx: number;
  kind: string | null;
  url: string | null;
  status_code: number | null;
  duration_ms: number;
  screenshot: string | null;
  screenshot_sha256?: string | null;
};
export type TimelineFinding = {
  fingerprint: string;
  severity: "critical" | "high" | "medium" | "low" | "info";
  step_idx: number | null;
  url: string | null;
  title: string;
  detail: string;
};

const RANK = { critical: 0, high: 1, medium: 2, low: 3, info: 4 } as const;

export function worstAt(findings: TimelineFinding[], idx: number): TimelineFinding["severity"] | null {
  const at = findings.filter((f) => f.step_idx === idx);
  if (!at.length) return null;
  return at.reduce((w, f) => (RANK[f.severity] < RANK[w] ? f.severity : w), at[0].severity);
}

/** Default selection: the first step with the most severe finding, else the latest step. */
export function defaultStep(steps: TimelineStep[], findings: TimelineFinding[]): number | null {
  if (!steps.length) return null;
  const ranked = steps
    .map((s) => ({ s, w: worstAt(findings, s.idx) }))
    .filter((x) => x.w !== null)
    .sort((a, b) => RANK[a.w!] - RANK[b.w!] || a.s.idx - b.s.idx);
  return ranked[0]?.s.idx ?? steps[steps.length - 1].idx;
}

/**
 * The run as a row of steps. Each step is a button (Left/Right/Home/End move between them); its colour is the
 * most severe finding recorded at that step. While a run is live the newest step is marked.
 */
export function ScanTimeline({
  steps, findings, selected, onSelect, live = false, maxSteps,
}: {
  steps: TimelineStep[];
  findings: TimelineFinding[];
  selected: number | null;
  onSelect: (idx: number) => void;
  live?: boolean;
  maxSteps?: number;
}) {
  const { t, lang } = usePrefs();
  const list = useRef<HTMLOListElement>(null);
  const move = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const rtl = document.documentElement.dir === "rtl";
    const next = { ArrowRight: rtl ? i - 1 : i + 1, ArrowLeft: rtl ? i + 1 : i - 1, Home: 0, End: steps.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    const j = Math.max(0, Math.min(steps.length - 1, next));
    onSelect(steps[j].idx);
    list.current?.querySelectorAll<HTMLButtonElement>("button")[j]?.focus();
  };
  return (
    <div className="timeline" data-live={live || undefined}>
      <ol ref={list} className="timeline-track" aria-label={t("timeline")} data-testid="timeline">
        {steps.map((s, i) => {
          const worst = worstAt(findings, s.idx);
          const n = findings.filter((f) => f.step_idx === s.idx).length;
          const isLast = i === steps.length - 1;
          return (
            <li key={s.idx}>
              <button
                type="button"
                className="bead"
                data-sev={worst ?? undefined}
                data-newest={live && isLast ? true : undefined}
                aria-pressed={selected === s.idx}
                tabIndex={selected === s.idx || (selected === null && i === 0) ? 0 : -1}
                onClick={() => onSelect(s.idx)}
                onKeyDown={(e) => move(e, i)}
                data-testid="timeline-step"
              >
                <span className="bead-n">{formatNumber(s.idx, lang)}</span>
                <span className="visually-hidden">
                  {" "}{s.kind ?? ""} {s.url ?? ""}
                  {n > 0 ? ` · ${formatNumber(n, lang)} ${t("findings")} (${t(`sev.${worst}`)})` : ""}
                </span>
              </button>
            </li>
          );
        })}
        {maxSteps && steps.length < maxSteps && live && (
          <li aria-hidden="true">
            <span className="bead bead-pending" />
          </li>
        )}
      </ol>
      <p className="timeline-legend help" aria-hidden="true">
        {(["high", "medium", "low", "info"] as const).map((s) => (
          <span key={s}>
            <i className="tl-dot" data-sev={s} /> {t(`sev.${s}`)}
          </span>
        ))}
        <span>
          <i className="tl-dot" /> {t("noFindingsShort")}
        </span>
      </p>
    </div>
  );
}

/** The selected step: its screenshot, what the browser saw, and the findings recorded there. */
export function EvidenceViewer({
  step, findings, src, verified = false,
}: {
  step: TimelineStep | null;
  findings: TimelineFinding[];
  src: (name: string) => string;
  verified?: boolean;
}) {
  const { t, lang } = usePrefs();
  if (!step) return null;
  const here = findings.filter((f) => f.step_idx === step.idx);
  return (
    <section className="viewer" aria-live="polite" data-testid="evidence-viewer">
      <figure className="viewer-shot">
        {step.screenshot ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={src(step.screenshot)} alt={`${t("screenshot")} · ${t("step")} ${step.idx}: ${step.url ?? ""}`}
            width={1280} height={800} loading="lazy" decoding="async" />
        ) : (
          <div className="viewer-noshot">{t("noScreenshot")}</div>
        )}
        <figcaption>
          <span className="mono" dir="ltr">{step.url}</span>
        </figcaption>
      </figure>
      <div className="viewer-side">
        <p className="eyebrow">
          {t("step")} {formatNumber(step.idx, lang)}
          {step.kind ? <> · <code dir="ltr">{step.kind}</code></> : null}
        </p>
        <dl className="kv viewer-meta">
          {step.status_code !== null && (<><dt>HTTP</dt><dd>{step.status_code}</dd></>)}
          <dt>{t("duration")}</dt>
          <dd>{formatNumber(step.duration_ms, lang)} ms</dd>
          {step.screenshot_sha256 && (
            <>
              <dt>SHA-256</dt>
              <dd className="mono hash" dir="ltr" title={step.screenshot_sha256}>
                {step.screenshot_sha256.slice(0, 16)}…
                {verified && <span className="badge ok-badge">{t("hashVerified")}</span>}
              </dd>
            </>
          )}
        </dl>
        {here.length === 0 ? (
          <p className="help">{t("noFindingsAtStep")}</p>
        ) : (
          <ul className="viewer-findings">
            {here.map((f) => (
              <li key={f.fingerprint}>
                <SeverityBadge severity={f.severity} />
                <strong>{f.title}</strong>
                <p>{f.detail}</p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
