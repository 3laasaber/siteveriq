"use client";

import { usePrefs } from "@/lib/prefs";

/** The edition on the customer's computer has no password to ask for. */
export function SignedOut() {
  const { t } = usePrefs();
  return (
    <section className="card auth-card" aria-labelledby="out-h" data-testid="local-signed-out">
      <h1 id="out-h">{t("loc.signedOut")}</h1>
      <p>{t("loc.signedOutText")}</p>
    </section>
  );
}
