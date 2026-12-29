"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type EdgeChange, type EdgeView } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { Icon } from "@/components/Icon";
import { formatTime } from "@/app/ui";

/** Protections applied on the customer's Cloudflare zone: chosen, approved, checked from outside and reversible. */
export function AutoDefense({ host, canEdit }: { host: string; canEdit: boolean }) {
  const { t, lang } = usePrefs();
  const [v, setV] = useState<EdgeView | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [approved, setApproved] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const say = useCallback(
    (e: unknown) => {
      if (!(e instanceof ApiError)) return t("apiDown");
      const text = e.code && t(`def.err.${e.code}`);
      return text && !text.startsWith("def.") ? text : e.message;
    },
    [t],
  );
  useEffect(() => {
    let on = true;
    api.edge(host).then((r) => on && setV(r), (e) => on && setError(say(e)));
    return () => {
      on = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [host]);

  async function run(what: string, fn: () => Promise<EdgeView>) {
    setBusy(what);
    setError("");
    try {
      setV(await fn());
      setPicked([]);
      setApproved(false);
    } catch (e) {
      setError(say(e));
    } finally {
      setBusy("");
    }
  }

  function connect(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const token = String(new FormData(form).get("token")).trim();
    form.reset(); // the token does not stay in the page
    run("connect", () => api.edgeConnect(host, token));
  }

  return (
    <section className="card" aria-labelledby="def-title" data-testid="auto-defense">
      <h2 id="def-title">{t("def.title")}</h2>
      <p className="help">{t("def.lead")}</p>
      {error && <p className="alert" role="alert" data-testid="def-error">{error}</p>}
      {!v ? (
        !error && <p className="muted">{t("loading")}</p>
      ) : (
        <>
          {canEdit && (v.connected ? (
            <p className="def-link" data-testid="def-connected">
              <Icon name="shield" size={18} />
              <span>{t("def.connected")} <bdi className="mono">{v.zone}</bdi> · {t("def.until")} {formatTime(v.until!, lang)}</span>
              <button type="button" className="button secondary small" disabled={!!busy} onClick={() => run("off", () => api.edgeDisconnect(host))}>{t("def.disconnect")}</button>
            </p>
          ) : (
            <form className="inline-form mon-add" onSubmit={connect}>
              <div className="field">
                <label htmlFor="def-token">{t("def.token")}</label>
                <input id="def-token" name="token" type="password" dir="ltr" autoComplete="off" required minLength={20} maxLength={200} aria-describedby="def-token-help" />
              </div>
              <button className="button" disabled={!!busy}>{t("def.connect")}</button>
              <p id="def-token-help" className="help def-wide">{t("def.tokenHelp")} <a href="https://dash.cloudflare.com/profile/api-tokens" target="_blank" rel="noreferrer">{t("def.open")}</a></p>
            </form>
          ))}
          <fieldset className="def-list" disabled={!canEdit || !v.connected || !!busy}>
            <legend>{t("def.choose")}</legend>
            {v.measures.map((m) => (
              <label key={m.key} className="def-item" data-testid="def-measure" data-key={m.key} data-state={m.state}>
                <input type="checkbox" checked={picked.includes(m.key)} disabled={m.state !== "possible"}
                  onChange={(e) => {
                    setPicked(e.target.checked ? [...picked, m.key] : picked.filter((k) => k !== m.key));
                    setApproved(false);
                  }} />
                <span className="def-text">
                  <strong>{t(`def.m.${m.key}`)}</strong>
                  <code dir="ltr">{m.header || m.setting}: {m.now ?? m.value}</code>
                </span>
                <span className={`badge def-${m.state}`}>{t(`def.state.${m.state}`)}</span>
              </label>
            ))}
          </fieldset>
          {picked.length > 0 && (
            <div className="def-go">
              <label><input type="checkbox" checked={approved} onChange={(e) => setApproved(e.target.checked)} data-testid="def-approve" /> {t("def.approve")} <bdi className="mono">{host}</bdi></label>
              <button type="button" className="button" disabled={!approved || !!busy} data-testid="def-apply" onClick={() => run("apply", () => api.edgeApply(host, picked))}>
                {busy === "apply" ? t("def.applying") : t("def.apply")}
              </button>
            </div>
          )}
          <h3>{t("def.history")}</h3>
          {v.changes.length === 0 ? <p className="empty">{t("def.none")}</p> : (
            <ul className="rec-list">
              {v.changes.map((c) => (
                <Change key={c.id} c={c} onBack={canEdit && v.connected && (c.status === "active" || c.status === "failed") ? () => {
                  if (window.confirm(t("def.confirmRollback"))) run(c.id, () => api.edgeRollback(c.id));
                } : undefined} busy={busy} />
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

function Change({ c, onBack, busy }: { c: EdgeChange; onBack?: () => void; busy: string }) {
  const { t, lang } = usePrefs();
  const seen = (s: EdgeChange["before"] | null) =>
    s ? [`HTTP ${s.status ?? s.error ?? "—"}`, ...Object.entries(s.headers).map(([k, x]) => `${k}: ${x}`)].join("\n") : "—";
  return (
    <li className="rec" data-testid="def-change" data-status={c.status}>
      <div className="rec-head">
        <h4>{c.measures.map((k) => t(`def.m.${k}`)).join(" · ")}</h4>
        <span className={`badge def-${c.status}`}>{t(`def.status.${c.status}`)}</span>
      </div>
      <p className="help">{formatTime(c.created_at, lang)} · {t("def.by")} <bdi>{c.by_name}</bdi></p>
      {c.reason && <p className="help">{t("def.reason")}: <bdi>{c.reason === "interrupted" ? t("def.interrupted") : c.reason}</bdi></p>}
      <div className="def-compare">
        <div><span className="copy-label">{t("def.before")}</span><code dir="ltr">{seen(c.before)}</code></div>
        <div><span className="copy-label">{t("def.after")}</span><code dir="ltr">{seen(c.after)}</code></div>
      </div>
      {onBack && <button type="button" className="button secondary small" disabled={!!busy} data-testid="def-rollback" onClick={onBack}>{busy === c.id ? t("def.rollingBack") : t("def.rollback")}</button>}
    </li>
  );
}
