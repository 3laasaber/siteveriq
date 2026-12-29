"use client";

import { ComputersCard } from "@/components/Computers";
import { ServicesCard } from "@/components/Services";
import { useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type AIStatus, type AssistantModels } from "@/lib/api";
import { formatNumber, formatPercent, formatTime, formatUsd } from "../ui";
import { useSession } from "@/lib/session";
import { checkAccent } from "@/lib/contrast";
import { DayNightSwitch } from "@/components/DayNightSwitch";
import { usePrefs, type Motion } from "@/lib/prefs";
import { APPEARANCES, PALETTES, SURFACES, type Appearance, type Palette } from "@/lib/themes";

const PALETTE_SWATCH: Record<Palette, string> = { owl: "#ffb01f", ironeye: "#0a5c8a", forest: "#1f5c45", standard: "#2446c7", enterprise: "#0b4a8b" };

function AccentField({ which }: { which: "accentLight" | "accentDark" }) {
  const prefs = usePrefs();
  const { t, palette } = prefs;
  const current = prefs[which];
  const [draft, setDraft] = useState(current ?? (which === "accentLight" ? "#1f5c45" : "#8fe0b4"));
  const surfaces = which === "accentLight" ? [SURFACES[palette].light] : [SURFACES[palette].dark, SURFACES[palette].oled];
  const checks = surfaces.map((s) => checkAccent(draft, s));
  const ok = checks.every((c) => c.ok);
  const id = `${which}-input`;
  return (
    <div className="field">
      <label htmlFor={id}>{t(which)}</label>
      <div className="toolbar" style={{ margin: 0 }}>
        <input
          id={id}
          type="color"
          value={draft}
          onChange={(e) => {
            const v = e.target.value.toLowerCase();
            setDraft(v);
            const pass = surfaces.every((s) => checkAccent(v, s).ok);
            prefs.set({ [which]: pass ? v : null });
          }}
          style={{ width: 56, height: 44, padding: 2, borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface-2)" }}
          aria-describedby={`${id}-status`}
          data-testid={`${which}-input`}
        />
        <code dir="ltr">{draft}</code>
        <button type="button" className="button secondary" onClick={() => prefs.set({ [which]: null })}>
          {t("resetAccent")}
        </button>
      </div>
      <p id={`${id}-status`} className="help" role="status" data-testid={`${which}-status`} data-ok={ok}>
        {ok ? t("accentApplied") : t("accentRejected")} — {t("contrast")}{" "}
        {checks.map((c) => `${c.onSurface.toFixed(2)}:1 / ${c.onAccent.toFixed(2)}:1`).join(" · ")}
      </p>
    </div>
  );
}

function AccountCard() {
  const { t } = usePrefs();
  const { me, signOut } = useSession();
  if (!me) return null;
  return (
    <section className="card span-5" style={{ ["--i" as string]: 4 }} aria-labelledby="account-h">
      <h2 id="account-h">{t("account")}</h2>
      <dl className="account-list">
        <dt>{t("yourName")}</dt>
        <dd>{me.user.display_name}</dd>
        <dt>{t("email")}</dt>
        <dd dir="ltr" data-testid="account-email">{me.user.email}</dd>
        <dt>{t("orgName")}</dt>
        <dd>{me.org.name}</dd>
        <dt>{t("role")}</dt>
        <dd data-testid="account-role">{t(`role.${me.org.role}`)}</dd>
      </dl>
      <button type="button" className="button secondary" onClick={() => void signOut()}>
        {t("signOut")}
      </button>
    </section>
  );
}

function DataCard() {
  const { t } = usePrefs();
  const { me } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (!me) return null;
  async function remove(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.deleteAccount(String(new FormData(e.currentTarget).get("password") ?? ""));
      window.location.assign("/welcome"); // a full load drops everything held in memory
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
      setBusy(false);
    }
  }
  return (
    <section className="card span-12 danger-zone" style={{ gridColumn: "1 / -1" }} aria-labelledby="data-h">
      <h2 id="data-h">{t("yourData")}</h2>
      <p className="help" style={{ marginBottom: 12 }}>{t("yourDataLead")}</p>
      {me.org.role === "owner" && (
        <a className="button secondary" href={api.exportUrl} download data-testid="export-data">{t("exportData")}</a>
      )}
      <details style={{ marginTop: 16 }} data-testid="delete-account">
        <summary>{t("deleteAccount")}</summary>
        <p>{t("deleteAccountLead")}</p>
        {error && <p className="alert" role="alert">{error}</p>}
        <form onSubmit={remove} className="field" style={{ maxWidth: 360 }}>
          <label htmlFor="delete-password">{t("password")}</label>
          <input id="delete-password" name="password" type="password" autoComplete="current-password" required maxLength={256} dir="ltr" />
          <button className="button danger" type="submit" disabled={busy}>{busy ? t("pleaseWait") : t("deleteConfirm")}</button>
        </form>
      </details>
    </section>
  );
}

function LogoField() {
  const { t } = usePrefs();
  const { me, refresh } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const logo = me?.org.logo ?? null;

  async function change(file: File | null) {
    setError(null);
    setBusy(true);
    try {
      if (file) await api.uploadLogo(file);
      else await api.deleteLogo();
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("apiDown"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="field">
      <span className="field-label">{t("logo")}</span>
      <div className="logo-row">
        <div className="logo-preview" data-testid="logo-preview">
          {logo ? <img src={api.logoUrl(logo)} alt={`${me?.org.name} ${t("logoAlt")}`} /> : <span aria-hidden="true">SV</span>}
        </div>
        <label className="button secondary small file-button">
          {busy ? t("pleaseWait") : t("uploadLogo")}
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp"
            className="visually-hidden"
            data-testid="logo-input"
            aria-describedby="logo-help"
            disabled={busy}
            onChange={(e) => {
              const f = e.target.files?.[0] ?? null;
              e.target.value = "";
              if (f) void change(f);
            }}
          />
        </label>
        {logo && (
          <button type="button" className="button danger small" onClick={() => change(null)} disabled={busy}>
            {t("removeLogo")}
          </button>
        )}
      </div>
      <p id="logo-help" className="help">
        {t("logoHelp")}
      </p>
      {error && (
        <p className="alert" role="alert" data-testid="logo-error">
          {error}
        </p>
      )}
    </div>
  );
}

/** Organization branding used by shared HTML reports. The server re-validates every field and the contrast rule. */
function BrandingCard() {
  const { t } = usePrefs();
  const { me, refresh } = useSession();
  const org = me?.org;
  const canEdit = org?.role === "owner" || org?.role === "admin";
  const [accent, setAccent] = useState<string>(org?.brand_accent ?? "#1f5c45");
  const [useAccent, setUseAccent] = useState<boolean>(!!org?.brand_accent);
  const [status, setStatus] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  if (!org) return null;
  const check = checkAccent(accent, "#ffffff");

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setStatus(null);
    try {
      await api.updateOrg({
        name: String(f.get("org_name") ?? ""),
        report_footer: String(f.get("report_footer") ?? ""),
        white_label: f.get("white_label") === "on",
        ...(useAccent ? { brand_accent: accent } : { clear_brand_accent: true }),
      });
      await refresh();
      setStatus({ kind: "ok", text: t("saved") });
    } catch (err) {
      setStatus({ kind: "error", text: err instanceof ApiError ? err.message : t("apiDown") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card span-7" style={{ ["--i" as string]: 5 }} aria-labelledby="branding-h">
      <h2 id="branding-h">{t("branding")}</h2>
      <p className="help">{t("brandingHelp")}</p>
      {!canEdit ? (
        <p className="notice" data-testid="branding-readonly">{t("adminOnly")}</p>
      ) : (
        <form onSubmit={submit} className="auth-form" data-testid="branding-form">
          <div className="field">
            <label htmlFor="brand-org-name">{t("orgName")}</label>
            <input id="brand-org-name" name="org_name" type="text" required maxLength={80} defaultValue={org.name} />
          </div>
          <div className="field">
            <label className="check">
              <input type="checkbox" checked={useAccent} onChange={(e) => setUseAccent(e.target.checked)} data-testid="brand-accent-toggle" />
              {t("brandAccent")}
            </label>
            {useAccent && (
              <div className="toolbar" style={{ margin: 0 }}>
                <input
                  aria-label={t("brandAccent")}
                  type="color"
                  value={accent}
                  onChange={(e) => setAccent(e.target.value.toLowerCase())}
                  style={{ width: 56, height: 44, padding: 2, borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface-2)" }}
                  aria-describedby="brand-accent-status"
                  data-testid="brand-accent-input"
                />
                <code dir="ltr">{accent}</code>
              </div>
            )}
            {useAccent && (
              <p id="brand-accent-status" className="help" data-ok={check.ok}>
                {check.ok ? t("accentApplied") : t("accentRejected")} — {t("contrast")} {check.onSurface.toFixed(2)}:1 / {check.onAccent.toFixed(2)}:1
              </p>
            )}
          </div>
          <LogoField />
          <div className="field">
            <label htmlFor="report_footer">{t("reportFooter")}</label>
            <input id="report_footer" name="report_footer" type="text" maxLength={200} defaultValue={org.report_footer} />
          </div>
          <label className="check">
            <input type="checkbox" name="white_label" defaultChecked={org.white_label} data-testid="white-label" />
            {t("whiteLabel")}
          </label>
          <div>
            <button type="submit" className="button" disabled={busy || (useAccent && !check.ok)} data-testid="branding-save">
              {busy ? t("pleaseWait") : t("save")}
            </button>
          </div>
          {status && (
            <p className={status.kind === "ok" ? "help" : "alert"} role={status.kind === "ok" ? "status" : "alert"} data-testid="branding-status">
              {status.text}
            </p>
          )}
        </form>
      )}
    </section>
  );
}

/** Which model answers in the assistant, for the whole organization. */
function ModelCard() {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const [data, setData] = useState<AssistantModels | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const isAdmin = me?.org.role === "owner" || me?.org.role === "admin";
  useEffect(() => {
    if (isAdmin) api.assistantModels().then(setData, () => setNote({ ok: false, text: t("apiDown") }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAdmin]);
  if (!isAdmin) return null;

  async function choose(choice: string) {
    setBusy(true);
    setNote(null);
    try {
      setData(await api.chooseModel(choice || null));
      setNote({ ok: true, text: t("saved") });
    } catch (e) {
      setNote({ ok: false, text: e instanceof ApiError ? e.message : t("apiDown") });
    } finally {
      setBusy(false);
    }
  }

  function label(o: AssistantModels["options"][number]): string {
    if (o.provider === "none") return t("model.none");
    if (o.provider === "anthropic") return `${o.name} (${t("model.paid")})`;
    const size = o.bytes ? `${formatNumber(Math.round(o.bytes / 1e8) / 10, lang)} GB` : "";
    return [o.name, o.parameters, o.compression, size].filter(Boolean).join(" · ");
  }

  const missing = data?.choice && !data.options.some((o) => o.id === data.choice);
  const gpu = data?.processor?.gpu_percent;
  return (
    <section className="card span-12" style={{ ["--i" as string]: 6, gridColumn: "1 / -1" }} aria-labelledby="model-h" data-testid="model-card">
      <div className="card-head">
        <h2 id="model-h">{t("model.title")}</h2>
        {data && <span className={`badge ${data.status.ready ? "ok" : "pending"}`}>{t(data.status.ready ? "ai.ready" : "ai.builtin")}</span>}
      </div>
      <p className="help">{t("model.lead")}</p>
      {data && (
        <div className="field">
          <label htmlFor="model-choice">{t("ai.model")}</label>
          <select id="model-choice" value={data.choice ?? ""} disabled={busy} onChange={(e) => choose(e.target.value)}>
            <option value="">{t("model.default").replace("{model}", data.default ?? t("ai.builtin"))}</option>
            {missing && <option value={data.choice!}>{data.choice!.replace("ollama:", "")} ({t("model.missing")})</option>}
            {data.options.map((o) => <option key={o.id} value={o.id}>{label(o)}</option>)}
          </select>
          <p className="help" data-testid="model-processor">
            {gpu === undefined ? t("model.idle") : gpu === 0 ? t("model.cpu") : gpu === 100 ? t("model.gpu") : t("model.mixed").replace("{n}", formatPercent(gpu, lang))}
          </p>
          <p className="help">{t("model.add")}</p>
        </div>
      )}
      {note && <p className={note.ok ? "help" : "alert"} role={note.ok ? "status" : "alert"} data-testid="model-note">{note.text}</p>}
    </section>
  );
}

function AICard() {
  const { t, lang } = usePrefs();
  const { me } = useSession();
  const [s, setS] = useState<AIStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isAdmin = me?.org.role === "owner" || me?.org.role === "admin";
  useEffect(() => {
    if (isAdmin) api.aiStatus().then(setS, () => setError(t("apiDown")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAdmin]);
  if (!isAdmin) return null;
  async function check() {
    setBusy(true);
    setError(null);
    try {
      setS(await api.aiCheck());
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("apiDown"));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="card span-12" style={{ ["--i" as string]: 6, gridColumn: "1 / -1" }} aria-labelledby="ai-h" data-testid="ai-card">
      <div className="card-head">
        <h2 id="ai-h">{t("ai.title")}</h2>
        {s && (
          <span className={`badge ${s.configured ? "ok" : "pending"}`} data-testid="ai-state">
            {s.configured ? t("ai.ready") : t("ai.off")}
          </span>
        )}
      </div>
      <p className="help">{t("ai.keyNote")}</p>
      {s && (
        <dl className="monitor-facts">
          <div>
            <dt>{t("ai.provider")}</dt>
            <dd dir="ltr">{s.provider}</dd>
          </div>
          <div>
            <dt>{t("ai.model")}</dt>
            <dd dir="ltr">{s.model}</dd>
          </div>
          <div>
            <dt>{t("ai.effort")}</dt>
            <dd dir="ltr">{s.effort}</dd>
          </div>
          <div>
            <dt>{t("ai.keySource")}</dt>
            <dd data-testid="ai-key-source">{t(`ai.key.${s.key_source}`)}</dd>
          </div>
          <div>
            <dt>{t("ai.price")}</dt>
            <dd>
              {s.price_in_per_mtok === null ? "—" : `${formatUsd(s.price_in_per_mtok, lang)} / ${formatUsd(s.price_out_per_mtok ?? 0, lang)}`}
            </dd>
          </div>
          <div>
            <dt>{t("ai.runCap")}</dt>
            <dd>{formatUsd(s.max_ai_cost_per_run_usd, lang)}</dd>
          </div>
          <div>
            <dt>{t("ai.planBudget")}</dt>
            <dd>
              {formatUsd(s.plan_ai_left_usd, lang)} / {formatUsd(s.plan_ai_budget_usd, lang)}
            </dd>
          </div>
        </dl>
      )}
      {s && s.missing.length > 0 && (
        <div className="notice" data-testid="ai-missing">
          <p style={{ margin: 0 }}>{t("ai.missing")}</p>
          <ul dir="ltr">
            {s.missing.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </div>
      )}
      {s?.last_check && (
        <p className={s.last_check.ok ? "notice" : "alert"} role="status" data-testid="ai-check-result">
          {formatTime(s.last_check.at, lang)} — {t(`ai.reason.${s.last_check.reason}`)}
        </p>
      )}
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
      {me?.org.role === "owner" && (
        <button type="button" className="button secondary" disabled={busy} onClick={check} data-testid="ai-check">
          {busy ? t("pleaseWait") : t("ai.check")}
        </button>
      )}
    </section>
  );
}

export default function SettingsPage() {
  const { t, palette, appearance, motion, lang, set } = usePrefs();
  return (
    <>
      <div className="bento enter">
        <section className="card span-12 preview-card" style={{ ["--i" as string]: 0 }} aria-labelledby="preview-h">
          <div>
            <h2 id="preview-h">{t("appearancePreview")}</h2>
            <p className="help">{t(`appearance.${appearance}`)}</p>
          </div>
          <DayNightSwitch size="lg" testId="daynight-preview" />
        </section>
        <section className="card span-7" style={{ ["--i" as string]: 1 }}>
          <fieldset className="segmented" style={{ display: "grid", gap: 10 }}>
            <legend style={{ marginBottom: 8 }}>{t("palette")}</legend>
            <div className="segmented">
              {PALETTES.map((p) => (
                <label key={p}>
                  <input type="radio" name="palette" value={p} checked={palette === p} onChange={() => set({ palette: p as Palette })} />
                  <span className="swatch" style={{ background: PALETTE_SWATCH[p] }} aria-hidden="true" />
                  {t(`palette.${p}`)}
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset className="segmented" style={{ display: "grid", gap: 10, marginTop: 18 }}>
            <legend style={{ marginBottom: 8 }}>{t("appearance")}</legend>
            <div className="segmented">
              {APPEARANCES.map((a) => (
                <label key={a}>
                  <input type="radio" name="appearance" value={a} checked={appearance === a} onChange={() => set({ appearance: a as Appearance })} data-testid={`appearance-${a}`} />
                  {t(`appearance.${a}`)}
                </label>
              ))}
            </div>
          </fieldset>
        </section>
        <section className="card span-5" style={{ ["--i" as string]: 2 }}>
          <fieldset className="segmented" style={{ display: "grid", gap: 10 }}>
            <legend style={{ marginBottom: 8 }}>{t("language")}</legend>
            <div className="segmented">
              <label lang="en">
                <input type="radio" name="lang" checked={lang === "en"} onChange={() => set({ lang: "en" })} />
                English
              </label>
              <label lang="ar">
                <input type="radio" name="lang" checked={lang === "ar"} onChange={() => set({ lang: "ar" })} />
                العربية
              </label>
            </div>
          </fieldset>
          <fieldset className="segmented" style={{ display: "grid", gap: 10, marginTop: 18 }}>
            <legend style={{ marginBottom: 8 }}>{t("motionPref")}</legend>
            <div className="segmented">
              {(["system", "reduce"] as Motion[]).map((m) => (
                <label key={m}>
                  <input type="radio" name="motion" checked={motion === m} onChange={() => set({ motion: m })} data-testid={`motion-${m}`} />
                  {t(`motion.${m}`)}
                </label>
              ))}
            </div>
          </fieldset>
        </section>
        <section className="card span-12" style={{ ["--i" as string]: 3, gridColumn: "1 / -1" }}>
          <h2>{t("accent")}</h2>
          <p className="help" style={{ marginBottom: 12 }}>
            {t("accentHelp")}
          </p>
          <div className="form-grid">
            <AccentField which="accentLight" />
            <AccentField which="accentDark" />
          </div>
        </section>
        <ServicesCard />
        <AccountCard />
        <BrandingCard />
        <ComputersCard />
        <ModelCard />
        <AICard />
        <DataCard />
      </div>
    </>
  );
}
