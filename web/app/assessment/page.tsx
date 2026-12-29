"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type Assessment, type AssessmentFinding, type AssessmentList } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { formatNumber, formatTime } from "../ui";

export default function AssessmentPage() {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const canEdit = me?.org.role === "owner" || me?.org.role === "admin";
  const [data, setData] = useState<AssessmentList | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.assessments());
    } catch {
      setError(t("apiDown"));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const running = data?.assessments.find((x) => x.status === "running");
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(load, 1000);
    return () => clearInterval(timer);
  }, [running?.id, load]); // eslint-disable-line react-hooks/exhaustive-deps

  async function change(work: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await work();
      await load();
    } catch (e) {
      const key = e instanceof ApiError && e.code ? `sec.err.${e.code}` : "";
      setError(!(e instanceof ApiError) ? t("apiDown") : key && t(key) !== key ? t(key) : e.message);
    } finally {
      setBusy(false);
    }
  }

  function start(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    change(() => api.startAssessment({ host: String(f.get("host")), authorization_confirmed: f.get("ok") === "on" }));
  }

  const past = data?.assessments.filter((x) => x.status !== "running") ?? [];
  return (
    <div className="stack">
      {error && <p className="alert" role="alert" data-testid="sec-error">{error}</p>}
      {data && data.hosts.length === 0 && (
        <div className="card stack" data-testid="sec-none">
          <p>{t("sec.localOnly")}</p>
          <p>{t("sec.needHost")} <Link href="/domains">{t("domains")}</Link></p>
        </div>
      )}
      {canEdit && data && data.hosts.length > 0 && !running && (
        <form className="card stack" onSubmit={start}>
          <div className="field">
            <label htmlFor="s-host">{t("sec.host")}</label>
            <select id="s-host" name="host" dir="ltr">{data.hosts.map((d) => <option key={d}>{d}</option>)}</select>
          </div>
          <p>{fill(t("sec.what"), { n: formatNumber(data.max_requests, lang), s: formatNumber(data.max_seconds, lang), r: formatNumber(data.per_second, lang) })}</p>
          <p className="help">{t("sec.localOnly")}</p>
          <label className="check"><input type="checkbox" name="ok" required /> <span>{t("sec.authorize")}</span></label>
          <div><button className="button" disabled={busy} data-testid="sec-start">{t("sec.start")}</button></div>
        </form>
      )}
      {running && (
        <section className="card" aria-labelledby="s-now" data-testid="sec-running">
          <div className="rec-head">
            <h2 id="s-now">{t("sec.running")} <bdi className="mono">{running.hostname}</bdi></h2>
            <button type="button" className="button danger" disabled={busy} data-testid="sec-stop" onClick={() => change(() => api.stopAssessment(running.id))}>{t("sec.stop")}</button>
          </div>
          <p role="status">{running.result.doing === "pages" ? t("sec.reading") : running.result.doing ? t(`sec.k.${running.result.doing}`) : t("loading")}</p>
          <Numbers a={running} />
          <Tests a={running} />
        </section>
      )}
      <section className="card">
        <h2>{t("sec.results")}</h2>
        {!data ? <p className="muted">{t("loading")}</p> : past.length === 0 ? <p className="empty">{t("sec.none")}</p> : (
          <ul className="rec-list">{past.map((x, i) => <Result key={x.id} a={x} open={i === 0} />)}</ul>
        )}
      </section>
    </div>
  );
}

function Numbers({ a }: { a: Assessment }) {
  const { t, lang } = usePrefs();
  const n = (v: number) => formatNumber(v, lang);
  return <p className="help" data-testid="sec-numbers">{fill(t("sec.numbers"), { p: n(a.result.pages), f: n(a.result.fields), r: n(a.result.requests), s: n(Math.round(a.result.seconds)) })}</p>;
}

function Result({ a, open }: { a: Assessment; open: boolean }) {
  const { t, lang } = usePrefs();
  const found = a.result.findings;
  const title = found.length ? fill(t("sec.found"), { n: formatNumber(found.length, lang) }) : t(a.status === "finished" ? "sec.clean" : "sec.partial");
  return (
    <li className="rec" data-testid="sec-result" data-status={a.status} data-reason={a.reason} data-findings={found.length}>
      <div className="rec-head">
        <h3>{title}</h3>
        {a.reason !== "finished" && <span className="badge def-failed">{t(`sec.why.${a.reason}`)}</span>}
      </div>
      <p className="help"><bdi className="mono">{a.hostname}</bdi> · {formatTime(a.created_at, lang)} · <bdi>{a.by_name}</bdi></p>
      <Numbers a={a} />
      {found.map((f, i) => <Finding key={i} f={f} />)}
      <details open={open}>
        <summary>{t("sec.tests")}</summary>
        <Tests a={a} />
        <p className="help">{t("sec.limits")}</p>
      </details>
    </li>
  );
}

function Finding({ f }: { f: AssessmentFinding }) {
  const { t } = usePrefs();
  const sent = [`${f.request.method} ${f.request.path}`, ...Object.entries(f.request.headers).map(([k, v]) => `${k}: ${v}`)].join("\n");
  return (
    <article className="sec-finding" data-testid="sec-finding" data-kind={f.kind}>
      <h4>{t(`sec.k.${f.kind}`)} <span className={`badge sev-${f.severity}`}>{t(`sev.${f.severity}`)}</span></h4>
      <p>{t(`sec.risk.${f.kind}`)}</p>
      <dl className="sec-facts">
        <dt>{t("sec.where")}</dt><dd><bdi className="mono">{f.path}{f.field && ` · ${f.field}`}</bdi></dd>
        <dt>{t("sec.sent")}</dt><dd><pre dir="ltr" tabIndex={0} aria-label={t("sec.sent")}>{sent}</pre></dd>
        <dt>{t("sec.saw")}</dt><dd><pre dir="ltr" tabIndex={0} aria-label={t("sec.saw")}>{f.observed}</pre></dd>
        <dt>{t("sec.fix")}</dt><dd>{t(`sec.fix.${f.kind}`)}</dd>
      </dl>
    </article>
  );
}

function Tests({ a }: { a: Assessment }) {
  const { t, lang } = usePrefs();
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={t("sec.tests")}>
      <table className="checks-table">
        <thead><tr>{["test", "places", "state"].map((k) => <th key={k} scope="col">{t(`sec.col.${k}`)}</th>)}</tr></thead>
        <tbody>
          {Object.entries(a.result.tests).map(([k, v]) => (
            <tr key={k} data-testid="sec-test" data-state={v.state}>
              <td>{t(`sec.k.${k}`)}</td>
              <td>{formatNumber(v.places, lang)}</td>
              <td className={v.found ? "warn-text" : undefined}>{v.found ? t("sec.state.found") : t(`sec.state.${v.state}`)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
