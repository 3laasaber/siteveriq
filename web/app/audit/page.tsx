"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type AuditEvent } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { formatTime } from "../ui";

const PAGE_SIZE = 50;
/** Only the events that the server really records. */
const ACTIONS = ["scan.started", "scan.completed", "scan.deleted", "schedule.created", "schedule.deleted", "user.login", "user.login_failed", "domain.verified", "domain.verification_failed", "settings.changed"];
/** Parts of the stored detail that are words rather than addresses. */
const WORDS = ["manual", "scheduled", "authorization confirmed", "deleted", "status=completed", "status=failed", "status=cancelled"];

export default function AuditPage() {
  const { t, lang } = usePrefs();
  const [events, setEvents] = useState<AuditEvent[] | null>(null);
  const [more, setMore] = useState(false);
  const [error, setError] = useState(false);
  const [filter, setFilter] = useState("");

  const load = useCallback(async (offset: number) => {
    try {
      const d = await api.auditLog({ limit: PAGE_SIZE, offset, action: filter || undefined });
      setEvents((old) => (offset ? [...(old ?? []), ...d.events] : d.events));
      setMore(d.count >= PAGE_SIZE);
      setError(false);
    } catch {
      setError(true);
    }
  }, [filter]);
  useEffect(() => {
    load(0);
  }, [load]);

  return (
    <div className="stack">
      {error && <p className="alert" role="alert">{t("apiDown")}</p>}
      <div className="field">
        <label htmlFor="a-filter">{t("audit.action")}</label>
        <select id="a-filter" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">{t("audit.all")}</option>
          {ACTIONS.map((a) => <option key={a} value={a}>{t(`act.${a}`)}</option>)}
        </select>
      </div>
      <section className="card">
        {!events ? <p className="muted">{t("loading")}</p> : events.length === 0 ? <p className="empty">{t("audit.empty")}</p> : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("audit")}>
            <table className="checks-table" data-testid="audit">
              <thead><tr><th>{t("audit.time")}</th><th>{t("audit.action")}</th><th>{t("audit.detail")}</th></tr></thead>
              <tbody>
                {events.map((e) => (
                  <tr key={e.id}>
                    <td>{formatTime(e.ts, lang)}</td>
                    <td>{ACTIONS.includes(e.action) ? t(`act.${e.action}`) : e.action}</td>
                    <td>{e.detail ? e.detail.split("; ").map((part, i) => (
                      <span key={i}>{i > 0 && " · "}<bdi>{WORDS.includes(part) ? t(`det.${part}`) : part}</bdi></span>
                    )) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {more && <button type="button" className="button secondary" onClick={() => load(events?.length ?? 0)}>{t("audit.loadMore")}</button>}
      </section>
    </div>
  );
}
