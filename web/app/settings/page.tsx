"use client";

import { useState } from "react";
import { checkAccent } from "@/lib/contrast";
import { DayNightSwitch } from "@/components/DayNightSwitch";
import { usePrefs, type Motion } from "@/lib/prefs";
import { APPEARANCES, PALETTES, SURFACES, type Appearance, type Palette } from "@/lib/themes";

const PALETTE_SWATCH: Record<Palette, string> = { forest: "#1f5c45", standard: "#2446c7", enterprise: "#0b4a8b" };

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
      </div>
    </>
  );
}
