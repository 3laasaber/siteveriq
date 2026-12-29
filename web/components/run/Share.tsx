"use client";

import { useEffect, useState } from "react";
import { ApiError, api, type RunDetail, type ShareLink } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { formatNumber, formatWhen } from "@/app/ui";

const DAYS = [7, 14, 30, 90];
const inDays = (n: number, lang: string) => new Intl.NumberFormat(lang === "ar" ? "ar-EG" : "en-GB", { style: "unit", unit: "day", unitDisplay: "long" }).format(n);

/** Links that open this report without an account. Administrators make and stop them; the address is shown once. */
export function ShareReport({ run }: { run: RunDetail }) {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const [open, setOpen] = useState(false);
  const [links, setLinks] = useState<ShareLink[] | null>(null);
  const [made, setMade] = useState<{ id: string; url: string } | null>(null);
  const [days, setDays] = useState(14);
  const [language, setLanguage] = useState<"en" | "ar" | null>(null);
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (open) api.shares(run.id).then((r) => setLinks(r.shares), () => setError(t("apiDown")));
  }, [open, run.id, t]);
  if (!me) return null; // the public example has nothing to share
  const admin = me.org.role === "owner" || me.org.role === "admin";

  async function act(what: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await what();
      setLinks((await api.shares(run.id)).shares);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("apiDown"));
    } finally {
      setBusy(false);
    }
  }
  const make = () => act(async () => {
    const r = await api.share(run.id, days, language ?? lang);
    setCopied(false);
    setMade({ id: r.share.id, url: window.location.origin + r.path });
  });

  return (
    <details className="share" onToggle={(e) => setOpen(e.currentTarget.open)} data-testid="share">
      <summary>{t("share.title")}</summary>
      <p className="help">{t("share.lead")}</p>
      {admin ? (
        <form className="share-form" onSubmit={(e) => { e.preventDefault(); void make(); }}>
          <div className="field">
            <label htmlFor="share-days">{t("share.days")}</label>
            <select id="share-days" value={days} onChange={(e) => setDays(Number(e.target.value))}>
              {DAYS.map((d) => <option key={d} value={d}>{inDays(d, lang)}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="share-lang">{t("share.lang")}</label>
            <select id="share-lang" value={language ?? lang} onChange={(e) => setLanguage(e.target.value as "en" | "ar")}>
              <option value="en" lang="en">English</option>
              <option value="ar" lang="ar">العربية</option>
            </select>
          </div>
          <button type="submit" className="button" aria-disabled={busy} data-testid="share-make">{t("share.make")}</button>
        </form>
      ) : <p>{t("share.adminOnly")}</p>}
      {made && (
        <div className="notice" role="status">
          <label htmlFor="share-url">{t("share.once")}</label>
          <div className="share-url">
            <input id="share-url" dir="ltr" readOnly value={made.url} onFocus={(e) => e.currentTarget.select()} data-testid="share-url" />
            <button type="button" className="button secondary" onClick={() => navigator.clipboard?.writeText(made.url).then(() => setCopied(true), () => {})}>
              {t(copied ? "share.copied" : "share.copy")}
            </button>
          </div>
        </div>
      )}
      {error && <p className="alert" role="alert">{error}</p>}
      {links && links.length > 0 && (
        <ul className="share-links" aria-label={t("share.active")}>
          {links.map((l) => (
            <li key={l.id} data-testid="share-link">
              <span>
                <b>{l.lang === "ar" ? "العربية" : "English"}</b>{" "}
                {fill(t("share.until"), { at: formatWhen(l.expires_at, lang) })}{" "}
                <span className="help">{l.opened ? fill(t("share.opened"), { n: formatNumber(l.opened, lang) }) : t("share.never")}</span>
              </span>
              {admin && (
                <button type="button" className="button secondary small" aria-disabled={busy} data-testid="share-stop"
                  aria-label={fill(t("share.stopOne"), { at: formatWhen(l.created_at, lang) })}
                  onClick={() => act(async () => { await api.stopShare(run.id, l.id); if (made?.id === l.id) setMade(null); })}>
                  {t("share.stop")}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}
