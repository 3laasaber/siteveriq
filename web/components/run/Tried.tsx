"use client";

import type { Ending, Tried as Data } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { formatNumber } from "@/app/ui";

function pathOf(url: string) {
  try { const u = new URL(url); return u.pathname + u.search; } catch { return url; }
}

/** Of everything that the scan found: how much was used, how it ended, and why the rest was left. */
export function Tried({ tried }: { tried: Data | null }) {
  const { t, lang } = usePrefs();
  const n = (v: number) => formatNumber(v, lang);
  const ends = tried ? (Object.keys(tried.results) as Ending[]) : [];
  return (
    <details className="fold" data-testid="tried">
      <summary>{t("tried.title")}</summary>
      {!tried ? <p>{t("tried.old")}</p> : (
        <>
          <p className="help">{t("tried.lead")}</p>
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("tried.title")}>
            <table className="checks-table">
              <thead><tr><th scope="col">{t("tried.thing")}</th><th scope="col">{t("tried.total")}</th>{ends.map((k) => <th scope="col" key={k}>{tried.results[k][lang]}</th>)}</tr></thead>
              <tbody>
                {tried.rows.map((r) => (
                  <tr key={r.group} data-group={r.group}>
                    <th scope="row">{r.name[lang]}</th><td><b>{n(r.total)}</b></td>
                    {ends.map((k) => <td key={k} data-end={k}>{r.results[k] ? n(r.results[k]) : "–"}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul>
            {tried.rows.flatMap((r) => r.reasons.map((x) => (
              <li key={`${r.group}-${x.result}-${x.why}`}>{r.name[lang]}: <b>{n(x.n)}</b> {tried.results[x.result][lang]}. <span className="help">{tried.why[x.why][lang]}</span></li>
            )))}
          </ul>
          {tried.items.length > 0 && (
            <details className="fold">
              <summary>{t("tried.list")} <span className="count">{n(tried.items.length + tried.more)}</span></summary>
              <ul>
                {tried.items.map((i, at) => <li key={at}>{i.label && <><bdi>{i.label}</bdi> </>}<bdi dir="ltr" className={i.label ? "help path" : "path"}>{pathOf(i.url)}</bdi>: {tried.results[i.result][lang]}{i.why && <span className="help"> {tried.why[i.why][lang]}</span>}</li>)}
                {tried.more > 0 && <li>{fill(t("tried.more"), { n: n(tried.more) })}</li>}
              </ul>
            </details>
          )}
        </>
      )}
    </details>
  );
}
