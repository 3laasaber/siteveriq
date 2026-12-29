"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PublicChrome } from "@/components/PublicChrome";
import { formatNumber, formatUsd } from "@/app/ui";
import { api, type PublicPlan } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";

const TEXT = {
  en: {
    title: "Simple prices", lead: "Each paid period lasts 30 days and does not renew by itself. You buy the next one when you want it.",
    names: { trial: "Trial", starter: "Starter", pro: "Pro", runs_25: "25 extra scans", monitor_1: "One more monitored site" } as Record<string, string>,
    free: "Free", period: "for {n} days", once: "one payment", runs: "{n} scans", steps: "Up to {n} steps in each scan", minutes: "Up to {n} minutes in each scan", agent: "Up to {n} minutes when the AI leads the scan",
    monitor: "Monitoring for {n} site(s)", noMonitor: "Monitoring is sold separately", ai: "{n} of AI planning included",
    always: "Reports in Arabic and English", start: "Start free", buy: "Choose this plan", packs: "Need a little more?",
    test: "Payments are in test mode now: nothing is charged.", down: "The prices could not be loaded. Try again in a moment.", loading: "Loading prices…",
  },
  ar: {
    title: "أسعار واضحة", lead: "كل فترة مدفوعة مدتها 30 يوم ومش بتتجدد لوحدها. بتشتري اللي بعدها وقت ما تحب.",
    names: { trial: "تجربة", starter: "البداية", pro: "الاحترافية", runs_25: "25 فحص زيادة", monitor_1: "مراقبة موقع كمان" } as Record<string, string>,
    free: "مجانًا", period: "لمدة {n} يوم", once: "دفعة واحدة", runs: "{n} فحص", steps: "لحد {n} خطوة في الفحص", minutes: "لحد {n} دقيقة للفحص", agent: "لحد {n} دقيقة لما الذكاء الاصطناعي يقود الفحص",
    monitor: "مراقبة {n} موقع", noMonitor: "المراقبة بتتباع لوحدها", ai: "تخطيط بالذكاء الاصطناعي بقيمة {n}",
    always: "تقارير بالعربي والإنجليزي", start: "ابدأ مجانًا", buy: "اختار الباقة دي", packs: "محتاج زيادة بسيطة؟",
    test: "الدفع في وضع الاختبار دلوقتي: مفيش أي مبلغ بيتخصم.", down: "الأسعار مش راضية تحمّل. جرّب كمان شوية.", loading: "بنحمّل الأسعار…",
  },
};

export default function Pricing() {
  const { lang } = usePrefs();
  const { status } = useSession();
  const [plans, setPlans] = useState<PublicPlan[] | null>(null);
  const [failed, setFailed] = useState(false);
  const x = TEXT[lang];
  const num = (v: number) => formatNumber(v, lang);
  const fill = (s: string, v: number | string) => s.replace("{n}", typeof v === "number" ? num(v) : v);
  useEffect(() => {
    api.publicPlans().then((r) => setPlans(r.plans)).catch(() => setFailed(true));
  }, []);
  const buy = status === "authed" ? "/billing" : "/register";

  return (
    <PublicChrome>
      <div className="pub">
        <h1>{x.title}</h1>
        <p className="pub-lead">{x.lead}</p>
        {failed && <p className="alert" role="alert">{x.down}</p>}
        {!plans && !failed && <p role="status">{x.loading}</p>}
        {plans && (
          <>
            <ul className="plans" data-testid="plans">
              {plans.filter((p) => p.kind !== "pack").map((p) => (
                <li key={p.code} className="plan-card" data-main={p.code === "pro" || undefined} data-testid={`plan-${p.code}`}>
                  <h2>{x.names[p.code] ?? p.code}</h2>
                  <p style={{ margin: 0 }}>
                    <span className="plan-price">{p.price_cents ? formatUsd(p.price_cents / 100, lang) : x.free}</span>{" "}
                    {fill(x.period, p.period_days)}
                  </p>
                  <ul>
                    <li>{fill(x.runs, p.runs)}</li>
                    <li>{fill(x.steps, p.max_steps)}</li>
                    <li>{fill(x.minutes, p.max_seconds / 60)}</li>
                    <li>{fill(x.agent, p.agent_max_seconds / 60)}</li>
                    <li>{p.monitoring_domains ? fill(x.monitor, p.monitoring_domains) : x.noMonitor}</li>
                    {p.ai_budget_usd > 0 && <li>{fill(x.ai, formatUsd(p.ai_budget_usd, lang))}</li>}
                    <li>{x.always}</li>
                  </ul>
                  <Link className="button" href={buy}>{p.kind === "trial" ? x.start : x.buy}</Link>
                </li>
              ))}
            </ul>
            <h2>{x.packs}</h2>
            <ul>
              {plans.filter((p) => p.kind === "pack").map((p) => (
                <li key={p.code}>
                  <b>{x.names[p.code] ?? p.code}</b>: {formatUsd(p.price_cents / 100, lang)} ({x.once})
                </li>
              ))}
            </ul>
            <p className="pub-lead">{x.test}</p>
          </>
        )}
      </div>
    </PublicChrome>
  );
}
