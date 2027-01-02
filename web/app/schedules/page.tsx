"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type Schedule } from "@/lib/api";
import { OnlyWhileOpen } from "@/components/OnlyWhileOpen";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { formatTime } from "../ui";

const EVERY = ["every 1h", "every 6h", "every 12h", "every 24h", "every 7d"];

export default function SchedulesPage() {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const canEdit = me?.org.role === "owner" || me?.org.role === "admin";
  const [schedules, setSchedules] = useState<Schedule[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setSchedules((await api.schedules()).schedules);
    } catch {
      setError(t("apiDown"));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function change(work: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await work();
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
    } finally {
      setBusy(false);
    }
  }

  function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    change(async () => {
      await api.createSchedule({
        domain: String(f.get("domain")).trim(), cron_expr: String(f.get("interval")), authorization_confirmed: f.get("ok") === "on",
      });
      form.reset();
    });
  }

  return (
    <div className="stack">
      <OnlyWhileOpen />
      {error && <p className="alert" role="alert">{error}</p>}
      {canEdit && (
        <form className="card stack" onSubmit={add}>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="s-domain">{t("schedules.domain")}</label>
              <input id="s-domain" name="domain" required dir="ltr" placeholder="https://example.com/" />
            </div>
            <div className="field">
              <label htmlFor="s-every">{t("schedules.interval")}</label>
              <select id="s-every" name="interval" defaultValue="every 24h">
                {EVERY.map((v) => <option key={v} value={v}>{t(`schedules.${v}`)}</option>)}
              </select>
            </div>
          </div>
          <label className="check"><input type="checkbox" name="ok" required /> <span>{t("schedules.authorize")}</span></label>
          <p className="help">{t("schedules.note")} <Link href="/domains">{t("domains")}</Link></p>
          <div><button type="submit" className="button" disabled={busy}>{t("schedules.add")}</button></div>
        </form>
      )}
      <section className="card">
        {!schedules ? <p className="muted">{t("loading")}</p> : schedules.length === 0 ? <p className="empty">{t("schedules.empty")}</p> : (
          <ul className="runlist" data-testid="schedules">
            {schedules.map((s) => (
              <li key={s.id}>
                <b className="mono" dir="ltr">{s.domain}</b>
                <span className="runlist-meta">
                  <span>{t(`schedules.${s.cron_expr}`)}</span>
                  <span>{t("schedules.nextRun")}: {formatTime(s.next_run, lang)}</span>
                  {s.last_run_id && <Link href={`/runs/${s.last_run_id}`}>{t("schedules.last")}</Link>}
                  {canEdit && (
                    <button type="button" className="button danger small" disabled={busy}
                      onClick={() => { if (confirm(t("schedules.confirmDelete"))) change(() => api.deleteSchedule(s.id)); }}>
                      {t("schedules.delete")}
                    </button>
                  )}
                </span>
                {s.last_error && <p className="warn-text">{t("schedules.refused")} <span dir="auto">{s.last_error}</span></p>}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
