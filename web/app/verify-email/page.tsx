"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { useToken } from "@/lib/useToken";

export default function VerifyEmailPage() {
  const { t } = usePrefs();
  const { status, refresh } = useSession();
  const token = useToken();
  const [state, setState] = useState<"working" | "done" | "error">("working");
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (token === undefined) return;
    if (!token) {
      setState("error");
      setMessage(t("invalidLink"));
      return;
    }
    api.verifyEmail(token).then(
      () => {
        setState("done");
        refresh();
      },
      (err) => {
        setState("error");
        setMessage(err instanceof ApiError ? err.message : t("apiDown"));
      },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  return (
    <section className="card auth-card" aria-labelledby="verify-h">
      <h1 id="verify-h">{t("verifyTitle")}</h1>
      {state === "working" && <p className="muted">{t("pleaseWait")}</p>}
      {state === "done" && (
        <p role="status" data-testid="verify-done">
          {t("verifyDone")}
        </p>
      )}
      {state === "error" && (
        <p className="alert" role="alert" data-testid="verify-error">
          {message}
        </p>
      )}
      <p className="auth-switch">
        <Link href={status === "authed" ? "/" : "/login"}>{status === "authed" ? t("continueToApp") : t("signIn")}</Link>
      </p>
    </section>
  );
}
