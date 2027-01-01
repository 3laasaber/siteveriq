"use client";

import { useEffect, useState, type ReactNode } from "react";
import { usePrefs } from "@/lib/prefs";
import { fill } from "@/lib/i18n-live";
import type { LiveInput, Mission } from "@/lib/api";
import type { Key } from "@/lib/i18n";
import { addressAt, describeAction, pathOf, type LiveAction, type LiveState, type Thinking, type Use } from "@/lib/live";
import { SeverityBadge, formatNumber, formatUsd } from "@/app/ui";
import { Icon } from "@/components/Icon";

/** m:ss with the reader's digits. */
export function clock(seconds: number, lang: string): string {
  const s = Math.max(0, Math.floor(seconds));
  const two = new Intl.NumberFormat(lang === "ar" ? "ar-EG" : "en-US", { minimumIntegerDigits: 2 });
  return `${formatNumber(Math.floor(s / 60), lang)}:${two.format(s % 60)}`;
}

/** A sentence with an address or a field name inside it, each kept in its own direction. */
export function ActionText({ a }: { a: Pick<LiveAction, "kind" | "label" | "reason" | "step" | "test"> }) {
  const { t } = usePrefs();
  const d = describeAction(a, t);
  const parts = d.what.split(/(\{path\}|\{field\})/);
  return (
    <>
      {parts.map((p, i): ReactNode =>
        p === "{path}" ? <bdi key={i} className="path">{d.path}</bdi> : p === "{field}" ? <bdi key={i}>{d.field}</bdi> : <bdi key={i}>{p}</bdi>)}
    </>
  );
}

/** Seconds since a moment on the server's clock. */
export function Elapsed({ since, now }: { since: number; now: () => number }) {
  const { lang } = usePrefs();
  const [s, setS] = useState(0);
  useEffect(() => {
    const tick = () => setS(Math.max(0, now() - since));
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [since, now]);
  return <span className="elapsed">{clock(s, lang)}</span>;
}

/** What the browser is doing, why, and what should happen; or that the model is thinking, and for how long. */
export function NowCard({ action, goal, thinking, now, idle, title, onSkip }: {
  action: LiveAction | null; goal?: LiveAction | null; thinking: Thinking | null; now: () => number; idle: string; title?: string; onSkip?: () => void;
}) {
  const { t, lang } = usePrefs();
  const main = goal ?? action;
  const known = main ? describeAction(main, t) : null;
  return (
    <section className="now" aria-labelledby="now-h" data-testid="now" data-thinking={thinking ? true : undefined}>
      <h2 id="now-h" className="panel-h">
        {title ?? t("now.title")}
        {action && <span className="muted">{fill(t("prob.atStep"), { n: formatNumber(action.step, lang) })}</span>}
      </h2>
      <p className="now-what">{main ? <ActionText a={main} /> : idle}</p>
      {known && (
        <dl className="now-more">
          {known.why && <div><dt>{t("now.why")}</dt><dd dir="auto">{known.why}</dd></div>}
          {goal && action && action !== goal && <div><dt>{t("now.doing")}</dt><dd data-testid="now-doing"><ActionText a={action} /></dd></div>}
          {main?.expect && <div><dt>{t("now.expect")}</dt><dd dir="auto">{main.expect}</dd></div>}
          {action?.value && <div><dt>{t("now.value")}</dt><dd><bdi className="mono">{action.value}</bdi></dd></div>}
          {action?.observed && <div><dt>{t("now.saw")}</dt><dd dir="auto">{action.observed}</dd></div>}
        </dl>
      )}
      {onSkip && goal && !goal.goal && (
        <button type="button" className="button small secondary" onClick={onSkip} data-testid="skip-test">{t("ctl.skip")}</button>
      )}
      {thinking && (
        <div className="thinking" data-testid="thinking">
          <i aria-hidden="true" />
          <p>
            <b>{t(`think.${thinking.about}`) === `think.${thinking.about}` ? t("now.thinking") : t(`think.${thinking.about}`)}</b>{" "}
            <Elapsed since={thinking.at} now={now} />
            {thinking.model && <span className="help">{fill(t("now.model"), { model: "" })}<bdi>{thinking.model}</bdi></span>}
          </p>
        </div>
      )}
    </section>
  );
}

type Problem = { id: string; title: string; severity?: string; at: number; step: number | null; status: string; expected?: string; observed?: string; reason?: string | null };

/** Findings and suspects in one list, newest first. A confirmed suspect that became a finding is shown once. */
export function problemsOf(state: LiveState, lang: "en" | "ar"): { problems: Problem[]; notes: number } {
  const found = state.findings.filter((f) => f.severity !== "info").map((f): Problem => ({
    id: f.fingerprint, title: f.text?.[lang]?.title ?? f.text?.en?.title ?? f.kind, severity: f.severity, at: f.at, step: f.step, status: "confirmed",
  }));
  const titles = new Set(state.findings.flatMap((f) => [f.text?.en?.title, f.text?.ar?.title]));
  const open = state.suspects.filter((s) => !(s.status === "confirmed" && titles.has(s.title))).map((s): Problem => ({
    id: s.id, title: s.title, severity: s.severity, at: s.at, step: null, status: s.status, expected: s.expected, observed: s.observed, reason: s.reason,
  }));
  return {
    problems: [...found, ...open].sort((a, b) => b.at - a.at),
    notes: state.findings.filter((f) => f.severity === "info").length,
  };
}

export function ProblemList({ state }: { state: LiveState }) {
  const { t, lang } = usePrefs();
  const { problems, notes } = problemsOf(state, lang);
  const real = problems.filter((p) => p.status !== "rejected").length;
  return (
    <section className="panel" aria-labelledby="prob-h" data-testid="live-problems">
      <h2 id="prob-h" className="panel-h">
        {t("prob.title")} <span className="count" data-testid="live-problem-count">{formatNumber(real, lang)}</span>
      </h2>
      {problems.length === 0 ? <p className="help panel-empty">{t("prob.none")}</p> : (
        <ul className="panel-scroll probs" tabIndex={0} aria-label={t("prob.title")}>
          {problems.map((p) => (
            <li key={p.id} data-status={p.status} data-sev={p.severity}>
              <p className="prob-head">
                {p.severity && p.status !== "rejected" && <SeverityBadge severity={p.severity} />}
                {p.status !== "confirmed" && <span className="prob-state">{t(`prob.${p.status}`)}</span>}
                {p.step !== null && <span className="help">{fill(t("prob.atStep"), { n: formatNumber(p.step, lang) })}</span>}
              </p>
              <p className="prob-title" dir="auto">{p.title}</p>
              {p.status !== "rejected" && p.expected && <p className="help"><b>{t("prob.expected")}</b> <bdi>{p.expected}</bdi></p>}
              {p.status !== "rejected" && p.observed && <p className="help"><b>{t("prob.observed")}</b> <bdi>{p.observed}</bdi></p>}
              {p.reason && p.status === "rejected" && <p className="help" dir="auto">{p.reason}</p>}
            </li>
          ))}
        </ul>
      )}
      {notes > 0 && <p className="help panel-foot">{t("prob.notes")}: {formatNumber(notes, lang)}</p>}
    </section>
  );
}

const MARK: Record<Mission["status"], string> = { pending: "", running: "", passed: "check", problem: "alert", blocked: "minus", skipped: "minus" };

export function MissionList({ missions, site, onSkip, onAdd }: {
  missions: Mission[]; site?: { type?: string; purpose?: string } | null;
  onSkip?: () => void; onAdd?: (goal: string) => Promise<string | null>;
}) {
  const { t, lang } = usePrefs();
  const [text, setText] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const says = (m: Mission) => m.goal?.reached ? fill(t("plan.reached"), { n: formatNumber(m.goal.steps, lang) })
    : m.status === "running" && m.goal?.steps ? fill(t("plan.trying"), { n: formatNumber(m.goal.steps, lang) }) : null;
  const done = missions.filter((m) => m.status !== "pending" && m.status !== "running").length;
  return (
    <section className="panel" aria-labelledby="plan-h" data-testid="missions">
      <h2 id="plan-h" className="panel-h">
        {t("plan.title")}
        <span className="muted">{fill(t("plan.progress"), { done: formatNumber(done, lang), all: formatNumber(missions.length, lang) })}</span>
      </h2>
      <div className="panel-scroll" tabIndex={0} role="region" aria-labelledby="plan-h">
        {site?.purpose && <p className="plan-site" dir="auto"><b>{t("plan.site")}:</b> {site.purpose}</p>}
        <ol className="missions">
          {missions.map((m) => (
            <li key={m.id} data-status={m.status}>
              <i className="ms-mark" aria-hidden="true">{MARK[m.status] && <Icon name={MARK[m.status]} size={14} />}</i>
              <div>
                <p className="ms-title" dir="auto">{m.title}</p>
                <p className="help">
                  <b>{t(`ms.${m.status}`)}</b>{m.by === "person" && <> <span className="ms-yours">{t("plan.yours")}</span></>}{" "}
                  {says(m) && <span>{says(m)} </span>}
                  <bdi>{m.result || (m.status === "running" || m.status === "pending" ? m.why : "")}</bdi>
                </p>
                {!!m.goal?.checks?.length && (
                  <ul className="ms-checks" aria-label={t("plan.checks")}>
                    {m.goal.checks.map((c) => {
                      const how = c.ok === null ? "open" : c.ok ? "yes" : "no";
                      const key = `goal.${c.name}.${how}` as Key;
                      return (
                        <li key={c.name} data-ok={how}>
                          <Icon name={how === "yes" ? "check" : how === "no" ? "alert" : "minus"} size={12} />
                          <span className="visually-hidden">{t(`goal.${how}`)}: </span>
                          <span>{fill(t(key), c.params)}</span>
                        </li>
                      );
                    })}
                  </ul>
                )}
                {onSkip && m.status === "running" && m.goal && !m.goal.reached && (
                  <button type="button" className="button small secondary" onClick={onSkip} data-testid="skip-goal">{t("ctl.skipGoal")}</button>
                )}
              </div>
            </li>
          ))}
        </ol>
      </div>
      {onAdd && (
        <form className="ms-add" onSubmit={async (e) => {
          e.preventDefault();
          if (!text.trim()) return;
          const wrong = await onAdd(text.trim());
          setProblem(wrong);
          if (!wrong) setText("");
        }}>
          <label htmlFor="ms-add">{t("plan.add")}</label>
          <div>
            <input id="ms-add" value={text} onChange={(e) => setText(e.target.value)} maxLength={160} dir="auto" autoComplete="off" placeholder={t("plan.addHint")} data-testid="goal-text" />
            <button type="submit" className="button small" disabled={!text.trim()} data-testid="goal-add">{t("plan.addButton")}</button>
          </div>
          {problem && <p className="help" role="alert">{problem}</p>}
        </form>
      )}
    </section>
  );
}

/** Every action, newest first. Severity marks the steps where something was found. */
export function ActionLog({ state, start }: { state: LiveState; start: number | null }) {
  const { t, lang } = usePrefs();
  const rank = ["critical", "high", "medium", "low"];
  const worst = new Map<number, string>();
  for (const f of state.findings) {
    if (f.step === null || f.severity === "info") continue;
    const had = worst.get(f.step);
    if (!had || rank.indexOf(f.severity) < rank.indexOf(had)) worst.set(f.step, f.severity);
  }
  const actions = [...state.actions].reverse();
  return (
    <section className="panel log" aria-labelledby="log-h" data-testid="live-log">
      <h2 id="log-h" className="panel-h">{t("log.title")}</h2>
      {actions.length === 0 ? <p className="help panel-empty">{t("log.empty")}</p> : (
        <ol className="panel-scroll" tabIndex={0} aria-label={t("log.title")} reversed>
          {actions.map((a, i) => (
            <li key={`${a.step}-${a.at}`} data-now={(i === 0 && !a.done) || undefined} data-bad={a.ok === false || undefined}>
              <span className="log-time">{start !== null ? clock(a.at - start, lang) : formatNumber(a.step, lang)}</span>
              <span className="log-what">
                <ActionText a={a} />
                {a.observed && <span className="help" dir="auto"> {a.observed}</span>}
              </span>
              {worst.has(a.step) ? <SeverityBadge severity={worst.get(a.step)!} />
                : <span className="help">{i === 0 && !a.done ? t("log.now") : a.ok === false ? t("log.bad") : a.undecided ? t("log.undecided") : <Icon name="check" size={16} label={t("log.ok")} />}</span>}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

/** What the page asks its server for, and what goes wrong inside it. */
export function Traffic({ state }: { state: LiveState }) {
  const { t, lang } = usePrefs();
  const bad = state.net.filter((n) => n.status >= 400).length;
  const count = (key: string, n: number) => <>{t(key)} <span className="muted">{formatNumber(n, lang)}</span></>;
  return (
    <section className="traffic" aria-label={t("net.group")} data-testid="live-traffic">
      <div className="panel">
        <h2 className="panel-h"><span>{count("net.title", state.net.length)}</span>{bad > 0 && <span className="bad">{fill(t("net.bad"), { n: formatNumber(bad, lang) })}</span>}</h2>
        {state.net.length === 0 ? <p className="help panel-empty">{t("net.none")}</p> : (
          <ol className="panel-scroll" tabIndex={0} aria-label={t("net.title")} reversed>
            {[...state.net].reverse().map((n, i) => (
              <li key={`${n.at}-${n.url}-${state.net.length - i}`} data-bad={n.status >= 400 || undefined}>
                <bdi className="mono">{n.method}</bdi><bdi className="path">{pathOf(n.url)}</bdi>
                <span className="mono">{formatNumber(n.status, lang)}</span>
                <span className="help">{n.ms !== null && fill(t("net.ms"), { n: formatNumber(n.ms, lang) })}</span>
              </li>
            ))}
          </ol>
        )}
      </div>
      <div className="panel">
        <h2 className="panel-h"><span>{count("net.errors", state.errors.length)}</span></h2>
        {state.errors.length === 0 ? <p className="help panel-empty">{t("net.noErrors")}</p> : (
          <ol className="panel-scroll errors" tabIndex={0} aria-label={t("net.errors")} reversed>
            {[...state.errors].reverse().map((e, i) => <li key={`${e.at}-${state.errors.length - i}`}><bdi className="mono">{e.text}</bdi></li>)}
          </ol>
        )}
      </div>
    </section>
  );
}

export function Budget({ steps, maxSteps, seconds, maxSeconds, cost, maxCost, use }: {
  steps: number; maxSteps: number; seconds: number; maxSeconds: number; cost: number; maxCost: number; use: Use | null;
}) {
  const { t, lang } = usePrefs();
  const row = (key: string, value: number, max: number, show: (n: number) => string) => (
    <div className="budget-item" key={key}>
      <dt>{t(`budget.${key}`)}</dt>
      <dd>
        <bdi>{fill(t("budget.of"), { a: show(value), b: show(max) })}</bdi>
        <i aria-hidden="true"><b style={{ transform: `scaleX(${Math.min(1, max ? value / max : 0)})` }} /></i>
      </dd>
    </div>
  );
  return (
    <dl className="budget" data-testid="budget">
      {row("steps", Math.min(steps, maxSteps), maxSteps, (n) => formatNumber(n, lang))}
      {row("time", Math.min(seconds, maxSeconds), maxSeconds, (n) => clock(n, lang))}
      {maxCost > 0 && row("cost", use?.cost_usd ?? cost, maxCost, (n) => formatUsd(n, lang))}
      {use && use.calls > 0 && <div className="budget-item"><dt>{t("budget.asked")}</dt><dd><bdi>{fill(t("budget.tokens"), { n: formatNumber(use.calls, lang), k: formatNumber(use.tokens, lang) })}</bdi></dd></div>}
      {use?.memory_mb && <div className="budget-item"><dt>{t("budget.memory")}</dt><dd><bdi>{fill(t("budget.mb"), { n: formatNumber(use.memory_mb, lang) })}</bdi></dd></div>}
    </dl>
  );
}

export function Address({ url, label }: { url: string; label: string }) {
  let host = "", rest = url;
  try {
    host = new URL(url).host;
    rest = pathOf(url);
  } catch { /* shown as it is */ }
  return (
    <p className="address" dir="ltr" data-testid="stage-address">
      <span className="visually-hidden">{label}: </span>
      <b>{host}</b>{rest}
    </p>
  );
}
/** Shown as soon as the site has opened a second tab. `use`: this person controls the browser. */
export function Tabs({ tabs, use }: { tabs: LiveState["tabs"]; use?: ((e: LiveInput) => void) | null }) {
  const { t, lang } = usePrefs();
  if (tabs.list.length < 2) return null;
  return (
    <ul className="browser-tabs" dir="ltr" aria-label={t("ops.tabs")} data-testid="live-tabs">
      {tabs.list.map((tab, i) => {
        const name = <bdi>{tab.title || pathOf(tab.url)}</bdi>;
        const here = i === tabs.active ? "true" as const : undefined;
        return (
          <li key={i} aria-current={use ? undefined : here} data-active={here}>
            {use ? <button type="button" aria-current={here} onClick={() => use({ kind: "tab", tab: i })}>{name}</button> : <span>{name}</span>}
            {use && i > 0 && (
              <button type="button" className="browser-tab-close" onClick={() => use({ kind: "close_tab", tab: i })}>
                <Icon name="close" size={14} label={fill(t("ops.tabClose"), { n: formatNumber(i + 1, lang) })} />
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
export { addressAt };
