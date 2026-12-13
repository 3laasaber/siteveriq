"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type AuditEvent } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";

const PAGE_SIZE = 50;

export default function AuditPage() {
  const { t, lang } = usePrefs();
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("");

  const load = useCallback(async (off: number, action?: string) => {
    try {
      const data = await api.auditLog({ limit: PAGE_SIZE, offset: off, action: action || undefined });
      if (off === 0) {
        setEvents(data.events);
      } else {
        setEvents((prev) => [...prev, ...data.events]);
      }
      setHasMore(data.count >= PAGE_SIZE);
    } catch {
      setError("Failed to load audit log");
    }
  }, []);

  useEffect(() => { load(0, filter); }, [load, filter]);

  function loadMore() {
    const next = offset + PAGE_SIZE;
    setOffset(next);
    load(next, filter);
  }

  function formatDate(ts: number) {
    return new Date(ts * 1000).toLocaleString(lang === "ar" ? "ar-EG" : "en-US", {
      dateStyle: "short", timeStyle: "medium",
    });
  }

  const actionLabels: Record<string, string> = {
    "scan.started": "Scan Started",
    "scan.completed": "Scan Completed",
    "user.login": "Login",
    "user.login_failed": "Login Failed",
    "domain.verified": "Domain Verified",
    "domain.removed": "Domain Removed",
    "settings.changed": "Settings Changed",
    "org.user_invited": "User Invited",
    "org.user_removed": "User Removed",
  };

  return (
    <div style={{ maxWidth: 1000, margin: "0 auto", padding: "2rem 1rem" }}>
      <h1 style={{ marginBottom: "1.5rem" }}>{t("audit")}</h1>

      {error && <p style={{ color: "var(--danger, #c0392b)", marginBottom: "1rem" }}>{error}</p>}

      <div style={{ marginBottom: "1rem" }}>
        <select value={filter} onChange={(e) => { setFilter(e.target.value); setOffset(0); }}
          style={{ padding: "0.5rem", borderRadius: 6, border: "1px solid var(--border, #ccc)" }}>
          <option value="">All actions</option>
          {Object.entries(actionLabels).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </select>
      </div>

      {events.length === 0 ? (
        <p style={{ color: "var(--muted, #888)" }}>{t("audit.empty")}</p>
      ) : (
        <>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.9rem" }}>
            <thead>
              <tr style={{ borderBottom: "2px solid var(--border, #eee)", textAlign: lang === "ar" ? "right" : "left" }}>
                <th style={{ padding: "0.5rem" }}>{t("audit.time")}</th>
                <th style={{ padding: "0.5rem" }}>{t("audit.action")}</th>
                <th style={{ padding: "0.5rem" }}>{t("audit.user")}</th>
                <th style={{ padding: "0.5rem" }}>{t("audit.resource")}</th>
                <th style={{ padding: "0.5rem" }}>{t("audit.detail")}</th>
              </tr>
            </thead>
            <tbody>
              {events.map((ev) => (
                <tr key={ev.id} style={{ borderBottom: "1px solid var(--border, #eee)" }}>
                  <td style={{ padding: "0.5rem", whiteSpace: "nowrap" }}>{formatDate(ev.created_at)}</td>
                  <td style={{ padding: "0.5rem" }}>
                    <span style={{ padding: "2px 6px", borderRadius: 4, background: "var(--bg-muted, #f0f0f0)", fontSize: "0.8rem" }}>
                      {actionLabels[ev.action] || ev.action}
                    </span>
                  </td>
                  <td style={{ padding: "0.5rem" }}>{ev.user_id || "—"}</td>
                  <td style={{ padding: "0.5rem" }}>{ev.resource_type ? `${ev.resource_type}/${ev.resource_id || ""}` : "—"}</td>
                  <td style={{ padding: "0.5rem", color: "var(--muted, #666)" }}>{ev.detail || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {hasMore && (
            <div style={{ textAlign: "center", marginTop: "1rem" }}>
              <button onClick={loadMore}
                style={{ padding: "0.5rem 2rem", borderRadius: 6, background: "var(--accent, #27ae60)", color: "#fff", border: "none", cursor: "pointer" }}>
                {t("audit.loadMore")}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
