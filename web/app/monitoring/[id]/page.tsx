"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ApiError, api, type MonitorAlert, type MonitorDetail, type RecAction, type Recommendation } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { AutoDefense } from "@/components/AutoDefense";
import { Icon } from "@/components/Icon";
import { formatNumber, formatTime } from "../../ui";
import { MonitorBadge, intervalLabel } from "../shared";

const ACTION_ORDER: RecAction[] = ["approve", "dismiss", "reopen", "rollback"];

function Sev({ s }: { s: string }) {
  const { t } = usePrefs();
  return <span className={`badge msev-${s}`}>{t(`mon.sev.${s}`)}</span>;
}

function daysUntil(epoch: number): number {
  return Math.floor((epoch - Date.now() / 1000) / 86400);
}

function alertDetail(a: MonitorAlert, t: (k: string) => string, lang: string): string {
  const p = a.params as Record<string, unknown>;
  if (a.key === "down") return p.status ? `HTTP ${p.status}` : String(p.error ?? "");
  if (a.key === "tls_expiry") return `${formatNumber(p.days as number, lang)} ${t("mon.days")}`;
  if (a.key === "slow") return `${formatNumber(p.ms as number, lang)} ${t("mon.ms")}`;
  if (a.key === "tls_error") return String(p.detail ?? "");
  if (a.key === "dns_drift") {
    const changed = (p.changed ?? {}) as Record<string, { was: string[]; now: string[] }>;
    return Object.entries(changed)
      .map(([k, v]) => `${k.toUpperCase()}: ${v.was.join(", ") || "—"} → ${v.now.join(", ") || "—"}`)
      .join(" · ");
  }
  return "";
}

type TimelineEvent = {
  type: string;
  at: number;
  key?: string;
  severity?: string;
  status?: string;
  by?: string;
  note?: string;
  trigger?: string;
  response_ms?: number;
  http_status?: number;
  params?: Record<string, unknown>;
};

export default function MonitorPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const canEdit = me?.org.role === "owner" || me?.org.role === "admin";
  const [d, setD] = useState<MonitorDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [intervals, setIntervals] = useState<number[]>([15, 30, 60, 360, 1440]);
  const [timeline, setTimeline] = useState<TimelineEvent[] | null>(null);
  const [showTimeline, setShowTimeline] = useState(false);

  const load = useCallback(async () => {
    try {
      setD(await api.monitor(id));
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError && e.status === 404 ? t("notFound") : t("apiDown"));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  useEffect(() => {
    load();
    api.monitors().then((r) => setIntervals(r.intervals), () => undefined);
  }, [load]);

  useEffect(() => {
    if (showTimeline && !timeline) {
      api.monitorTimeline(id)
        .then((r) => setTimeline(r?.events ?? []))
        .catch(() => setTimeline([]));
    }
  }, [showTimeline, timeline, id]);

  async function run(label: string, fn: () => Promise<MonitorDetail | void>) {
    setBusy(label);
    setError(null);
    try {
      const r = await fn();
      if (r) setD(r);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("apiDown"));
    } finally {
      setBusy(null);
    }
  }

  if (!d) {
    return error ? (
      <p className="alert" role="alert">
        {error} <Link href="/monitoring">{t("monitoring")}</Link>
      </p>
    ) : (
      <p className="muted">{t("loading")}</p>
    );
  }

  const m = d.monitor;
  const open = d.alerts.filter((a) => a.resolved_at === null);
  const history = d.alerts.filter((a) => a.resolved_at !== null).slice(0, 10);
  const tls = d.latest?.http.tls;
  const maxMs = Math.max(1, ...d.checks.map((c) => c.response_ms ?? 0));

  return (
    <div className="stack enter">
      <p className="back-link">
        <Link href="/monitoring">← {t("monitoring")}</Link>
      </p>

      <section className="card mon-head" style={{ ["--i" as string]: 0 }} aria-labelledby="mon-domain">
        <div className="monitor-main">
          <h2 id="mon-domain" className="mono" dir="ltr">
            {m.domain}
          </h2>
          <MonitorBadge status={m.status} />
        </div>
        <dl className="monitor-facts">
          <div>
            <dt>{t("mon.httpStatus")}</dt>
            <dd data-testid="mon-http">{m.http_status ?? "—"}</dd>
          </div>
          <div>
            <dt>{t("mon.response")}</dt>
            <dd>{m.response_ms === null ? "—" : `${formatNumber(m.response_ms, lang)} ${t("mon.ms")}`}</dd>
          </div>
          <div>
            <dt>{t("mon.certificate")}</dt>
            <dd>
              {tls?.not_after
                ? `${formatTime(tls.not_after, lang)} (${formatNumber(daysUntil(tls.not_after), lang)} ${t("mon.days")})`
                : tls?.error
                  ? t("mon.certInvalid")
                  : t("mon.noTls")}
            </dd>
          </div>
          <div>
            <dt>{t("mon.lastCheck")}</dt>
            <dd>{formatTime(m.last_check_at, lang)}</dd>
          </div>
          <div>
            <dt>{t("mon.nextCheck")}</dt>
            <dd>{m.enabled ? formatTime(m.next_check_at, lang) : "—"}</dd>
          </div>
        </dl>
        {canEdit && (
          <div className="toolbar mon-controls">
            <button type="button" className="button" disabled={!!busy || !m.enabled}
              onClick={() => run("check", () => api.checkMonitor(m.id))} data-testid="check-now">
              <Icon name="play" size={16} />
              {busy === "check" ? t("mon.checking") : t("mon.checkNow")}
            </button>
            <button type="button" className="button secondary" disabled={!!busy}
              onClick={() => run("pause", () => api.updateMonitor(m.id, { enabled: !m.enabled }))} data-testid="pause">
              {m.enabled ? t("mon.pause") : t("mon.resume")}
            </button>
            <label className="inline-select">
              <span>{t("mon.every")}</span>
              <select value={m.interval_min} disabled={!!busy}
                onChange={(e) => run("interval", () => api.updateMonitor(m.id, { interval_min: Number(e.target.value) }))}>
                {intervals.map((v) => (
                  <option key={v} value={v}>
                    {intervalLabel(v, t, lang)}
                  </option>
                ))}
              </select>
            </label>
            <button type="button" className="button danger" disabled={!!busy} data-testid="delete-monitor"
              onClick={() => {
                if (!window.confirm(t("mon.confirmDelete"))) return;
                run("delete", async () => {
                  await api.deleteMonitor(m.id);
                  router.push("/monitoring");
                });
              }}>
              {t("remove")}
            </button>
          </div>
        )}
      </section>

      {error && (
        <p className="alert" role="alert" data-testid="monitor-error">
          {error}
        </p>
      )}

      <section className="card" style={{ ["--i" as string]: 1 }} aria-labelledby="alerts-title">
        <h2 id="alerts-title">{t("mon.alerts")}</h2>
        {open.length === 0 ? (
          <p className="empty" data-testid="no-alerts">{t("mon.noAlerts")}</p>
        ) : (
          <ul className="alert-list">
            {open.map((a) => (
              <li key={a.id} className={`mon-alert msev-border-${a.severity}`} data-testid="open-alert" data-key={a.key}>
                <div className="mon-alert-head">
                  <Sev s={a.severity} />
                  <strong>{t(`mon.alert.${a.key}`)}</strong>
                </div>
                <p className="help" dir="auto">{alertDetail(a, t, lang)}</p>
                <p className="help">
                  {t("mon.since")} {formatTime(a.opened_at, lang)}
                </p>
                {a.key === "dns_drift" && canEdit && (
                  <button type="button" className="button secondary small" disabled={!!busy}
                    onClick={() => run("baseline", () => api.acceptBaseline(m.id))} data-testid="accept-baseline">
                    {t("mon.acceptDns")}
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        {history.length > 0 && (
          <details className="mon-history">
            <summary>{t("mon.resolvedAlerts")}</summary>
            <ul>
              {history.map((a) => (
                <li key={a.id}>
                  {t(`mon.alert.${a.key}`)} — {formatTime(a.opened_at, lang)} → {formatTime(a.resolved_at, lang)}
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>

      <section className="card" style={{ ["--i" as string]: 2 }} aria-labelledby="recs-title">
        <h2 id="recs-title">{t("mon.recs")}</h2>
        <p className="help">{t("mon.shadow")}</p>
        {d.recommendations.length === 0 ? (
          <p className="empty">{t("mon.noRecs")}</p>
        ) : (
          <ul className="rec-list">
            {d.recommendations.map((r) => (
              <RecCard key={r.id} r={r} allowed={d.actions} canEdit={canEdit} busy={busy}
                onAct={(action, note) => run(`${r.id}:${action}`, () => api.recAction(r.id, action, note))} />
            ))}
          </ul>
        )}
      </section>

      <AutoDefense host={m.domain} canEdit={canEdit} />

      <section className="card" style={{ ["--i" as string]: 3 }} aria-labelledby="checks-title">
        <h2 id="checks-title">{t("mon.checks")}</h2>
        {d.checks.length > 1 && (
          <div className="spark" aria-hidden="true">
            {[...d.checks].reverse().map((c, i) => (
              <span key={i} className={`spark-bar mon-${c.status}`}
                style={{ blockSize: `${Math.max(6, ((c.response_ms ?? 0) / maxMs) * 100)}%` }} />
            ))}
          </div>
        )}
        <div className="table-wrap">
          <table className="checks-table">
            <thead>
              <tr>
                <th scope="col">{t("mon.time")}</th>
                <th scope="col">{t("mon.state")}</th>
                <th scope="col">HTTP</th>
                <th scope="col">{t("mon.response")}</th>
                <th scope="col">{t("mon.trigger")}</th>
              </tr>
            </thead>
            <tbody>
              {d.checks.slice(0, 20).map((c, i) => (
                <tr key={i} data-testid="check-row" data-status={c.status}>
                  <td>{formatTime(c.at, lang)}</td>
                  <td>{t(`mon.status.${c.status}`)}</td>
                  <td>{c.http_status ?? "—"}</td>
                  <td>{c.response_ms === null ? "—" : `${formatNumber(c.response_ms, lang)} ${t("mon.ms")}`}</td>
                  <td>{t(`mon.trigger.${c.trigger}`)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card" style={{ ["--i" as string]: 4 }} aria-labelledby="timeline-title">
        <h2 id="timeline-title">
          <button type="button" className="button secondary" style={{ marginInlineStart: "0.5rem", fontSize: "0.8rem" }}
            onClick={() => setShowTimeline(!showTimeline)}>
            {showTimeline ? "▼" : "▶"} {t("incidentTimeline")}
          </button>
        </h2>
        {showTimeline && (
          timeline === null ? <p className="muted">Loading…</p> : timeline.length === 0 ? (
            <p className="empty">{t("timelineEmpty")}</p>
          ) : (
            <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
              {timeline.slice(0, 30).map((e, i) => (
                <li key={i} style={{
                  padding: "0.4rem 0",
                  borderBottom: "1px solid var(--border)",
                  fontSize: "0.85rem",
                  display: "flex",
                  gap: "0.5rem",
                  alignItems: "baseline",
                }}>
                  <span style={{ opacity: 0.6, minWidth: 100 }}>{e.at ? formatTime(e.at, lang) : "—"}</span>
                  <span style={{
                    padding: "1px 6px",
                    borderRadius: 4,
                    fontSize: "0.75rem",
                    background: e.type === "alert_opened" ? "#ef444420" : e.type === "alert_resolved" ? "#22c55e20" : "#f59e0b20",
                    color: e.type === "alert_opened" ? "#ef4444" : e.type === "alert_resolved" ? "#22c55e" : "#f59e0b",
                  }}>
                    {e.type.replace(/_/g, " ")}
                  </span>
                  <span>{e.key ?? ""}</span>
                  {e.severity && <Sev s={e.severity} />}
                  {e.by && <span style={{ opacity: 0.6 }}>by {e.by}</span>}
                  {e.note && <span style={{ fontStyle: "italic", opacity: 0.7 }}>"{e.note}"</span>}
                </li>
              ))}
            </ul>
          )
        )}
      </section>

      {d.latest && (
        <section className="card" style={{ ["--i" as string]: 5 }} aria-labelledby="obs-title">
          <h2 id="obs-title">{t("mon.observed")}</h2>
          <p className="help">
            {t("mon.observedHelp")} <span dir="ltr" className="mono">GET {d.latest.http.url}</span>
          </p>
          <details>
            <summary>{t("mon.headers")}</summary>
            <dl className="kv" dir="ltr">
              {Object.entries(d.latest.http.headers).map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          </details>
          {d.latest.dns && (
            <details>
              <summary>{t("mon.dns")}</summary>
              <dl className="kv" dir="ltr">
                {Object.entries(d.latest.dns).map(([k, v]) => (
                  <div key={k}>
                    <dt>{k.toUpperCase()}</dt>
                    <dd>{v.length ? v.join(", ") : "—"}</dd>
                  </div>
                ))}
              </dl>
            </details>
          )}
        </section>
      )}
    </div>
  );
}

function RecCard({ r, allowed, canEdit, busy, onAct }: {
  r: Recommendation; allowed: Record<string, string[]>; canEdit: boolean; busy: string | null;
  onAct: (a: RecAction, note: string) => void;
}) {
  const { t, lang } = usePrefs();
  const [note, setNote] = useState("");
  const actions = ACTION_ORDER.filter((a) => allowed[a]?.includes(r.status));
  const noteId = `note-${r.id}`;
  return (
    <li className="rec" data-testid="rec" data-key={r.key} data-status={r.status}>
      <div className="rec-head">
        <h3>{t(`mon.rec.${r.key}`)}</h3>
        <span className={`badge rec-${r.status}`} data-testid="rec-status">
          {t(`mon.recStatus.${r.status}`)}
        </span>
      </div>
      <p className="help">{t(`mon.recWhy.${r.key}`)}</p>
      <div className="rec-snippets">
        <div>
          <span className="copy-label">{t("mon.change")}</span>
          <code dir="ltr">{r.proposal.change}</code>
        </div>
        <div>
          <span className="copy-label">{t("mon.rollback")}</span>
          <code dir="ltr">{r.proposal.rollback}</code>
        </div>
      </div>
      {canEdit && actions.length > 0 && (
        <div className="rec-actions">
          <label htmlFor={noteId} className="visually-hidden">
            {t("mon.note")}
          </label>
          <input id={noteId} type="text" maxLength={500} placeholder={t("mon.note")} value={note}
            onChange={(e) => setNote(e.target.value)} />
          {actions.map((a) => (
            <button key={a} type="button" className={`button small ${a === "approve" ? "" : "secondary"}`}
              disabled={!!busy} data-testid={`rec-${a}`}
              onClick={() => {
                onAct(a, note);
                setNote("");
              }}>
              {t(`mon.act.${a}`)}
            </button>
          ))}
        </div>
      )}
      <details className="rec-log">
        <summary>{t("mon.record")}</summary>
        <ol>
          {r.events.map((e, i) => (
            <li key={i} data-testid="rec-event">
              <span>{formatTime(e.at, lang)}</span> · <strong>{t(`mon.event.${e.action}`)}</strong> ·{" "}
              <span>{e.actor_name ?? "—"}</span>
              {e.note && <q dir="auto">{e.note}</q>}
            </li>
          ))}
        </ol>
      </details>
    </li>
  );
}
