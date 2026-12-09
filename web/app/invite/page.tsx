"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { ApiError, api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";

type Info = { org_name: string; email: string; role: string; account_exists: boolean };

export default function InvitePage() {
  const { t } = usePrefs();
  const { status, me, signedIn } = useSession();
  const router = useRouter();
  // The token stays in the URL here so "sign in, then come back" works; the page never sends a referrer.
  const [token, setToken] = useState<string | null | undefined>(undefined);
  const [info, setInfo] = useState<Info | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setToken(new URL(window.location.href).searchParams.get("token"));
  }, []);

  useEffect(() => {
    if (token === undefined) return;
    if (!token) {
      setError(t("invalidLink"));
      return;
    }
    api.lookupInvite(token).then(setInfo, (err) => setError(err instanceof ApiError ? err.message : t("apiDown")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  async function accept(e?: FormEvent<HTMLFormElement>) {
    e?.preventDefault();
    const f = e ? new FormData(e.currentTarget) : null;
    setBusy(true);
    setError(null);
    try {
      const next = await api.acceptInvite({
        token: token ?? "",
        display_name: f ? String(f.get("display_name") ?? "") : undefined,
        password: f ? String(f.get("password") ?? "") : undefined,
      });
      signedIn(next);
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
      setBusy(false);
    }
  }

  const back = `/login?next=${encodeURIComponent(`/invite?token=${token ?? ""}`)}`;

  return (
    <section className="card auth-card" aria-labelledby="invite-h">
      <h1 id="invite-h">{t("inviteAcceptTitle")}</h1>
      {info && (
        <p data-testid="invite-info">
          {t("inviteFor")} <strong>{info.org_name}</strong> {t("inviteAs")} {t(`role.${info.role}`)} (
          <span dir="ltr">{info.email}</span>)
        </p>
      )}
      {error && (
        <p className="alert" role="alert" data-testid="invite-error">
          {error}
        </p>
      )}
      {info && status === "authed" && me && (
        <button type="button" className="button" disabled={busy} onClick={() => accept()} data-testid="accept-invite">
          {busy ? t("pleaseWait") : t("acceptInvite")}
        </button>
      )}
      {info && status === "anon" && info.account_exists && (
        <p className="notice">
          {t("signInToAccept")} <Link href={back}>{t("signIn")}</Link>
        </p>
      )}
      {info && status === "anon" && !info.account_exists && (
        <form className="auth-form" onSubmit={accept}>
          <div className="field">
            <label htmlFor="display_name">{t("yourName")}</label>
            <input id="display_name" name="display_name" type="text" autoComplete="name" required maxLength={80} />
          </div>
          <div className="field">
            <label htmlFor="password">{t("password")}</label>
            <input id="password" name="password" type="password" autoComplete="new-password" required minLength={10}
              maxLength={256} aria-describedby="password-help" />
            <p id="password-help" className="help">
              {t("passwordHelp")}
            </p>
          </div>
          <button type="submit" className="button" disabled={busy} data-testid="accept-invite">
            {busy ? t("pleaseWait") : t("acceptInvite")}
          </button>
        </form>
      )}
    </section>
  );
}
