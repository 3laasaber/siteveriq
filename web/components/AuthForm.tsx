"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";

/** Sign-in / sign-up card. Errors come from the server and are announced; fields keep native validation. */
export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { t } = usePrefs();
  const { signedIn } = useSession();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [signup, setSignup] = useState<boolean | null>(null);
  const errorRef = useRef<HTMLParagraphElement>(null);
  const isRegister = mode === "register";

  useEffect(() => {
    api.authOptions().then((o) => setSignup(o.signup)).catch(() => setSignup(null));
  }, []);

  useEffect(() => {
    if (error) errorRef.current?.focus();
  }, [error]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const email = String(f.get("email") ?? "");
    const password = String(f.get("password") ?? "");
    setBusy(true);
    setError(null);
    try {
      const me = isRegister
        ? await api.register({
            email,
            password,
            display_name: String(f.get("display_name") ?? ""),
            org_name: String(f.get("org_name") ?? ""),
          })
        : await api.login(email, password);
      signedIn(me); // the shell then routes to ?next= or the overview
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
      setBusy(false);
    }
  }

  return (
    <section className="card auth-card" aria-labelledby="auth-h">
      <h1 id="auth-h">{t(isRegister ? "registerTitle" : "loginTitle")}</h1>
      <p className="help">{t(isRegister ? "registerLead" : "loginLead")}</p>
      {error && (
        <p className="alert" role="alert" tabIndex={-1} ref={errorRef} data-testid="auth-error">
          {error}
        </p>
      )}
      {isRegister && signup === false ? (
        <p className="notice">{t("signupClosed")}</p>
      ) : (
        <form onSubmit={submit} className="auth-form" noValidate={false}>
          {isRegister && (
            <>
              <div className="field">
                <label htmlFor="display_name">{t("yourName")}</label>
                <input id="display_name" name="display_name" type="text" autoComplete="name" required maxLength={80} />
              </div>
              <div className="field">
                <label htmlFor="org_name">{t("orgName")}</label>
                <input id="org_name" name="org_name" type="text" autoComplete="organization" required maxLength={80} />
              </div>
            </>
          )}
          <div className="field">
            <label htmlFor="email">{t("email")}</label>
            <input id="email" name="email" type="email" autoComplete="email" required maxLength={254} dir="ltr" />
          </div>
          <div className="field">
            <label htmlFor="password">{t("password")}</label>
            <input
              id="password"
              name="password"
              type="password"
              autoComplete={isRegister ? "new-password" : "current-password"}
              required
              minLength={isRegister ? 10 : undefined}
              maxLength={256}
              aria-describedby={isRegister ? "password-help" : undefined}
              dir="ltr"
            />
            {isRegister && (
              <p id="password-help" className="help">
                {t("passwordHelp")}
              </p>
            )}
          </div>
          {isRegister && (
            <p className="help">
              {t("agreeTo")} <Link href="/terms">{t("legal.terms")}</Link> · <Link href="/privacy">{t("legal.privacy")}</Link>
            </p>
          )}
          <button className="button" type="submit" disabled={busy} data-testid="auth-submit">
            {busy ? t("pleaseWait") : t(isRegister ? "createAccount" : "signIn")}
          </button>
        </form>
      )}
      {!isRegister && (
        <p className="auth-switch">
          <Link href="/forgot-password" data-testid="forgot-link">
            {t("forgotPassword")}
          </Link>
        </p>
      )}
      <p className="auth-switch">
        {isRegister ? (
          <>
            {t("haveAccount")} <Link href="/login">{t("signIn")}</Link>
          </>
        ) : signup !== false ? (
          <>
            {t("noAccount")} <Link href="/register">{t("createAccount")}</Link>
          </>
        ) : null}
      </p>
    </section>
  );
}
