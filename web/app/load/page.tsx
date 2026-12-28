"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type LoadList, type LoadTest } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { formatNumber, formatTime } from "../ui";

export default function LoadPage() {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const canEdit = me?.org.role === "owner" || me?.org.role === "admin";
  const [data, setData] = useState<LoadList | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.loadTests());
    } catch {
      setError(t("apiDown"));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const running = data?.tests.find((x) => x.status === "running");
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
      const text = e instanceof ApiError && e.code ? t(`load.err.${e.code}`) : "";
      setError(!(e instanceof ApiError) ? t("apiDown") : text && !text.startsWith("load.") ? text : e.message);
    } finally {
      setBusy(false);
    }
  }

  function start(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    change(() => api.startLoad({
      host: String(f.get("host")), visitors: Number(f.get("visitors")), seconds: Number(f.get("seconds")), authorization_confirmed: f.get("ok") === "on",
      pages: String(f.get("pages")).split("\n").map((x) => x.trim()).filter(Boolean),
    }));
  }

  return (
    <div className="stack">
      {error && <p className="alert" role="alert" data-testid="load-error">{error}</p>}
      {data && data.verified_domains.length === 0 && <p className="card">{t("load.needDomain")} <Link href="/domains">{t("domains")}</Link></p>}
      {canEdit && data && data.verified_domains.length > 0 && !running && (
        <form className="card stack" onSubmit={start}>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="l-host">{t("load.host")}</label>
              <select id="l-host" name="host" dir="ltr">{data.verified_domains.map((d) => <option key={d}>{d}</option>)}</select>
            </div>
            <div className="field">
              <label htmlFor="l-visitors">{t("load.visitors")}</label>
              <input id="l-visitors" name="visitors" type="number" min={1} max={data.max_visitors} defaultValue={Math.min(20, data.max_visitors)} required />
            </div>
            <div className="field">
              <label htmlFor="l-seconds">{t("load.seconds")}</label>
              <input id="l-seconds" name="seconds" type="number" min={20} max={data.max_seconds} defaultValue={Math.min(40, data.max_seconds)} required />
            </div>
          </div>
          <div className="field">
            <label htmlFor="l-pages">{t("load.pages")}</label>
            <textarea id="l-pages" name="pages" rows={3} dir="ltr" defaultValue="/" maxLength={4000} aria-describedby="l-help" />
            <p className="help" id="l-help">{t("load.pagesHelp")}</p>
          </div>
          <label className="check"><input type="checkbox" name="ok" required /> <span>{t("load.authorize")}</span></label>
          <p className="help">{t("load.note")}</p>
          <div><button className="button" disabled={busy} data-testid="load-start">{t("load.start")}</button></div>
        </form>
      )}
      {running && (
        <section className="card" aria-labelledby="l-now" data-testid="load-running">
          <div className="rec-head">
            <h2 id="l-now">{t("load.running")} <bdi className="mono">{running.hostname}</bdi></h2>
            <button type="button" className="button danger" disabled={busy} data-testid="load-stop" onClick={() => change(() => api.stopLoad(running.id))}>{t("load.stop")}</button>
          </div>
          <Stages test={running} />
        </section>
      )}
      <section className="card">
        <h2>{t("load.results")}</h2>
        {!data ? <p className="muted">{t("loading")}</p> : data.tests.filter((x) => x.status !== "running").length === 0 ? <p className="empty">{t("load.none")}</p> : (
          <ul className="rec-list">
            {data.tests.filter((x) => x.status !== "running").map((x) => (
              <li key={x.id} className="rec" data-testid="load-result" data-status={x.status} data-reason={x.reason}>
                <div className="rec-head">
                  <h3 dir="auto">{sentence(x, t, lang)}</h3>
                  {x.reason !== "finished" && <span className="badge def-failed">{t(`load.why.${x.reason}`)}</span>}
                </div>
                <p className="help"><bdi className="mono">{x.hostname}</bdi> · {formatTime(x.created_at, lang)} · <bdi>{x.by_name}</bdi></p>
                <Stages test={x} />
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function sentence(x: LoadTest, t: (k: string) => string, lang: string): string {
  const v = x.verdict;
  if (!v || !x.stages.length) return t("load.v.nothing");
  const n = (k: number | null) => formatNumber(k ?? 0, lang);
  if (v.limit === null) return fill(t("load.v.fine"), { n: n(v.served) });
  return fill(t(v.served === null ? `load.v.none_${v.why}` : `load.v.limit_${v.why}`), { n: n(v.served), m: n(v.limit) });
}

function Stages({ test }: { test: LoadTest }) {
  const { t, lang } = usePrefs();
  const max = Math.max(1, ...test.stages.map((s) => s.p95));
  if (!test.stages.length) return <p className="muted">{t("loading")}</p>;
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={t("load.results")}>
      <table className="checks-table">
        <thead><tr>{["visitors", "wait", "most", "errors", "requests"].map((k) => <th key={k} scope="col">{t(`load.col.${k}`)}</th>)}</tr></thead>
        <tbody>
          {test.stages.map((s, i) => (
            <tr key={i} data-testid="load-stage">
              <td>{formatNumber(s.visitors, lang)}</td>
              <td>{formatNumber(s.p50, lang)} {t("mon.ms")}</td>
              <td><span className="load-bar"><span aria-hidden="true" style={{ inlineSize: `${(s.p95 / max) * 100}%` }} /></span> {formatNumber(s.p95, lang)} {t("mon.ms")}</td>
              <td className={s.errors ? "warn-text" : undefined}>{formatNumber(s.errors, lang)}</td>
              <td>{formatNumber(s.requests, lang)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
