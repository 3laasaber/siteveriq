"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { EvidenceViewer, ScanTimeline, defaultStep, type TimelineFinding, type TimelineStep } from "@/components/Evidence";
import { formatNumber, formatTime, formatUsd } from "@/app/ui";
import { Icon } from "@/components/Icon";
import type { Snapshot } from "./snapshot";

/**
 * The demo run, explorable: the same timeline and evidence viewer as the command center. It shows the committed
 * export of a real run; on a preview whose API offers /api/showcase, it shows that preview's seeded run instead.
 * The owl's walk above it always uses the committed export: it needs the close-ups that only the export carries.
 */
export function Demo({ snap: recorded }: { snap: Snapshot }) {
  const [live, setLive] = useState<Snapshot | null>(null);
  useEffect(() => {
    let current = true;
    api
      .health()
      // Ask only where it is offered, so visitors elsewhere do not cause a 404.
      .then((h) => (h.showcase ? api.showcase() : null))
      .then((s) => {
        const snap = s as Snapshot | null;
        if (current && snap?.live && Array.isArray(snap.steps) && snap.steps.length) setLive(snap);
      })
      .catch(() => {
        /* no API here (a web-only deployment) or no recorded demo run: the committed export stays */
      });
    return () => {
      current = false;
    };
  }, []);
  return <DemoView key={live ? "live" : "recorded"} snap={live ?? recorded} />;
}

function DemoView({ snap }: { snap: Snapshot }) {
  const { t, lang } = usePrefs();
  const steps: TimelineStep[] = snap.steps;
  const findings: TimelineFinding[] = useMemo(
    () =>
      snap.findings.map((f) => ({
        fingerprint: f.fingerprint, severity: f.severity, step_idx: f.step_idx, url: f.url,
        title: f.text[lang]?.title ?? f.text.en.title, detail: f.text[lang]?.detail ?? f.text.en.detail,
      })),
    [snap, lang],
  );
  const [sel, setSel] = useState<number | null>(() => defaultStep(steps, findings));
  const step = steps.find((s) => s.idx === sel) ?? null;
  const caught = snap.defects.filter((d) => d.found).length;
  const u = snap.run.usage;
  const byPrint = new Map(findings.map((f) => [f.fingerprint, f]));
  // The committed export ships only the screenshots its findings point to; the live demo serves every verified one.
  const exported = new Set(
    snap.live
      ? steps.map((s) => s.screenshot).filter(Boolean)
      : ["step-001.jpg", ...snap.findings.map((f) => f.evidence.screenshot).filter(Boolean)],
  );

  return (
    <div className="demo">
      <p className="demo-prov help" data-testid="demo-provenance" data-live={snap.live || undefined}>
        {snap.live
          ? t("lp.demo.live")
              .replace("{date}", formatTime(snap.provenance.finished_at, lang))
              .replace("{intact}", formatNumber(snap.evidence?.intact ?? 0, lang))
              .replace("{total}", formatNumber(snap.evidence?.screenshots ?? 0, lang))
          : t("lp.demo.provenance")
              .replace("{id}", (snap.provenance.run_id ?? "").slice(0, 8))
              .replace("{date}", formatTime(snap.provenance.finished_at, lang))}
      </p>
      <div className="demo-grid">
        <section className="demo-card demo-defects" aria-labelledby="demo-defects-h">
          <h3 id="demo-defects-h">
            {t("lp.demo.defects")}{" "}
            <span className="demo-score" data-testid="demo-caught">
              {formatNumber(caught, lang)}/{formatNumber(snap.defects.length, lang)}
            </span>
          </h3>
          <ul>
            {snap.defects.map((d) => {
              const f = d.finding ? byPrint.get(d.finding) : undefined;
              return (
                <li key={d.key} data-found={d.found || undefined}>
                  <span className="defect-state" aria-hidden="true">
                    <Icon name={d.found ? "check" : "close"} size={16} />
                  </span>
                  <span className="visually-hidden">{d.found ? t("lp.demo.caught") : t("lp.demo.missed")}: </span>
                  {f && f.step_idx ? (
                    <button type="button" className="linklike" onClick={() => setSel(f.step_idx)}>
                      {f.title}
                    </button>
                  ) : (
                    <span>{f?.title ?? d.description}</span>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
        <section className="demo-card demo-measured" aria-labelledby="demo-measured-h">
          <h3 id="demo-measured-h">{t("lp.demo.measured")}</h3>
          <dl className="demo-kpis">
            <div><dt>{t("lp.stat.steps")}</dt><dd>{formatNumber(u.steps, lang)}</dd></div>
            <div><dt>{t("lp.stat.time")}</dt><dd>{formatNumber(Math.round(u.browser_seconds), lang)} s</dd></div>
            <div><dt>{t("findings")}</dt><dd>{formatNumber(snap.findings.length, lang)}</dd></div>
            <div><dt>{t("lp.demo.ai")}</dt><dd>{formatUsd(snap.cost.ai_usd, lang)}</dd></div>
            <div className="wide"><dt>{t("lp.demo.cost")}</dt><dd data-testid="demo-cost">{formatUsd(snap.cost.run_usd, lang)}</dd></div>
          </dl>
          <p className="help">{t("lp.demo.costNote")}</p>
        </section>
      </div>

      <section className="demo-card demo-run" aria-labelledby="demo-tl-h">
        <h3 id="demo-tl-h">{t("timeline")}</h3>
        <p className="help">{t("timelineHelp")}</p>
        <ScanTimeline steps={steps} findings={findings} selected={sel} onSelect={setSel} />
        <EvidenceViewer
          step={step && step.screenshot && !exported.has(step.screenshot) ? { ...step, screenshot: null } : step}
          findings={findings}
          src={(n) => (snap.live ? api.showcaseArtifactUrl(n) : `/demo/${n}`)}
          verified
        />
      </section>

      {snap.monitor && (
        <section className="demo-card demo-recs" aria-labelledby="demo-recs-h">
          <h3 id="demo-recs-h">{t("lp.demo.recs")}</h3>
          <p className="help">{t("lp.demo.recsLead")}</p>
          <ul>
            {snap.monitor.recommendations.map((r) => (
              <li key={r.key}>
                <p className="rec-title">
                  <strong>{t(`mon.rec.${r.key}`)}</strong> <span className="badge">{t(`mon.recStatus.${r.status}`)}</span>
                </p>
                {r.proposal && (
                  <dl className="kv">
                    <dt>{t("lp.demo.change")}</dt>
                    <dd><code dir="ltr">{r.proposal.change}</code></dd>
                    <dt>{t("lp.demo.undo")}</dt>
                    <dd>{r.proposal.rollback}</dd>
                  </dl>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="demo-try">
        <Link className="button secondary" href="/runs/new">
          {t("lp.demo.tryIt")}
        </Link>
      </p>
    </div>
  );
}
