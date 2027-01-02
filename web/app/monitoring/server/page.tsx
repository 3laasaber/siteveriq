"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, api, type Connector } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { Keys } from "@/components/ServerWatch";

const COMMANDS = ["docker compose build", "docker compose run --rm connector enrol", "docker compose up -d"].join("\n");

/** From a proved site to the first look of the program on the customer's server. Each step is real: the last one shows what arrived. */
export default function ServerSetup() {
  const { t } = usePrefs();
  const { me } = useSession();
  const canEdit = me?.org.role === "owner" || me?.org.role === "admin";
  const [sites, setSites] = useState<string[] | null>(null);
  const [host, setHost] = useState("");
  const [mode, setMode] = useState("monitor");
  const [health, setHealth] = useState("");
  const [code, setCode] = useState<string | null>(null);
  const [known, setKnown] = useState<Set<string>>(new Set());
  const [arrived, setArrived] = useState<Connector | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.monitors().then((d) => { setSites(d.verified_domains); setHost(d.verified_domains[0] ?? ""); }, () => setError(t("apiDown")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    if (!code || arrived?.seen_at) return;
    const timer = window.setInterval(() => api.connectors().then((d) => {
      const mine = d.connectors.find((c) => c.host === host && !known.has(c.id));
      if (mine) setArrived(mine);
    }, () => undefined), 2000);
    return () => window.clearInterval(timer);
  }, [code, arrived, host, known]);

  async function getCode() {
    setError(null);
    try {
      setKnown(new Set((await api.connectors()).connectors.map((c) => c.id)));
      setArrived(null);
      setCode((await api.connectorCode(host)).code);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("apiDown"));
    }
  }

  if (me && !canEdit) return <p className="help">{t("adminOnly")}</p>;
  if (!sites) return error ? <p className="alert" role="alert">{error}</p> : <p className="muted">{t("loading")}</p>;
  if (!sites.length) return <p className="notice">{t("srv.noSite")} <Link href="/domains">{t("domains")}</Link></p>;
  const file = [`IRONEYE_SERVER=${window.location.origin}`, `IRONEYE_SITE=https://${host}/`, ...(health.trim() ? [`IRONEYE_HEALTH=${health.trim().split(/\s/)[0]}`] : []), `IRONEYE_MODE=${mode}`].join("\n");

  return (
    <ol className="srv-steps enter">
      <li className="card">
        <h2>{t("srv.step1")}</h2>
        <div className="field">
          <label htmlFor="srv-host">{t("mon.domain")}</label>
          <select id="srv-host" dir="ltr" value={host} disabled={!!code} onChange={(e) => setHost(e.target.value)} aria-describedby="srv-host-help">
            {sites.map((s) => <option key={s}>{s}</option>)}
          </select>
          <p className="help" id="srv-host-help">{t("srv.step1Lead")}</p>
        </div>
      </li>
      <li className="card">
        <h2>{t("srv.step2")}</h2>
        <fieldset className="srv-modes">
          <legend className="visually-hidden">{t("srv.step2")}</legend>
          {([["monitor", "srv.monitorOnly"], ["propose", "srv.propose"]] as const).map(([value, text]) => (
            <label key={value}>
              <input type="radio" name="mode" value={value} checked={mode === value} onChange={() => setMode(value)} />
              <span><strong>{t(text)}</strong><span className="help">{t(`${text}Text`)}</span></span>
            </label>
          ))}
        </fieldset>
        <p className="help">{t("srv.noChangesYet")}</p>
        <div className="field">
          <label htmlFor="srv-health">{t("srv.health")}</label>
          <input id="srv-health" type="url" dir="ltr" placeholder="http://shop:8080/health" value={health} onChange={(e) => setHealth(e.target.value)} aria-describedby="srv-health-help" />
          <p className="help" id="srv-health-help">{t("srv.healthHelp")}</p>
        </div>
      </li>
      <li className="card">
        <h2>{t("srv.step3")}</h2>
        <p>{t("srv.needs")}</p>
        <p>{t("srv.file")}</p>
        <pre dir="ltr" tabIndex={0} data-testid="srv-file"><code>{file}</code></pre>
        <p>{t("srv.commands")}</p>
        <pre dir="ltr" tabIndex={0}><code>{COMMANDS}</code></pre>
        {code && !arrived && <p role="status">{t("srv.code")} <b dir="ltr" className="pair-code" data-testid="srv-code">{code}</b> <span className="help">{fill(t("srv.codeNote"), { host })}</span></p>}
        <button type="button" className={`button ${code ? "secondary" : ""}`} onClick={getCode} data-testid="srv-get-code">{t(code ? "srv.newCode" : "srv.getCode")}</button>
        {error && <p className="alert" role="alert">{error}</p>}
      </li>
      <li className="card" aria-live="polite">
        <h2>{t("srv.step4")}</h2>
        {!arrived?.seen_at ? <p className="muted">{t("srv.waiting")}</p> : (
          <div data-testid="srv-arrived">
            <p>{fill(t("srv.arrived"), { host })}</p>
            <Keys keys={arrived.keys} />
            <Link className="button" href={`/monitoring/server/${arrived.id}`}>{t("srv.open")}</Link>
          </div>
        )}
      </li>
    </ol>
  );
}
