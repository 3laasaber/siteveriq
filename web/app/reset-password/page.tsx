"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { ApiError, api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useToken } from "@/lib/useToken";

export default function ResetPasswordPage() {
  const { t } = usePrefs();
  const token = useToken();
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const password = String(new FormData(e.currentTarget).get("password") ?? "");
    setBusy(true);
    setError(null);
    try {
      await api.confirmReset(token ?? "", password);
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card auth-card" aria-labelledby="reset-h">
      <h1 id="reset-h">{t("resetTitle")}</h1>
      {error && (
        <p className="alert" role="alert" data-testid="reset-error">
          {error}
        </p>
      )}
      {token === null && (
        <p className="alert" role="alert">
          {t("invalidLink")}
        </p>
      )}
      {done ? (
        <p className="notice" role="status" data-testid="reset-done">
          {t("resetDone")}
        </p>
      ) : (
        token && (
          <form className="auth-form" onSubmit={submit}>
            <div className="field">
              <label htmlFor="password">{t("newPassword")}</label>
              <input id="password" name="password" type="password" autoComplete="new-password" required minLength={10}
                maxLength={256} aria-describedby="password-help" />
              <p id="password-help" className="help">
                {t("passwordHelp")}
              </p>
            </div>
            <button type="submit" className="button" disabled={busy} data-testid="reset-submit">
              {busy ? t("pleaseWait") : t("setPassword")}
            </button>
          </form>
        )
      )}
      <p className="auth-switch">
        <Link href="/login">{t("backToSignIn")}</Link>
      </p>
    </section>
  );
}
