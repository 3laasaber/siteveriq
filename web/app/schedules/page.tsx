"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type Schedule } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";

export default function SchedulesPage() {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const canEdit = me?.org.role === "owner" || me?.org.role === "admin";
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api.schedules();
      setSchedules(data.schedules);
    } catch {
      setError(t("apiDown" as any));
    }
  }, [t]);

  useEffect(() => { load(); }, [load]);

  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const domain = (f.get("domain") as string || "").trim();
    const interval = (f.get("interval") as string || "every 24h").trim();
    if (!domain) return;
    setBusy(true);
    setError("");
    try {
      await api.createSchedule({ domain, cron_expr: interval });
      e.currentTarget.reset();
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed");
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    if (!confirm(t("schedules.confirmDelete"))) return;
    try {
      await api.deleteSchedule(id);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed");
    }
  }

  function formatDate(ts: number) {
    return new Date(ts * 1000).toLocaleString(lang === "ar" ? "ar-EG" : "en-US", {
      dateStyle: "medium", timeStyle: "short",
    });
  }

  return (
    <div style={{ maxWidth: 800, margin: "0 auto", padding: "2rem 1rem" }}>
      <h1 style={{ marginBottom: "1.5rem" }}>{t("schedules")}</h1>

      {error && <p style={{ color: "var(--danger, #c0392b)", marginBottom: "1rem" }}>{error}</p>}

      {canEdit && (
        <form onSubmit={add} style={{ display: "flex", gap: "0.5rem", marginBottom: "2rem", flexWrap: "wrap" }}>
          <input name="domain" placeholder={t("schedules.domain")} required
            style={{ flex: 2, minWidth: 200, padding: "0.5rem", borderRadius: 6, border: "1px solid var(--border, #ccc)" }} />
          <select name="interval" defaultValue="every 24h"
            style={{ flex: 1, minWidth: 120, padding: "0.5rem", borderRadius: 6, border: "1px solid var(--border, #ccc)" }}>
            <option value="every 1h">Every hour</option>
            <option value="every 6h">Every 6 hours</option>
            <option value="every 12h">Every 12 hours</option>
            <option value="every 24h">Daily</option>
            <option value="every 7d">Weekly</option>
          </select>
          <button type="submit" disabled={busy}
            style={{ padding: "0.5rem 1rem", borderRadius: 6, background: "var(--accent, #27ae60)", color: "#fff", border: "none", cursor: "pointer" }}>
            {t("schedules.add")}
          </button>
        </form>
      )}

      {schedules.length === 0 ? (
        <p style={{ color: "var(--muted, #888)" }}>{t("schedules.empty")}</p>
      ) : (
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr style={{ borderBottom: "2px solid var(--border, #eee)", textAlign: lang === "ar" ? "right" : "left" }}>
              <th style={{ padding: "0.5rem" }}>{t("schedules.domain")}</th>
              <th style={{ padding: "0.5rem" }}>{t("schedules.interval")}</th>
              <th style={{ padding: "0.5rem" }}>{t("schedules.nextRun")}</th>
              {canEdit && <th style={{ padding: "0.5rem" }}></th>}
            </tr>
          </thead>
          <tbody>
            {schedules.map((s) => (
              <tr key={s.id} style={{ borderBottom: "1px solid var(--border, #eee)" }}>
                <td style={{ padding: "0.5rem" }}>{s.domain}</td>
                <td style={{ padding: "0.5rem" }}>{s.cron_expr}</td>
                <td style={{ padding: "0.5rem" }}>{formatDate(s.next_run)}</td>
                {canEdit && (
                  <td style={{ padding: "0.5rem" }}>
                    <button onClick={() => remove(s.id)}
                      style={{ color: "var(--danger, #c0392b)", background: "none", border: "none", cursor: "pointer", textDecoration: "underline" }}>
                      {t("schedules.delete")}
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
