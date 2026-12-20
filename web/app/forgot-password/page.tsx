"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { ApiError, api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { DemoInboxLink } from "@/components/DemoInboxLink";

export default function ForgotPasswordPage() {
  const { t } = usePrefs();
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [sentTo, setSentTo] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const email = String(new FormData(e.currentTarget).get("email") ?? "");
    setBusy(true);
    setError(null);
    try {
      await api.requestReset(email);
      setSentTo(email);
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card auth-card" aria-labelledby="forgot-h">
      <h1 id="forgot-h">{t("forgotTitle")}</h1>
      <p className="help">{t("forgotLead")}</p>
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
      {done ? (
        <div className="notice" role="status" data-testid="reset-sent">
          <p style={{ margin: 0 }}>{t("resetSent")}</p>
          <DemoInboxLink to={sentTo} />
        </div>
      ) : (
        <form className="auth-form" onSubmit={submit}>
          <div className="field">
            <label htmlFor="email">{t("email")}</label>
            <input id="email" name="email" type="email" autoComplete="email" required maxLength={254} dir="ltr" />
          </div>
          <button type="submit" className="button" disabled={busy} data-testid="reset-request">
            {busy ? t("pleaseWait") : t("sendResetLink")}
          </button>
        </form>
      )}
      <p className="auth-switch">
        <Link href="/login">{t("backToSignIn")}</Link>
      </p>
    </section>
  );
}
