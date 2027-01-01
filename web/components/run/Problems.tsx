"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, findingEngine, type Engine, type Finding, type Recheck, type RunDetail, type Standing } from "@/lib/api";
import { pathOf } from "@/lib/live";
import { usePrefs } from "@/lib/prefs";
import { fill } from "@/lib/i18n-live";
import { SeverityBadge, formatNumber, formatTime } from "@/app/ui";
import { Icon } from "@/components/Icon";
import { FixPrompt, Solutions } from "@/components/RichText";
import { HowFound } from "./HowFound";
import { RecheckButton, useRechecks } from "./Recheck";
import { byWeight, titleOf } from "./Verdict";

const PROOFS = new Set(["measured", "reproduced", "ai_reviewed"]);
export type OpenRequest = { fingerprint: string; n: number };

/** Problems, the most serious first, each closed to one line; notes and unconfirmed suspicions are kept apart. */
export function Problems({ run, open, onWatch }: { run: RunDetail; open: OpenRequest | null; onWatch: ((f: Finding) => void) | null }) {
  const { t, lang } = usePrefs();
  const [engine, setEngine] = useState<Engine | "all">("all");
  const { looks, start } = useRechecks(run);
  const sorted = [...run.findings].sort(byWeight);
  const problems = sorted.filter((f) => f.severity !== "info");
  const notes = sorted.filter((f) => f.severity === "info");
  const kinds = (["functional", "security", "performance"] as const).filter((e) => problems.some((f) => findingEngine(f) === e));
  const shown = problems.filter((f) => engine === "all" || findingEngine(f) === engine);
  // Confirmed suspects are findings already.
  const doubts = (run.agent?.suspects ?? []).filter((s) => s.status !== "confirmed");
  useEffect(() => {
    if (open) setEngine("all");
  }, [open]);

  return (
    <section className="problems" aria-labelledby="problems-h">
      <div className="section-head">
        <h2 id="problems-h">{t("f.title")} <span className="count">{formatNumber(problems.length, lang)}</span></h2>
        <p className="help">{t("f.lead")}</p>
      </div>
      {kinds.length > 1 && (
        <div className="filter" role="group" aria-label={t("f.type")} data-testid="engine-tabs">
          {(["all", ...kinds] as const).map((e) => (
            <button key={e} type="button" aria-pressed={engine === e} onClick={() => setEngine(e)}>
              {t(e === "all" ? "f.all" : `engine.${e}`)}{" "}
              <span>{formatNumber(e === "all" ? problems.length : problems.filter((f) => findingEngine(f) === e).length, lang)}</span>
              {e !== "all" && run.score !== null && <span className="visually-hidden"> {t("score")} {formatNumber(run.engine_scores[e], lang)}</span>}
            </button>
          ))}
        </div>
      )}
      {shown.length > 1 && <FixPrompt runId={run.id} engine={engine} />}
      <div data-testid="findings">
        {problems.length === 0 ? <p>{t("f.none")}</p> : shown.length === 0 ? <p>{t("f.noneFilter")}</p> : (
          <ul className="findings">
            {shown.map((f, i) => <FindingCard key={f.fingerprint} f={f} runId={run.id} first={i === 0} look={looks[f.fingerprint]} recheck={start} open={open} onWatch={onWatch} />)}
          </ul>
        )}
        {notes.length > 0 && (
          <details className="fold" data-testid="notes">
            <summary>{t("f.notes")} <span className="count">{formatNumber(notes.length, lang)}</span></summary>
            <ul className="findings">
              {notes.map((f) => <FindingCard key={f.fingerprint} f={f} runId={run.id} first={false} look={looks[f.fingerprint]} recheck={start} open={open} onWatch={onWatch} />)}
            </ul>
          </details>
        )}
      </div>
      {doubts.length > 0 && (
        <details className="fold" data-testid="unconfirmed">
          <summary>{t("f.unconfirmed")} <span className="count">{formatNumber(doubts.length, lang)}</span></summary>
          <p className="help">{t("f.unconfirmedLead")}</p>
          <ul className="doubts">
            {doubts.map((s) => (
              <li key={s.id}>
                <h3 dir="auto">{s.title}</h3>
                {s.standing && <p className="help" data-testid="doubt-standing" data-standing={s.standing}>{t(`standing.${s.standing}`)}</p>}
                <dl className="kv">
                  {s.expected && <><dt>{t("expected")}</dt><dd dir="auto">{s.expected}</dd></>}
                  {s.observed && <><dt>{t("actual")}</dt><dd dir="auto">{s.observed}</dd></>}
                  {s.reason && <><dt>{t("f.reason")}</dt><dd dir="auto">{s.reason}</dd></>}
                </dl>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function FindingCard({ f, runId, first, look, recheck, open, onWatch }: {
  f: Finding; runId: string; first: boolean; look?: Recheck; recheck: (fingerprint: string) => Promise<void>; open: OpenRequest | null; onWatch: ((f: Finding) => void) | null;
}) {
  const { t, lang } = usePrefs();
  const [shown, setShown] = useState(first);
  const text = f.text?.[lang];
  const ev = f.evidence;
  const engine = findingEngine(f);
  const found = ev.found as { at: number; browser: string | null; viewport?: [number, number] } | undefined;
  const proof = typeof ev.proof === "string" && PROOFS.has(ev.proof) ? ev.proof : null;
  // What a person just did here counts before what the server said when the page was opened.
  const [marked, setMarked] = useState<{ standing: Standing; mark: Finding["mark"] | null } | null>(null);
  const mark = marked ? marked.mark : f.mark ?? null;
  const base = marked?.standing ?? f.standing;
  const standing: Standing | undefined = base === "false_positive" ? base : look?.verdict === "closed" ? "fixed" : base === "fixed" ? "confirmed" : base;
  const id = `finding-${f.fingerprint}`;
  useEffect(() => {
    if (open?.fingerprint !== f.fingerprint) return;
    setShown(true);
    const el = document.getElementById(id);
    el?.closest("details.fold")?.setAttribute("open", "");
    el?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    el?.querySelector<HTMLElement>("summary")?.focus({ preventScroll: true });
  }, [open, f.fingerprint, id]);

  return (
    <li className="finding" id={id} data-kind={f.kind} data-engine={engine} data-sev={f.severity}>
      <details open={shown} onToggle={(e) => setShown(e.currentTarget.open)}>
        <summary>
          <SeverityBadge severity={f.severity} />
          <div className="finding-line">
            <h3 dir="auto">{titleOf(f, lang)}</h3>
            <span className="finding-meta">
              <span>{t(`engine.${engine}`)}</span>
              {f.url && <bdi className="path" dir="ltr">{pathOf(f.url)}</bdi>}
              {proof && <span className="proof" data-testid="proof" data-proof={proof}><Icon name="check" size={13} /> {t(`proof.${proof}`)}</span>}
              {standing && <span className={`standing ${standing}`} data-testid={standing === "fixed" ? "fixed" : "standing"} data-standing={standing}>{t(`standing.${standing}`)}</span>}
              {f.occurrences > 1 && <span>×{formatNumber(f.occurrences, lang)} {t("occurrences")}</span>}
            </span>
          </div>
        </summary>
        <div className="finding-body">
          <div className="finding-main">
            <p dir={text ? undefined : "auto"}>{text?.detail ?? f.detail}</p>
            {text?.why && <p><b>{t("whyItMatters")}</b> {text.why}</p>}
            {text?.fix && <p className="finding-fix"><b>{t("howToFix")}</b> {text.fix}</p>}
            <Solutions items={f.code} />
            <FixPrompt runId={runId} finding={f.fingerprint} />
            <RecheckButton f={f} look={look} start={recheck} />
            {f.standing && <MarkButton f={f} runId={runId} mark={mark} onMarked={setMarked} />}
            {proof && <p className="help">{t(`proofWhy.${proof}`)}{standing === "regression" && ` ${t("standingWhy.regression")}`}</p>}
            <dl className="kv">
              {f.url && <><dt>URL</dt><dd className="mono" dir="ltr">{f.url}</dd></>}
              {typeof ev.selector === "string" && <><dt>{t("how.element")}</dt><dd className="mono" dir="ltr">{ev.selector}</dd></>}
              {f.step_idx && <><dt>{t("step")}</dt><dd>{formatNumber(f.step_idx, lang)}</dd></>}
              {typeof ev.objective === "string" && <><dt>{t("f.objective")}</dt><dd dir="auto">{ev.objective}</dd></>}
              {found && (
                <><dt>{t("f.found")}</dt><dd data-testid="found-with">
                  <bdi>{formatTime(found.at, lang)}</bdi>
                  {found.browser && <>{lang === "ar" ? "، " : ", "}<bdi>{found.browser}</bdi></>}
                  {found.viewport?.[0] && <>{lang === "ar" ? "، " : ", "}<bdi dir="ltr">{found.viewport.join(" × ")}</bdi></>}
                </dd></>
              )}
              {"expected" in ev && (
                <>
                  <dt>{t("expected")}</dt><dd className="mono" dir="auto">{String(ev.expected)}</dd>
                  <dt>{t("actual")}</dt><dd className="mono" dir="auto">{String(ev.actual)}</dd>
                </>
              )}
            </dl>
            <p className="finding-actions">
              {onWatch && f.step_idx !== null && (
                <button type="button" className="button small" onClick={() => onWatch(f)} data-testid="watch-moment"><Icon name="play" size={16} /> {t("rec.watch")}</button>
              )}
              <Link className="button secondary small" href={`/assistant?run=${runId}&finding=${encodeURIComponent(f.fingerprint)}`}><Icon name="chatbot" size={16} /> {t("ai.askFix")}</Link>
            </p>
            <details className="raw">
              <summary>{t("f.raw")}</summary>
              <pre className="mono" dir="ltr" tabIndex={0}>{JSON.stringify(ev, null, 2)}</pre>
            </details>
          </div>
          {shown && f.url && <HowFound f={f} runId={runId} recorded={!!onWatch} />}
        </div>
      </details>
    </li>
  );
}

/** A person can say that a finding is no problem here, with a reason, and can take that back. */
function MarkButton({ f, runId, mark, onMarked }: {
  f: Finding; runId: string; mark: Finding["mark"] | null; onMarked: (r: { standing: Standing; mark: Finding["mark"] | null }) => void;
}) {
  const { t } = usePrefs();
  const [asking, setAsking] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const send = async (no: boolean) => {
    if (busy) return;
    setBusy(true);
    setFailed(false);
    try {
      onMarked(await api.markFinding(runId, f.fingerprint, no, note));
      setAsking(false);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };
  const field = `mark-${f.fingerprint}`;
  return (
    <div className="mark" data-testid="mark">
      {mark ? (
        <>
          <p><b>{t("mark.said")}</b> <bdi>{mark.note}</bdi></p>
          <button type="button" className="button secondary small" aria-disabled={busy} onClick={() => send(false)}>{t("mark.undo")}</button>
        </>
      ) : asking ? (
        <form onSubmit={(e) => { e.preventDefault(); void send(true); }}>
          <label htmlFor={field}>{t("mark.note")}</label>
          <input id={field} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} required autoFocus dir="auto" aria-describedby={`${field}-help`} />
          <p className="help" id={`${field}-help`}>{t("mark.help")}</p>
          <p className="finding-actions">
            <button type="submit" className="button small" aria-disabled={busy}>{t("mark.save")}</button>
            <button type="button" className="button secondary small" onClick={() => setAsking(false)}>{t("mark.cancel")}</button>
          </p>
        </form>
      ) : (
        <button type="button" className="button secondary small" onClick={() => setAsking(true)}>{t("mark.do")}</button>
      )}
      {failed && <p role="alert">{t("mark.error")}</p>}
    </div>
  );
}
