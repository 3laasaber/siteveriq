"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ApiError, api, type Entitlement, type Payment, type Quote } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { formatNumber, formatTime, formatUsd } from "../ui";

function Meter({ used, total, label, testId }: { used: number; total: number; label: string; testId: string }) {
  const { lang } = usePrefs();
  const pct = total > 0 ? Math.min(100, Math.round((used / total) * 100)) : 0;
  return (
    <div className="meter" data-testid={testId}>
      <div className="meter-head">
        <span>{label}</span>
        <strong>
          {formatNumber(used, lang)} / {formatNumber(total, lang)}
        </strong>
      </div>
      <div className="meter-track" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={total} aria-valuenow={used}>
        <span style={{ inlineSize: `${pct}%` }} />
      </div>
    </div>
  );
}

function PlanCard({ e }: { e: Entitlement }) {
  const { t, lang } = usePrefs();
  return (
    <section className="card span-12 plan-card" aria-labelledby="plan-h" style={{ ["--i" as string]: 1 }}>
      <div className="plan-head">
        <div>
          <p className="help">{t("currentPlan")}</p>
          <h2 id="plan-h" data-testid="plan-name">
            {t(`plan.${e.plan}`)}
          </h2>
        </div>
        <span className={`badge ${e.live ? "ok" : "pending"}`} data-testid="plan-status">
          {t(`planStatus.${e.status}`)}
        </span>
      </div>
      <div className="plan-grid">
        <Meter used={e.runs_used} total={e.runs_quota} label={t("runsThisPeriod")} testId="runs-meter" />
        {e.ai_budget_usd > 0 && (
          <div className="meter">
            <div className="meter-head">
              <span>{t("aiBudget")}</span>
              <strong>
                {formatUsd(e.ai_spent_usd, lang)} / {formatUsd(e.ai_budget_usd, lang)}
              </strong>
            </div>
          </div>
        )}
        <dl className="kv compact">
          <dt>{t("extraRuns")}</dt>
          <dd data-testid="credit-runs">{formatNumber(e.credit_runs_left, lang)}</dd>
          <dt>{t("perRunLimit")}</dt>
          <dd>
            {formatNumber(e.max_steps, lang)} {t("steps_n")} · {formatNumber(e.max_seconds, lang)} {t("seconds_n")}
          </dd>
          <dt>{t("perAgentRunLimit")}</dt>
          <dd>
            {formatNumber(e.agent_max_steps, lang)} {t("steps_n")} · {formatNumber(e.agent_max_seconds, lang)} {t("seconds_n")}
          </dd>
          <dt>{t("monitoringDomains")}</dt>
          <dd>{formatNumber(e.monitoring_domains, lang)}</dd>
          <dt>{t("periodEnds")}</dt>
          <dd>{formatTime(e.period_end, lang)}</dd>
        </dl>
      </div>
    </section>
  );
}

function OfferCard({ q, canBuy, onBuy, i }: { q: Quote; canBuy: boolean; onBuy: (code: string) => void; i: number }) {
  const { t, lang } = usePrefs();
  return (
    <li className="card offer" data-testid={`offer-${q.code}`} style={{ ["--i" as string]: i }}>
      <h3>{t(`plan.${q.code}`)}</h3>
      <p className="offer-price">
        <strong>{formatUsd(q.price_usd, lang)}</strong> <span className="muted">{q.kind === "plan" ? t("perMonth") : t("oneTime")}</span>
      </p>
      <ul className="offer-features">
        {q.runs > 0 && (
          <li>
            {formatNumber(q.runs, lang)} {t("runs")}
          </li>
        )}
        {q.max_steps > 0 && (
          <li>
            {t("perRunLimit")}: {formatNumber(q.max_steps, lang)} {t("steps_n")} · {formatNumber(q.max_seconds, lang)} {t("seconds_n")}
          </li>
        )}
        {q.ai_budget_usd > 0 && (
          <li>
            {t("aiBudget")}: {formatUsd(q.ai_budget_usd, lang)}
          </li>
        )}
        {q.monitoring_domains > 0 && (
          <li>
            {t("monitoringDomains")}: {formatNumber(q.monitoring_domains, lang)}
          </li>
        )}
      </ul>
      <p className="help" data-testid="offer-cost">
        {t("costBasis")}: {formatUsd(q.estimated_cost_usd, lang)} ({t(`basis.${q.cost_basis}`)})
        <br />
        <span className={q.margin_ok ? "pill-ok" : "warn-text"}>{q.margin_ok ? t("marginOk") : t("marginLow")}</span>
        <br />
        <span className={q.margin_ok_worst_case ? "" : "warn-text"} data-testid="offer-worst-case">
          {t("worstCase")}: {formatUsd(q.worst_case_cost_usd, lang)} ·{" "}
          {q.margin_ok_worst_case ? t("marginOk") : t("marginLowWorst")}
        </span>
        {q.covers_days_at_margin != null && (
          <>
            <br />
            <span data-testid="offer-covers">{t("coversDays").replace("{days}", formatNumber(q.covers_days_at_margin, lang))}</span>
          </>
        )}
      </p>
      <details className="cost-details" data-testid="offer-breakdown">
        <summary>{t("costBreakdown")}</summary>
        <ul className="plain-list">
          {(Object.keys(q.cost_breakdown) as (keyof Quote["cost_breakdown"])[]).map((k) => (
            <li key={k}>
              {t(`cost.${k}`)}: {formatUsd(q.cost_breakdown[k], lang)}
            </li>
          ))}
        </ul>
        <p className="help">{t("costAssumptions")}</p>
      </details>
      {canBuy && (
        <button type="button" className="button" onClick={() => onBuy(q.code)} data-testid={`buy-${q.code}`}>
          {t("buy")}
        </button>
      )}
    </li>
  );
}

export default function BillingPage() {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const router = useRouter();
  const [data, setData] = useState<{ entitlement: Entitlement; catalogue: Quote[]; payments: Payment[]; provider: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const role = me?.org.role;
  const isAdmin = role === "owner" || role === "admin";

  const load = useCallback(async () => {
    try {
      setData(await api.billing());
    } catch {
      setError(t("apiDown"));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function act(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
    }
  }

  return (
    <div className="bento enter">
      <p className="notice span-12 test-mode" style={{ ["--i" as string]: 0 }} data-testid="test-mode">
        <strong>{t("testMode")}.</strong>{" "}
        {data?.provider === "stripe_test" ? t("testModeStripe") : t("testModeNote")}
      </p>
      {error && (
        <p className="alert span-12" role="alert" data-testid="billing-error">
          {error}
        </p>
      )}
      {!data ? (
        <p className="muted span-12">{t("loading")}</p>
      ) : (
        <>
          <PlanCard e={data.entitlement} />
          <section className="span-12" aria-labelledby="market-h">
            <h2 id="market-h">{t("marketplace")}</h2>
            <p className="help">
              {t("marketplaceNote")} {t("rateAssumptions")}.
            </p>
            <ul className="offers">
              {data.catalogue.map((q, i) => (
                <OfferCard
                  key={q.code}
                  q={q}
                  i={i + 2}
                  canBuy={isAdmin}
                  onBuy={(code) =>
                    act(async () => {
                      const r = await api.checkout(code);
                      router.push(r.checkout_url);
                    })
                  }
                />
              ))}
            </ul>
          </section>
          {isAdmin && (
            <section className="card span-12" aria-labelledby="pay-h">
              <h2 id="pay-h">{t("payments")}</h2>
              {data.payments.length === 0 ? (
                <p className="help">{t("noPayments")}</p>
              ) : (
                <ul className="member-list" data-testid="payments">
                  {data.payments.map((p) => (
                    <li key={p.id} className="member-row" data-testid="payment" data-status={p.status}>
                      <div className="who">
                        <strong>
                          {t(`plan.${p.item}`)} · {formatUsd(p.amount_cents / 100, lang)}
                        </strong>
                        <span className="help">
                          {t(`payStatus.${p.status}`)} · {formatTime(p.created_at, lang)} ·{" "}
                          <span data-testid="payment-provider">{t(`provider.${p.provider}`)}</span>
                          {p.refunded_cents != null && (
                            <>
                              {" "}
                              · {t("refunded")} {formatUsd(p.refunded_cents / 100, lang)}
                            </>
                          )}
                        </span>
                      </div>
                      <div className="actions">
                        {p.status === "paid" && role === "owner" && (
                          <button type="button" className="button secondary small" onClick={() => act(async () => { await api.refund(p.id); await load(); })}>
                            {t("refund")}
                          </button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}
