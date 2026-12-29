"use client";

import { useEffect, useState } from "react";
import { api, type ApiConfig } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { formatNumber } from "@/app/ui";
import { Icon } from "./Icon";

function Service({ icon, name, state, note, ok, testId }: { icon: string; name: string; state: string; note: string; ok: boolean; testId: string }) {
  return (
    <li className="service" data-testid={testId} data-ok={ok}>
      <span className="kpi-icon"><Icon name={icon} size={18} /></span>
      <span className="service-text">
        <span className="service-name">{name} <span className={`pill ${ok ? "pill-ok" : "pill-off"}`}>{state}</span></span>
        <span className="help">{note}</span>
      </span>
    </li>
  );
}

/** What the API says is connected, never a fixed label. */
export function ServicesCard() {
  const { t, lang } = usePrefs();
  const [config, setConfig] = useState<ApiConfig | null>(null);
  const [pay, setPay] = useState<string | null>(null);
  const [mon, setMon] = useState<{ used: number; allowed: number } | null>(null);
  useEffect(() => {
    api.config().then(setConfig).catch(() => setConfig(null));
    api.billing().then((b) => setPay(b.provider)).catch(() => setPay(null));
    api.monitors().then((m) => setMon({ used: m.used, allowed: m.allowed })).catch(() => setMon(null));
  }, []);
  const ai = config?.ai.configured ?? false;
  const test = pay === "sandbox" || pay === "stripe_test";
  const watching = (mon?.used ?? 0) > 0;
  return (
    <section className="card span-12" style={{ gridColumn: "1 / -1" }} aria-labelledby="svc-h">
      <h2 id="svc-h">{t("services")}</h2>
      <ul className="services">
        <Service icon="sparkle" testId="svc-ai" name={t("svc.ai")} ok={ai} state={t(ai ? "configured" : "unavailable")} note={t(ai ? "svcAiOn" : "svcAiOff")} />
        <Service icon="card" testId="svc-payments" name={t("svc.payments")} ok={test} state={t(test ? "svcTestMode" : "unavailable")}
          note={t(pay === "sandbox" ? "svcPaymentsSandbox" : pay === "stripe_test" ? "svcPaymentsStripeTest" : "svcPaymentsOff")} />
        <Service icon="shield" testId="svc-defense" name={t("svc.defense")} ok={watching} state={t(watching ? "svcActive" : "svcIdle")}
          note={watching && mon ? t("svcDefenseOn").replace("{used}", formatNumber(mon.used, lang)).replace("{allowed}", formatNumber(mon.allowed, lang)) : t("svcDefenseNone")} />
      </ul>
    </section>
  );
}
