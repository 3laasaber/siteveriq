"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type MonitorSummary } from "@/lib/api";
import { OnlyWhileOpen } from "@/components/OnlyWhileOpen";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { Icon } from "@/components/Icon";
import { ServerWatch } from "@/components/ServerWatch";
import { formatNumber, formatTime } from "../ui";
import { MonitorBadge, intervalLabel } from "./shared";

export default function MonitoringPage() {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const canEdit = me?.org.role === "owner" || me?.org.role === "admin";
  const [data, setData] = useState<Awaited<ReturnType<typeof api.monitors>> | null>(null);
  const [error, setError] = useState<{ message: string; code?: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.monitors());
    } catch {
      setError({ message: t("apiDown") });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const monitored = new Set(data?.monitors.map((m) => m.domain));
  const candidates = data?.verified_domains.filter((d) => !monitored.has(d)) ?? [];
  const full = !!data && data.used >= data.allowed;

  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api.addMonitor(String(f.get("domain")), Number(f.get("interval")));
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? { message: err.message, code: err.code } : { message: t("apiDown") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack enter">
      <OnlyWhileOpen />
      <p className="notice passive-note" data-testid="passive-note">
        <Icon name="shield" size={18} />
        <span>{t("mon.passive")}</span>
      </p>

      {data && (
        <section className="card" style={{ ["--i" as string]: 0 }} aria-labelledby="mon-quota">
          <div className="meter">
            <div className="meter-head">
              <h2 id="mon-quota" className="small-title">{t("mon.quota")}</h2>
              <span data-testid="monitor-quota">
                {formatNumber(data.used, lang)} / {formatNumber(data.allowed, lang)}
              </span>
            </div>
            <div className="meter-track" aria-hidden="true">
              <span style={{ inlineSize: `${data.allowed ? Math.min(100, (data.used / data.allowed) * 100) : 0}%` }} />
            </div>
          </div>
          {canEdit && full && (
            <p className="help">
              {t("mon.full")} <Link href="/billing">{t("mon.getMore")}</Link>
            </p>
          )}
          {canEdit && !full && candidates.length > 0 && (
            <form className="inline-form mon-add" onSubmit={add}>
              <div className="field">
                <label htmlFor="mon-domain">{t("mon.domain")}</label>
                <select id="mon-domain" name="domain" dir="ltr" data-testid="monitor-domain">
                  {candidates.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="mon-interval">{t("mon.every")}</label>
                <select id="mon-interval" name="interval" defaultValue={60} data-testid="monitor-interval">
                  {data.intervals.map((m) => (
                    <option key={m} value={m}>
                      {intervalLabel(m, t, lang)}
                    </option>
                  ))}
                </select>
              </div>
              <button type="submit" className="button" disabled={busy} data-testid="add-monitor">
                {busy ? t("mon.checking") : t("mon.start")}
              </button>
            </form>
          )}
          {canEdit && !full && candidates.length === 0 && data.monitors.length > 0 && (
            <p className="help">
              {t("mon.noCandidates")} <Link href="/domains">{t("domains")}</Link>
            </p>
          )}
          {!canEdit && <p className="help">{t("mon.readOnly")}</p>}
        </section>
      )}

      {error && (
        <p className="alert" role="alert" data-testid="monitor-error">
          {error.message}
          {error.code === "monitor_limit" && (
            <>
              {" "}
              <Link href="/billing">{t("mon.getMore")}</Link>
            </>
          )}
        </p>
      )}

      {data === null ? (
        <p className="muted">{t("loading")}</p>
      ) : data.monitors.length === 0 ? (
        <section className="empty-state" data-testid="no-monitors">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/owl/bell.webp" alt="" width={112} height={112} />
          <div>
            <h2>{t("mon.none")}</h2>
            <p>{t("mon.noneLead")}</p>
            {canEdit && candidates.length === 0 && <Link className="button" href="/domains">{t("mon.addDomain")}</Link>}
          </div>
        </section>
      ) : (
        <ul className="monitor-list" aria-label={t("monitoring")}>
          {data.monitors.map((m, i) => (
            <MonitorRow key={m.id} m={m} i={i + 1} />
          ))}
        </ul>
      )}
      <ServerWatch canEdit={canEdit} />
    </div>
  );
}

function MonitorRow({ m, i }: { m: MonitorSummary; i: number }) {
  const { t, lang } = usePrefs();
  return (
    <li className="card monitor-row" style={{ ["--i" as string]: i }} data-testid="monitor">
      <div className="monitor-main">
        <h2 className="mono" dir="ltr">
          <Link href={`/monitoring/${m.id}`} data-testid="monitor-link">
            {m.domain}
          </Link>
        </h2>
        <MonitorBadge status={m.status} />
      </div>
      <dl className="monitor-facts">
        <div>
          <dt>{t("mon.lastCheck")}</dt>
          <dd>{formatTime(m.last_check_at, lang)}</dd>
        </div>
        <div>
          <dt>{t("mon.response")}</dt>
          <dd>{m.response_ms === null ? "—" : `${formatNumber(m.response_ms, lang)} ${t("mon.ms")}`}</dd>
        </div>
        <div>
          <dt>{t("mon.openAlerts")}</dt>
          <dd data-testid="monitor-alert-count">{formatNumber(m.open_alerts, lang)}</dd>
        </div>
        <div>
          <dt>{t("mon.openRecs")}</dt>
          <dd>{formatNumber(m.open_recommendations, lang)}</dd>
        </div>
      </dl>
    </li>
  );
}
