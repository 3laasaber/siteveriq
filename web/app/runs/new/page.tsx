"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { ApiError, api, type ApiConfig } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";

export default function NewRunPage() {
  const { t } = usePrefs();
  const router = useRouter();
  const [config, setConfig] = useState<ApiConfig | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [needsDomain, setNeedsDomain] = useState(false);
  const [needsBilling, setNeedsBilling] = useState(false);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    target_url: "",
    planner: "heuristic" as "heuristic" | "ai",
    max_steps: 30,
    max_seconds: 180,
    max_ai_cost_usd: 0.25,
    authorization_confirmed: false,
  });

  useEffect(() => {
    api
      .config()
      .then(setConfig)
      .catch(() => setLoadError(t("apiDown")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setSubmitError(null);
    setNeedsDomain(false);
    setNeedsBilling(false);
    try {
      const run = await api.create({
        ...form,
        max_ai_cost_usd: form.planner === "ai" ? form.max_ai_cost_usd : 0,
      });
      router.push(`/runs/${run.id}`);
    } catch (err) {
      setSubmitError(err instanceof ApiError ? err.message : t("apiDown"));
      setNeedsDomain(err instanceof ApiError && err.code === "domain_not_verified");
      setNeedsBilling(err instanceof ApiError && err.status === 402);
      setBusy(false);
    }
  }

  const aiReady = config?.ai.configured ?? false;

  return (
    <>
      {loadError && (
        <p className="alert" role="alert">
          {loadError}
        </p>
      )}
      <form className="card" onSubmit={submit} aria-describedby="limits-note">
        <div className="form-grid">
          <div className="field wide">
            <label htmlFor="target_url">{t("targetUrl")}</label>
            <input
              id="target_url"
              type="url"
              required
              dir="ltr"
              inputMode="url"
              placeholder="https://example.com/"
              value={form.target_url}
              onChange={(e) => setForm({ ...form, target_url: e.target.value })}
              aria-describedby="target_help"
            />
            <p id="target_help" className="help">
              {t("targetHelp")}
            </p>
          </div>
          <div className="field">
            <label htmlFor="planner">{t("planner")}</label>
            <select
              id="planner"
              value={form.planner}
              onChange={(e) => setForm({ ...form, planner: e.target.value === "ai" ? "ai" : "heuristic" })}
              aria-describedby="ai_status"
            >
              <option value="heuristic">{t("plannerHeuristic")}</option>
              <option value="ai" disabled={!aiReady}>
                {t("plannerAi")}
              </option>
            </select>
            <p id="ai_status" className="help" data-testid="ai-status">
              {config && (aiReady ? `${t("aiReady")} (${config.ai.model})` : `${t("aiUnavailable")} ${config.ai.missing.join("; ")}`)}
            </p>
          </div>
          <div className="field">
            <label htmlFor="max_steps">{t("maxSteps")}</label>
            <input id="max_steps" type="number" min={1} max={config?.limits.max_steps ?? 60} required
              value={form.max_steps} onChange={(e) => setForm({ ...form, max_steps: Number(e.target.value) })} />
          </div>
          <div className="field">
            <label htmlFor="max_seconds">{t("maxSeconds")}</label>
            <input id="max_seconds" type="number" min={10} max={config?.limits.max_seconds ?? 600} required
              value={form.max_seconds} onChange={(e) => setForm({ ...form, max_seconds: Number(e.target.value) })} />
          </div>
          <div className="field">
            <label htmlFor="max_ai_cost_usd">{t("maxAiCost")}</label>
            <input id="max_ai_cost_usd" type="number" min={0} step={0.01} max={config?.limits.max_ai_cost_usd ?? 1}
              disabled={form.planner !== "ai"} value={form.max_ai_cost_usd}
              onChange={(e) => setForm({ ...form, max_ai_cost_usd: Number(e.target.value) })} />
          </div>
          <div className="field wide">
            <div className="check">
              <input id="authorization_confirmed" type="checkbox" required checked={form.authorization_confirmed}
                onChange={(e) => setForm({ ...form, authorization_confirmed: e.target.checked })} />
              <label htmlFor="authorization_confirmed">{t("authorize")}</label>
            </div>
          </div>
        </div>
        <p id="limits-note" className="help">
          {t("limitsNote")}
        </p>
        {submitError && (
          <p className="alert" role="alert" data-testid="submit-error">
            {submitError}
            {needsBilling && (
              <>
                {" "}
                <Link href="/billing" data-testid="go-billing">
                  {t("goBilling")}
                </Link>
              </>
            )}
            {needsDomain && (
              <>
                {" "}
                <Link href="/domains" data-testid="go-domains">
                  {t("verifyFirst")}
                </Link>
              </>
            )}
          </p>
        )}
        <div className="toolbar" style={{ marginBlockStart: 12 }}>
          <button type="submit" className="button" disabled={busy}>
            {busy ? t("starting") : t("start")}
          </button>
        </div>
      </form>

    </>
  );
}
