"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type OnlineList, type OnlineSummary } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { formatNumber, formatTime } from "../ui";

const FIELDS = ["site", "scanned_at", "score", "checked", "measured", "high", "medium", "low"] as const;

/** The optional online list: off until somebody pastes a line from it, sees what would be sent and where, and agrees. */
export function Online() {
  const { t, lang } = usePrefs();
  const [s, setS] = useState<OnlineList | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [line, setLine] = useState("");
  const [server, setServer] = useState("");
  const [leaving, setLeaving] = useState(false);
  useEffect(() => { api.online().then(setS, () => setError(t("apiDown"))); }, [t]);

  async function act(what: () => Promise<OnlineList | void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const now = await what();
      if (now) setS(now);
    } catch (e) {
      const code = e instanceof ApiError ? e.code : "";
      const why = `onl.why.${code}`;
      setError(code && t(why) !== why ? t(why) : e instanceof Error ? e.message : t("apiDown"));
    } finally {
      setBusy(false);
    }
  }

  /** The ticked websites with their names. */
  const chosen = (form: HTMLFormElement) => {
    const f = new FormData(form);
    return Object.fromEntries(f.getAll("site").map((host) => [String(host), String(f.get(`name:${host}`))]));
  };
  if (!s) return error ? <p className="alert" role="alert">{error}</p> : null;

  const sites = (
    <fieldset className="onl-sites">
      <legend>{t("onl.sites")}</legend>
      {s.known.length ? s.known.map((host, i) => (
        <div key={host} className="onl-site">
          <label className="loc-ok"><input type="checkbox" name="site" value={host} defaultChecked={host in s.sites} /> <bdi dir="ltr">{host}</bdi></label>
          <label className="onl-name"><span>{t("onl.siteName")}</span><input name={`name:${host}`} maxLength={40} defaultValue={s.sites[host] ?? `${t("onl.website")} ${formatNumber(i + 1, lang)}`} /></label>
        </div>
      )) : <p className="help">{t("onl.noSites")}</p>}
    </fieldset>
  );

  return (
    <section aria-labelledby="onl" data-testid="online">
      <h2 id="onl">{t("onl.title")}</h2>
      {error && <p className="alert" role="alert">{error}</p>}
      {!s.on && (
        <>
          {s.why === "removed" && <p className="notice" role="status">{t("onl.why.removed")}</p>}
          <p>{t("onl.off")}</p>
          {!server ? (
            <form className="loc-form" onSubmit={(e: FormEvent<HTMLFormElement>) => { e.preventDefault(); act(async () => setServer((await api.onlineLook(line)).server)); }}>
              <div className="field">
                <label htmlFor="onl-line">{t("onl.line")}</label>
                <input id="onl-line" required dir="ltr" autoComplete="off" value={line} onChange={(e) => setLine(e.target.value)} aria-describedby="onl-line-help" />
              </div>
              <button type="submit" className="button secondary" aria-disabled={busy}>{t("onl.next")}</button>
              <p className="help" id="onl-line-help">{t("onl.lineHelp")}</p>
            </form>
          ) : (
            <form className="loc-form" data-testid="online-consent" onSubmit={(e: FormEvent<HTMLFormElement>) => {
              e.preventDefault();
              const form = e.currentTarget;
              act(async () => {
                const now = await api.onlineJoin({ line, name: String(new FormData(form).get("computer")), sites: chosen(form), agreed: true });
                setServer("");
                setLine("");
                return now;
              });
            }}>
              <p>{t("onl.to")} <bdi dir="ltr"><strong>{server}</strong></bdi></p>
              <Sent one={s.example} />
              {sites}
              <div className="field">
                <label htmlFor="onl-pc">{t("onl.computer")}</label>
                <input id="onl-pc" name="computer" required maxLength={40} defaultValue={t("onl.computerName")} />
              </div>
              <label className="loc-ok"><input type="checkbox" required /> <span>{fill(t("onl.agree"), { server })}</span></label>
              <button type="submit" className="button" aria-disabled={busy}>{t("onl.join")}</button>
              <button type="button" className="button secondary" onClick={() => setServer("")}>{t("onl.cancel")}</button>
            </form>
          )}
        </>
      )}
      {s.on && (
        <>
          <p>{t("onl.on")} <bdi dir="ltr">{s.server}</bdi></p>
          <p className="help" data-testid="online-sent">{fill(t("onl.sent"), { n: formatNumber(s.sent, lang), bytes: formatNumber(s.bytes, lang) })}{s.sent_at ? ` ${fill(t("onl.last"), { at: formatTime(s.sent_at, lang) })}` : ""}</p>
          {s.waiting.length > 0 && <p className="notice" role="status">{fill(t("onl.waiting"), { n: formatNumber(s.waiting.length, lang) })} {s.why && t(`onl.why.${s.why}`)}</p>}
          {s.lost > 0 && <p className="help">{fill(t("onl.lost"), { n: formatNumber(s.lost, lang) })}</p>}
          <form className="loc-form" onSubmit={(e: FormEvent<HTMLFormElement>) => { e.preventDefault(); const form = e.currentTarget; act(() => api.onlineChoose(chosen(form))); }}>
            {sites}
            <button type="submit" className="button secondary small" aria-disabled={busy}>{t("loc.save")}</button>
            {s.waiting.length > 0 && <button type="button" className="button secondary small" aria-disabled={busy} onClick={() => act(api.onlineSend)}>{t("onl.send")}</button>}
          </form>
          <details><summary>{t("onl.what")}</summary><Sent one={s.example} /></details>
          <div className="loc-row">
            {!leaving ? <button type="button" className="button secondary small" onClick={() => setLeaving(true)}>{t("loc.turnOff")}</button> : (
              <>
                <button type="button" className="button secondary small" aria-disabled={busy} onClick={() => act(async () => { const now = await api.onlineLeave(false); setLeaving(false); return now; })}>{t("onl.leave")}</button>
                <button type="button" className="button danger small" aria-disabled={busy} onClick={() => act(async () => { const now = await api.onlineLeave(true); setLeaving(false); if (!now.heard) setError(t("onl.notHeard")); return now; })}>{t("onl.erase")}</button>
                <button type="button" className="button secondary small" onClick={() => setLeaving(false)}>{t("onl.cancel")}</button>
              </>
            )}
          </div>
        </>
      )}
    </section>
  );
}

/** Every value that is sent about a scan, shown with the latest one. */
function Sent({ one }: { one: OnlineSummary | null }) {
  const { t } = usePrefs();
  return (
    <div className="onl-sent">
      <p className="help">{t("onl.only")}</p>
      <dl>
        {FIELDS.map((k) => <div key={k}><dt>{t(`onl.f.${k}`)}</dt><dd><bdi dir="ltr">{one ? String(one[k] ?? "–") : "…"}</bdi></dd></div>)}
      </dl>
    </div>
  );
}
