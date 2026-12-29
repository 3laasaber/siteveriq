"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ApiError, api, type ApiConfig } from "@/lib/api";
import { fill } from "@/lib/i18n-live";
import { usePrefs } from "@/lib/prefs";
import { formatNumber } from "@/app/ui";
import { Icon } from "@/components/Icon";
import { withScheme } from "@/components/Scans";
import "./new.css";

type Planner = "agent" | "heuristic" | "ai";
type Account = { role: string; username: string; password: string; login_url: string };
const NO_ACCOUNT: Account = { role: "", username: "", password: "", login_url: "" };
const MAX_ACCOUNTS = 4;

export default function NewRunPage() {
  const { t, lang } = usePrefs();
  const router = useRouter();
  const [config, setConfig] = useState<ApiConfig | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [needsDomain, setNeedsDomain] = useState(false);
  const [needsBilling, setNeedsBilling] = useState(false);
  const [busy, setBusy] = useState(false);
  const [goal, setGoal] = useState("");
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [form, setForm] = useState({
    target_url: "",
    planner: "heuristic" as Planner,
    max_steps: 30,
    max_seconds: 180,
    max_ai_cost_usd: 0.25,
    authorization_confirmed: false,
  });

  const choose = (planner: Planner, c: ApiConfig | null) =>
    setForm((f) => ({
      ...f,
      planner,
      // The agent thinks between steps, so it gets the longest time the server allows.
      max_seconds: planner === "agent" ? c?.agent?.max_seconds ?? c?.limits.max_seconds ?? 600 : 180,
      max_steps: planner === "agent" ? c?.agent?.max_steps ?? c?.limits.max_steps ?? 60 : 30,
    }));

  useEffect(() => {
    const url = new URLSearchParams(window.location.search).get("url");
    if (url && /^https?:\/\//.test(url)) setForm((f) => ({ ...f, target_url: url }));
    api
      .config()
      .then((c) => {
        setConfig(c);
        if (c.agent?.available) choose("agent", c);
      })
      .catch(() => setLoadError(t("apiDown")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setSubmitError(null);
    setNeedsDomain(false);
    setNeedsBilling(false);
    const agent = form.planner === "agent";
    try {
      const run = await api.create({
        ...form,
        max_ai_cost_usd: form.planner === "ai" || (agent && !config?.agent?.local) ? form.max_ai_cost_usd : 0,
        ...(agent && {
          lang,
          ...(goal.trim() && { goal: goal.trim() }),
          ...(accounts.length > 0 && { accounts: accounts.map(({ login_url, ...a }) => (login_url ? { ...a, login_url } : a)) }),
        }),
      });
      router.push(`/runs/${run.id}`);
    } catch (err) {
      setSubmitError(err instanceof ApiError ? err.message : t("apiDown"));
      setNeedsDomain(err instanceof ApiError && err.code === "domain_not_verified");
      setNeedsBilling(err instanceof ApiError && err.status === 402);
      setBusy(false);
    }
  }

  const agent = config?.agent;
  const aiReady = config?.ai.configured ?? false;
  const costs = form.planner === "ai" || (form.planner === "agent" && !agent?.local);
  const maxSeconds = (form.planner === "agent" ? agent?.max_seconds : undefined) ?? config?.limits.max_seconds ?? 600;
  const reason = t(agent?.reason === "not_running" || agent?.reason === "model_missing" ? `go.reason.${agent.reason}` : "go.reason.no_model");
  const edit = (i: number, patch: Partial<Account>) => setAccounts((all) => all.map((a, j) => (j === i ? { ...a, ...patch } : a)));

  const option = (planner: Planner, icon: string, title: string, lead: string, enabled: boolean, status: ReactNode) => (
    <label className="way" data-off={!enabled || undefined}>
      <input type="radio" name="planner" value={planner} checked={form.planner === planner} disabled={!enabled}
        onChange={() => choose(planner, config)} aria-describedby={`way-${planner}`} />
      <span className="way-icon"><Icon name={icon} size={22} /></span>
      <span className="way-text">
        <b>{title}</b>
        <span id={`way-${planner}`}><span>{lead}</span>{status}</span>
      </span>
    </label>
  );

  return (
    <>
      {loadError && <p className="alert" role="alert">{loadError}</p>}
      <form className="start" onSubmit={submit} aria-describedby="limits-note">
        <div className="field start-url">
          <label htmlFor="target_url">{t("go.site")}<span className="visually-hidden"> {t("targetUrl")}</span></label>
          <input id="target_url" type="url" required dir="ltr" inputMode="url" placeholder="https://example.com/" value={form.target_url}
            onChange={(e) => setForm({ ...form, target_url: e.target.value })} onBlur={() => setForm((f) => ({ ...f, target_url: withScheme(f.target_url) }))} aria-describedby="target_help" />
          <p id="target_help" className="help">{t("targetHelp")}</p>
        </div>

        <fieldset className="ways">
          <legend>{t("go.how")}</legend>
          {option("agent", "sparkle", t("go.agent"), t("go.agentLead"), agent?.available ?? false, config && (
            <span className="way-status" data-testid="agent-status" data-available={agent?.available ?? false}>
              {agent?.available ? <>{fill(t("go.agentReady"), { model: "" })}<bdi>{agent.model}</bdi>{agent.local && <>. {t("go.agentLocal")}</>}</>
                : <>{t("go.agentOff")} {reason}</>}
            </span>
          ))}
          {option("heuristic", "steps", t("go.fixed"), t("go.fixedLead"), true, null)}
          {option("ai", "runs", t("go.ai"), t("go.aiLead"), aiReady, config && (
            <span className="way-status" data-testid="ai-status">
              {aiReady ? `${t("aiReady")} (${config.ai.model})` : t("aiUnavailable")}
            </span>
          ))}
        </fieldset>

        {form.planner === "agent" && (
          <>
            <div className="field">
              <label htmlFor="goal">{t("go.goal")} <span className="help">({t("go.optional")})</span></label>
              <input id="goal" type="text" maxLength={300} dir="auto" placeholder={t("go.goalPlaceholder")} value={goal}
                onChange={(e) => setGoal(e.target.value)} aria-describedby="goal_help" />
              <p id="goal_help" className="help">{t("go.goalHelp")}</p>
            </div>
            <fieldset className="accounts" data-testid="accounts">
              <legend>{t("go.accounts")} <span className="help">({t("go.optional")})</span></legend>
              <p className="help">{t("go.accountsLead")}</p>
              {accounts.map((a, i) => (
                <div className="account" key={i} role="group" aria-label={fill(t("go.account"), { n: formatNumber(i + 1, lang) })}>
                  <div className="field">
                    <label htmlFor={`acc-role-${i}`}>{t("go.role")}</label>
                    <input id={`acc-role-${i}`} type="text" required maxLength={40} dir="auto" placeholder={t("go.rolePlaceholder")} value={a.role} onChange={(e) => edit(i, { role: e.target.value })} />
                  </div>
                  <div className="field">
                    <label htmlFor={`acc-user-${i}`}>{t("go.username")}</label>
                    <input id={`acc-user-${i}`} type="text" required maxLength={200} dir="ltr" autoComplete="off" value={a.username} onChange={(e) => edit(i, { username: e.target.value })} />
                  </div>
                  <div className="field">
                    <label htmlFor={`acc-pass-${i}`}>{t("go.password")}</label>
                    <input id={`acc-pass-${i}`} type="password" required maxLength={200} dir="ltr" autoComplete="new-password" value={a.password}
                      onChange={(e) => edit(i, { password: e.target.value })} aria-describedby="passwords-note" />
                  </div>
                  <div className="field">
                    <label htmlFor={`acc-url-${i}`}>{t("go.loginUrl")} <span className="help">({t("go.optional")})</span></label>
                    <input id={`acc-url-${i}`} type="url" dir="ltr" placeholder="https://example.com/login" value={a.login_url} onChange={(e) => edit(i, { login_url: e.target.value })} />
                  </div>
                  <button type="button" className="icon-button" onClick={() => setAccounts((all) => all.filter((_, j) => j !== i))}
                    aria-label={fill(t("go.removeAccount"), { n: formatNumber(i + 1, lang) })}><Icon name="close" size={18} /></button>
                </div>
              ))}
              {accounts.length < MAX_ACCOUNTS && (
                <button type="button" className="button secondary small" onClick={() => setAccounts([...accounts, NO_ACCOUNT])} data-testid="add-account">
                  <Icon name="newRun" size={16} /> {t("go.addAccount")}
                </button>
              )}
              <p className="help passwords-note" id="passwords-note"><Icon name="shield" size={18} /> {t("go.passwords")}</p>
            </fieldset>
          </>
        )}

        <details className="limits">
          <summary data-testid="limits">
            <b>{t("go.limits")}</b>{" "}
            <span className="help">{fill(t("go.limitsNow"), { steps: formatNumber(form.max_steps, lang), minutes: formatNumber(Math.round(form.max_seconds / 6) / 10, lang) })}</span>
          </summary>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="max_steps">{t("maxSteps")}</label>
              <input id="max_steps" type="number" min={1} max={(form.planner === "agent" ? config?.agent?.max_steps : 0) || (config?.limits.max_steps ?? 60)} required value={form.max_steps}
                onChange={(e) => setForm({ ...form, max_steps: Number(e.target.value) })} />
            </div>
            <div className="field">
              <label htmlFor="max_seconds">{t("maxSeconds")}</label>
              <input id="max_seconds" type="number" min={10} max={maxSeconds} required value={form.max_seconds}
                onChange={(e) => setForm({ ...form, max_seconds: Number(e.target.value) })} />
            </div>
            {costs && (
              <div className="field">
                <label htmlFor="max_ai_cost_usd">{t("maxAiCost")}</label>
                <input id="max_ai_cost_usd" type="number" min={0} step={0.01} max={config?.limits.max_ai_cost_usd ?? 1} value={form.max_ai_cost_usd}
                  onChange={(e) => setForm({ ...form, max_ai_cost_usd: Number(e.target.value) })} />
              </div>
            )}
          </div>
          <p id="limits-note" className="help">{t("limitsNote")}</p>
        </details>

        <div className="start-end">
          <div className="check">
            <input id="authorization_confirmed" type="checkbox" required checked={form.authorization_confirmed}
              onChange={(e) => setForm({ ...form, authorization_confirmed: e.target.checked })} />
            <label htmlFor="authorization_confirmed">{t("authorize")}</label>
          </div>
          {submitError && (
            <p className="alert" role="alert" data-testid="submit-error">
              {submitError}
              {needsBilling && <>{" "}<Link href="/billing" data-testid="go-billing">{t("goBilling")}</Link></>}
              {needsDomain && <>{" "}<Link href="/domains" data-testid="go-domains">{t("verifyFirst")}</Link></>}
            </p>
          )}
          <button type="submit" className="button start-button" disabled={busy}>{busy ? t("starting") : t("start")}</button>
        </div>
      </form>
    </>
  );
}
