"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, api, type Computer } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { formatNumber, formatTime } from "@/app/ui";
import { Icon } from "./Icon";

/** The organization's own computers that run scans (the local runner). They connect to the server, never the other way round. */
export function ComputersCard() {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const [all, setAll] = useState<Computer[] | null>(null);
  const [code, setCode] = useState<{ code: string; expires_at: number } | null>(null);
  const [asking, setAsking] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const admin = me?.org.role === "owner" || me?.org.role === "admin";

  const load = useCallback(() => api.computers().then((d) => setAll(d.devices), () => setError(t("apiDown"))), [t]);
  useEffect(() => {
    void load();
    const timer = window.setInterval(load, code ? 3000 : 15000);
    return () => window.clearInterval(timer);
  }, [load, code]);
  const known = all?.length ?? 0;
  const [before, setBefore] = useState(0);
  useEffect(() => {
    if (code && known > before) setCode(null); // the new computer has arrived
  }, [code, known, before]);

  async function act(what: () => Promise<unknown>) {
    setError(null);
    try {
      await what();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("apiDown"));
    }
  }
  const gb = (mb: number) => formatNumber(Math.round(mb / 102.4) / 10, lang);

  return (
    <section className="card span-12" style={{ gridColumn: "1 / -1" }} aria-labelledby="computers-h" data-testid="computers">
      <h2 id="computers-h">{t("pc.title")}</h2>
      <p className="help">{t("pc.lead")}</p>
      {all && all.length > 0 && (
        <ul className="services">
          {all.map((c) => (
            <li className="service" key={c.id} data-testid="computer" data-ok={c.online}>
              <span className="kpi-icon"><Icon name="monitor" size={18} /></span>
              <span className="service-text">
                <span className="service-name"><bdi>{c.name}</bdi>{" "}
                  <span className={`pill ${c.online ? "pill-ok" : "pill-off"}`}>{t(c.busy ? "pc.busy" : c.online ? "pc.online" : "pc.offline")}</span></span>
                <span className="help">
                  {c.info.system && <><bdi>{c.info.system}</bdi>. </>}
                  {c.info.memory_mb > 0 && <>{fill(t("pc.memory"), { free: gb(c.info.memory_free_mb), all: gb(c.info.memory_mb), n: formatNumber(c.info.cpus, lang) })} </>}
                  {c.info.modes.includes("local") ? <>{t("pc.model")} <bdi>{c.info.model}</bdi>. </> : c.info.modes.length > 0 && <>{t("pc.noModel")} </>}
                  {!c.online && c.last_seen_at && fill(t("pc.seen"), { at: formatTime(c.last_seen_at, lang) })}
                </span>
                {c.info.allow.length > 0 && <span className="help">{t("pc.open")} <bdi dir="ltr">{c.info.allow.join(", ")}</bdi></span>}
                {asking === c.id && (
                  <span className="toolbar" role="group" aria-label={fill(t("pc.removeSure"), { name: c.name })}>
                    <span>{fill(t("pc.removeSure"), { name: c.name })}</span>
                    <button type="button" className="button danger small" onClick={() => act(async () => { await api.removeComputer(c.id); setAsking(null); await load(); })}>{t("pc.remove")}</button>
                    <button type="button" className="button secondary small" onClick={() => setAsking(null)}>{t("pc.keep")}</button>
                  </span>
                )}
              </span>
              {admin && asking !== c.id && (
                <button type="button" className="icon-button" onClick={() => setAsking(c.id)} aria-label={fill(t("pc.removeName"), { name: c.name })}><Icon name="close" size={18} /></button>
              )}
            </li>
          ))}
        </ul>
      )}
      {error && <p className="alert" role="alert">{error}</p>}
      {code && (
        <div className="notice" role="status" data-testid="pair-code">
          <p>{t("pc.how")}</p>
          <pre dir="ltr" tabIndex={0}><code>{`ironeye-runner pair ${window.location.origin}\nironeye-runner run`}</code></pre>
          <p>{t("pc.code")} <b dir="ltr" className="pair-code">{code.code}</b></p>
          <p className="help">{t("pc.codeNote")}</p>
        </div>
      )}
      {admin ? (
        <button type="button" className="button secondary" data-testid="add-computer"
          onClick={() => act(async () => { setBefore(known); setCode(await api.pairCode()); })}>{t(code ? "pc.newCode" : "pc.add")}</button>
      ) : <p className="help">{t("adminOnly")}</p>}
    </section>
  );
}
