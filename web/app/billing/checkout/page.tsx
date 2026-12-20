"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, api, type Payment } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { formatUsd } from "../../ui";

/** Stand-in for a payment provider's hosted page (sandbox provider only). */
export default function SandboxCheckoutPage() {
  const { t, lang } = usePrefs();
  const router = useRouter();
  const [payment, setPayment] = useState<Payment | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const id = new URL(window.location.href).searchParams.get("payment") ?? "";
    api.payment(id).then(setPayment, (err) => setError(err instanceof ApiError ? err.message : t("apiDown")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function finish(outcome: "succeed" | "decline") {
    if (!payment) return;
    setBusy(true);
    try {
      await api.sandboxComplete(payment.id, outcome);
      router.push("/billing");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
      setBusy(false);
    }
  }

  return (
    <section className="card checkout-card" aria-labelledby="checkout-h">
      <p className="test-ribbon" aria-hidden="true">
        {t("testMode")}
      </p>
      <h2 id="checkout-h">{t("checkoutTitle")}</h2>
      <p className="help">{t("checkoutLead")}</p>
      <p className="notice">{t("testModeNote")}</p>
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
      {payment && (
        <>
          <dl className="kv compact">
            <dt>{t("item")}</dt>
            <dd data-testid="checkout-item">{t(`plan.${payment.item}`)}</dd>
            <dt>{t("amount")}</dt>
            <dd>{formatUsd(payment.amount_cents / 100, lang)}</dd>
          </dl>
          {payment.status === "open" && (
            <div className="toolbar">
              <button type="button" className="button" disabled={busy} onClick={() => finish("succeed")} data-testid="pay-succeed">
                {t("paySucceed")}
              </button>
              <button type="button" className="button secondary" disabled={busy} onClick={() => finish("decline")} data-testid="pay-decline">
                {t("payDecline")}
              </button>
            </div>
          )}
        </>
      )}
      <p>
        <Link href="/billing">{t("backToBilling")}</Link>
      </p>
    </section>
  );
}
