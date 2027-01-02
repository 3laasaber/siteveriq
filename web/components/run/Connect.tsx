"use client";

import { useState, type FormEvent } from "react";
import { ApiError, api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";

type Kind = "number" | "text" | "time" | "device" | "list" | "check";
type Spec = { one: Record<string, Kind>; rows?: { key: string; max: number; start: number; fields: Record<string, Kind> }; must: string[]; now?: boolean };

/** What can be connected by hand. The server checks every value again and takes nothing else (backend/siteveriq/sources.py). */
const SPECS: Record<string, { kind: string } & Spec> = {
  api: { kind: "api", one: {}, must: ["path"], rows: { key: "endpoints", max: 20, start: 1, fields: { path: "text", status: "number", fields: "list", max_ms: "number" } } },
  database: { kind: "database", now: true, must: [], one: { connections_used: "number", connections_max: "number", cache_hit_percent: "number", slow_queries_per_hour: "number", replication_lag_s: "number", disk_percent: "number", last_backup_at: "time" } },
  infrastructure: { kind: "infrastructure", now: true, must: ["period_hours", "samples"], one: { period_hours: "number", samples: "number", cpu_percent: "number", memory_percent: "number", disk_percent: "number", uptime_percent: "number", restarts: "number" } },
  conversion: { kind: "funnel", must: ["from_at", "at", "name", "visitors", "consent"], one: { from_at: "time", at: "time", device: "device", consent: "check" }, rows: { key: "steps", max: 10, start: 2, fields: { name: "text", visitors: "number" } } },
  competitors: { kind: "competitors", must: ["url", "device", "loads", "at"], one: {}, rows: { key: "observations", max: 5, start: 1, fields: { url: "text", device: "device", loads: "number", at: "time", lcp_ms: "number", cls: "number", page_kb: "number" } } },
};
export const connectable = (area: string) => area in SPECS;

function read(form: FormData, fields: Record<string, Kind>, suffix = ""): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [name, kind] of Object.entries(fields)) {
    const raw = String(form.get(name + suffix) ?? "").trim();
    if (!raw) continue;
    out[name] = kind === "number" ? Number(raw) : kind === "time" ? new Date(raw).getTime() / 1000 : kind === "check" ? true
      : kind === "list" ? raw.split(/[,،]/).map((x) => x.trim()).filter(Boolean) : raw;
  }
  return out;
}

/** A form for the totals of one area. They are used from the next scan on, so that a finished report never changes. */
export function Connect({ area, host, connected }: { area: string; host: string; connected: boolean }) {
  const { t } = usePrefs();
  const { me } = useSession();
  const spec = SPECS[area];
  const [lines, setLines] = useState(spec.rows?.start ?? 0);
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  if (!me) return null;
  if (me.org.role !== "owner" && me.org.role !== "admin") return <p className="help">{t("src.admin")}</p>;

  async function act(what: () => Promise<unknown>, done: string) {
    setBusy(true);
    try {
      await what();
      setSaid({ ok: true, text: done });
    } catch (e) {
      setSaid({ ok: false, text: `${t("src.bad")} ${e instanceof ApiError ? e.message : t("apiDown")}` });
    } finally {
      setBusy(false);
    }
  }
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const body: Record<string, unknown> = { ...(spec.now && { at: Date.now() / 1000 }), ...read(form, spec.one) };
    if (spec.rows) body[spec.rows.key] = Array.from({ length: lines }, (_, i) => read(form, spec.rows!.fields, `.${i}`));
    void act(() => api.connectSource(host, spec.kind, body), t("src.saved"));
  }
  const input = (name: string, kind: Kind, suffix = "") => {
    const id = `src-${area}-${name}${suffix}`;
    const must = spec.must.includes(name);
    if (kind === "check") return <label className="check" key={id}><input type="checkbox" name={name + suffix} required={must} /> {t(`src.${name}`)}</label>;
    return (
      <div className="field" key={id}>
        <label htmlFor={id}>{t(`src.${name}`)}</label>
        {kind === "device" ? (
          <select id={id} name={name + suffix}>
            {(area === "conversion" ? ["all", "phone", "desktop"] : ["desktop", "phone"]).map((d) => <option key={d} value={d}>{t(`src.device.${d}`)}</option>)}
          </select>
        ) : (
          <input id={id} name={name + suffix} required={must} dir={kind === "text" && name === "name" ? "auto" : "ltr"} min={kind === "number" ? 0 : undefined} step={kind === "number" ? "any" : undefined}
            type={kind === "number" ? "number" : kind === "time" ? "datetime-local" : "text"} defaultValue={name === "status" ? "200" : undefined} />
        )}
      </div>
    );
  };

  return (
    <details className="connect" data-testid={`connect-${area}`}>
      <summary>{t("src.open")}</summary>
      <form onSubmit={save}>
        <p className="help">{t("src.note")}</p>
        <div className="connect-fields">{Object.entries(spec.one).map(([name, kind]) => input(name, kind))}</div>
        {spec.rows && Array.from({ length: lines }, (_, i) => (
          <div className="connect-fields connect-row" key={i}>{Object.entries(spec.rows!.fields).map(([name, kind]) => input(name, kind, `.${i}`))}</div>
        ))}
        <div className="toolbar">
          {spec.rows && lines < spec.rows.max && <button type="button" className="button secondary small" onClick={() => setLines(lines + 1)}>{t("src.add")}</button>}
          <button className="button small" disabled={busy}>{t("src.save")}</button>
          {connected && <button type="button" className="button secondary small" disabled={busy} onClick={() => act(() => api.disconnectSource(host, spec.kind), t("src.removed"))}>{t("src.remove")}</button>}
        </div>
        <p role="status" className={said && !said.ok ? "bad" : "good"}>{said?.text}</p>
      </form>
    </details>
  );
}
