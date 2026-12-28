"use client";

import { useEffect, useState, type KeyboardEvent } from "react";
import { api, type RunDetail } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { EvidenceViewer, ScanTimeline, defaultStep, type TimelineFinding, type TimelineStep } from "@/components/Evidence";
import { OwlPatrol, patrolStops } from "@/components/OwlPatrol";
import { Player, type Moment } from "@/components/live/Player";
import { SiteMap } from "@/components/live/SiteMap";

type Tab = "recording" | "map" | "places" | "steps";

/** What really happened, four ways: the recording, the map of the site, the place of each problem, and every step. */
export function EvidenceTabs({ run, moment }: { run: RunDetail; moment: Moment | null }) {
  const { t, lang } = usePrefs();
  const stops = patrolStops(run.findings, run.steps, lang);
  const map = run.agent?.map?.nodes?.length ? run.agent.map : null;
  const tabs = ([["recording", !!run.recording], ["map", !!map], ["places", stops.length > 0], ["steps", run.steps.length > 0]] as [Tab, boolean][])
    .filter(([, on]) => on).map(([k]) => k);
  const [picked, setPicked] = useState<Tab | null>(null);
  const [step, setStep] = useState<number | null>(null);
  useEffect(() => {
    if (moment) setPicked("recording");
  }, [moment]);
  if (!tabs.length) return null;
  const tab = picked && tabs.includes(picked) ? picked : tabs[0];
  const key = (e: KeyboardEvent, i: number) => {
    const rtl = lang === "ar";
    const j = { ArrowRight: rtl ? i - 1 : i + 1, ArrowLeft: rtl ? i + 1 : i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (j === undefined) return;
    e.preventDefault();
    const next = tabs[(j + tabs.length) % tabs.length];
    setPicked(next);
    document.getElementById(`ev-tab-${next}`)?.focus();
  };
  const steps: TimelineStep[] = run.steps.map((s) => ({
    idx: s.idx, kind: s.outcome.kind, url: s.url, status_code: s.status_code, duration_ms: s.duration_ms,
    screenshot: s.screenshot, screenshot_sha256: s.screenshot_sha256 ?? null,
  }));
  const findings: TimelineFinding[] = run.findings.map((f) => ({
    fingerprint: f.fingerprint, severity: f.severity, step_idx: f.step_idx, url: f.url,
    title: f.text?.[lang]?.title ?? f.title, detail: f.text?.[lang]?.detail ?? f.detail,
  }));
  const selected = step ?? defaultStep(steps, findings);
  const src = (n: string) => api.artifactUrl(run.id, n);
  return (
    <section className="evidence" id="evidence" aria-labelledby="evidence-h">
      <div className="section-head">
        <h2 id="evidence-h">{t("ev.title")}</h2>
        <p className="help">{t("ev.lead")}</p>
      </div>
      <div className="tabs" role="tablist" aria-labelledby="evidence-h">
        {tabs.map((k, i) => (
          <button key={k} type="button" role="tab" id={`ev-tab-${k}`} aria-selected={tab === k} aria-controls={tab === k ? "ev-panel" : undefined}
            tabIndex={tab === k ? 0 : -1} onClick={() => setPicked(k)} onKeyDown={(e) => key(e, i)} data-testid={`ev-tab-${k}`}>{t(`ev.${k}`)}</button>
        ))}
      </div>
      <div role="tabpanel" id="ev-panel" aria-labelledby={`ev-tab-${tab}`} className="tab-panel">
        {tab === "recording" && <Player run={run} moment={moment} />}
        {tab === "map" && map && <SiteMap map={map} runId={run.id} />}
        {tab === "places" && <div data-testid="run-patrol"><OwlPatrol stops={stops} steps={run.steps} src={src} /></div>}
        {tab === "steps" && (
          <div data-testid="run-timeline">
            <p className="help">{t("timelineHelp")}</p>
            <ScanTimeline steps={steps} findings={findings} selected={selected} onSelect={setStep} />
            <EvidenceViewer step={steps.find((s) => s.idx === selected) ?? null} findings={findings} src={src} />
          </div>
        )}
      </div>
    </section>
  );
}
