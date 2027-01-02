"use client";

import { useEffect, useState } from "react";
import { api, type Area, type AreaCheck, type Report, type RunDetail } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { formatNumber, formatWhen } from "@/app/ui";
import { Connect, connectable } from "./Connect";
import { Tried } from "./Tried";

const SIGN: Record<AreaCheck["result"], string> = { passed: "✓", failed: "✕", unclear: "?", not_run: "–", not_applicable: "·" };

export function useReport(run: RunDetail | null): { report: Report | null; failed: boolean } {
  const [got, setGot] = useState<{ report: Report | null; failed: boolean }>({ report: null, failed: false });
  const id = run && run.finished_at ? run.id : null;
  useEffect(() => {
    if (!id) return;
    let live = true;
    api.report(id).then((report) => live && setGot({ report, failed: false }), () => live && setGot({ report: null, failed: true }));
    return () => { live = false; };
  }, [id]);
  return got;
}

/** Each area for itself: what was checked, what was not and why, and how its score came about. */
export function Areas({ run, report, failed, onOpen }: { run: RunDetail; report: Report | null; failed: boolean; onOpen: (fingerprint: string) => void }) {
  const { t, lang } = usePrefs();
  const n = (v: number) => formatNumber(v, lang);
  if (!report) return <section className="areas"><h2>{t("area.title")}</h2><p role="status">{t(failed ? "area.failed" : "area.loading")}</p></section>;
  const c = report.counts;
  const { rules, site, scope } = report;
  const comma = lang === "ar" ? "، " : ", ";
  const facts = [
    [t("area.says"), site.says], [t("area.modelSays"), site.model_says], [t("area.languages"), site.languages.join(comma)], [t("area.functions"), site.functions.map((f) => f.text[lang]).join(comma)],
    [t("area.range"), scope.read_only === null ? "" : fill(t("area.rangeText"), { pages: n(scope.pages), known: n(scope.known_pages), percent: n(scope.page_percent), links: n(scope.links.answered) }) + ". " + t(scope.read_only ? "area.readOnly" : "area.changes")],
  ].filter(([, v]) => v);

  return (
    <section className="areas" aria-labelledby="areas-h" data-testid="areas">
      <div className="section-head">
        <h2 id="areas-h">{t("area.title")}</h2>
        <p className="help">{fill(t("area.lead"), { passed: n(c.passed), failed: n(c.failed), unknown: n(c.not_run + c.unclear) })}</p>
      </div>
      {report.overall.withheld.length > 0 && (
        <div className="withheld" data-testid="withheld">
          <b>{t("area.noOverall")}</b>
          <ul>{report.overall.withheld.map((w) => <li key={w.id}>{w.text[lang]}</li>)}</ul>
        </div>
      )}
      {facts.length > 0 && <dl className="areas-facts" aria-label={t("area.about")}>{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd dir="auto">{v}</dd></div>)}</dl>}
      <ul className="area-list">
        {report.areas.map((a) => <AreaRow key={a.id} a={a} run={run} report={report} onOpen={onOpen} />)}
      </ul>
      <Tried tried={report.tried} />
      {report.suggestions.length > 0 && (
        <details className="fold" data-testid="suggestions">
          <summary>{t("area.suggestions")} <span className="count">{n(report.suggestions.length)}</span></summary>
          <p className="help">{t("area.suggestionsLead")}</p>
          <ul>{report.suggestions.map((s) => <li key={s.id}>{s.text[lang]}<br /><span className="help path">{s.pages.join(", ")}{s.count > s.pages.length && ` +${s.count - s.pages.length}`}</span></li>)}</ul>
        </details>
      )}
      <details className="fold">
        <summary>{t("area.how")}</summary>
        <p>{t("area.how1")}</p>
        <p>{fill(t("area.how2"), { critical: n(rules.caps.critical), high: n(rules.caps.high), medium: n(rules.caps.medium), low: n(rules.caps.low) })}</p>
        <p>{fill(t("area.how3"), { coverage: n(rules.min_coverage), pages: n(rules.enough_pages), percent: n(rules.enough_percent) })}</p>
      </details>
    </section>
  );
}

function AreaRow({ a, run, report, onOpen }: { a: Area; run: RunDetail; report: Report; onOpen: (fingerprint: string) => void }) {
  const { t, lang } = usePrefs();
  const n = (v: number) => formatNumber(v, lang);
  const worst = a.findings.find((f) => run.findings.some((x) => x.fingerprint === f && x.severity !== "info"));
  return (
    <li>
      <details className="area" data-testid={`area-${a.id}`} data-state={a.state}>
        <summary>
          <span className="area-name">{a.name[lang]}</span>
          <span className="area-state">{a.state_text[lang]}</span>
          {a.checks.length > 0 && a.coverage > 0 ? <span className="area-cover"><i aria-hidden="true"><b style={{ inlineSize: `${a.coverage}%` }} /></i> {fill(t("area.checked"), { n: n(a.coverage) })}</span> : <span className="area-cover" />}
          <span className="area-score"><span className="visually-hidden">{t("area.score")} </span>{a.score === null ? "–" : n(a.score)}</span>
        </summary>
        <div className="area-body">
          {a.checks.length === 0 && a.reasons.map((r) => <p key={r.id}>{r.text[lang]}</p>)}
          {a.score !== null && a.limited_to && <p className="help">{n(a.score)} {fill(t("area.out"), { n: n(a.limited_to) })}</p>}
          {a.checks.length > 0 && (
            <ul className="area-checks">
              {a.checks.map((c) => (
                <li key={c.id} data-result={c.result}>
                  <i aria-hidden="true">{SIGN[c.result]}</i>
                  <span>
                    <b>{t(`area.result.${c.result}`)}:</b> {c.text[lang]}
                    {c.value !== undefined && c.value !== null && <> <bdi className="help">({c.value})</bdi></>}
                    {c.of > 1 && (c.result === "passed" || c.result === "unclear") && a.group === "browse" && <span className="help"> {fill(t("area.pages"), { n: n(c.pages), of: n(c.of) })}</span>}
                    {c.why && <span className="help area-why">{report.why[c.why]?.[lang]}</span>}
                  </span>
                  <span className="help">{fill(t("area.weight"), { n: n(c.weight) })}</span>
                </li>
              ))}
            </ul>
          )}
          <Numbers a={a} />
          {worst && <button type="button" className="button secondary small" onClick={() => onOpen(worst)}>{t("area.show")}</button>}
          {a.limit && <p className="help"><b>{t("area.limit")}:</b> {a.limit[lang]}</p>}
          {connectable(a.id) && <Connect area={a.id} host={new URL(run.target_url).hostname} connected={a.state !== "connect"} />}
        </div>
      </details>
    </li>
  );
}

function Numbers({ a }: { a: Area }) {
  const { t, lang } = usePrefs();
  const n = (v: number) => formatNumber(v, lang);
  if (a.id === "conversion")
    return <ol>{a.numbers.filter((x) => x.id === "step").map((x) => <li key={x.name}><bdi>{x.name}</bdi>: {fill(t("area.visitors"), { n: n(Number(x.value)) })}{typeof x.lost_percent === "number" && <span className="help"> {fill(t("area.lost"), { n: n(x.lost_percent) })}</span>}</li>)}</ol>;
  if (a.id === "competitors" && a.numbers.length > 0)
    return (
      <div className="table-wrap" tabIndex={0} role="region" aria-label={a.name[lang]}>
        <table>
          <thead><tr><th scope="col">{t("area.range")}</th>{(["device", "loads", "lcp_ms", "cls", "page_kb"] as const).map((k) => <th scope="col" key={k}>{t(`src.${k}`)}</th>)}</tr></thead>
          <tbody>{a.numbers.map((x) => <tr key={x.name}><th scope="row"><bdi>{x.name || t("area.yours")}</bdi></th><td>{t(`src.device.${x.device}`)}</td>{[x.loads, x.lcp_ms, x.cls, x.page_kb].map((v, i) => <td key={i}>{v === null || v === undefined ? "–" : n(v)}</td>)}</tr>)}</tbody>
        </table>
      </div>
    );
  if (a.group === "watch" && a.numbers.length > 0)
    return <dl className="areas-facts">{a.numbers.map((x, i) => <div key={i}><dt dir="auto">{x.label?.[lang] ?? x.name ?? x.id}</dt><dd>{x.text?.[lang] ?? (x.id === "last_check_at" || x.id === "change" ? formatWhen(Number(x.value), lang) : typeof x.value === "number" ? n(x.value) : x.value ?? "–")} {x.status}</dd></div>)}</dl>;
  return null;
}
