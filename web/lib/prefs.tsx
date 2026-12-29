"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { checkAccent } from "./contrast";
import { translate, type Lang } from "./i18n";
import { APPEARANCES, PALETTES, SURFACES, resolveAppearance, type Appearance, type Palette } from "./themes";

export type Motion = "system" | "reduce";

export type PrefsState = {
  lang: Lang;
  palette: Palette;
  appearance: Appearance;
  accentLight: string | null; // custom accent for light surfaces
  accentDark: string | null; // custom accent for dark/OLED surfaces
  motion: Motion;
};

export const DEFAULT_PREFS: PrefsState = {
  lang: "en",
  palette: "owl",
  appearance: "system",
  accentLight: null,
  accentDark: null,
  motion: "system",
};

const STORAGE_KEY = "sv-prefs-v1";
const ACCENT_KEY = "sv-accent-v1"; // the last accent that passed the contrast check, and what it was checked for

type Prefs = PrefsState & {
  set: (patch: Partial<PrefsState>) => void;
  t: (key: string) => string;
  /** Effective light/dark state after resolving "system". */
  isDark: boolean;
};

const PrefsContext = createContext<Prefs | null>(null);

export function sanitize(raw: unknown): PrefsState {
  const p = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
  const hex = (v: unknown) => (typeof v === "string" && /^#[0-9a-f]{6}$/i.test(v) ? v.toLowerCase() : null);
  return {
    lang: p.lang === "ar" ? "ar" : "en",
    palette: PALETTES.includes(p.palette as Palette) ? (p.palette as Palette) : DEFAULT_PREFS.palette,
    appearance: APPEARANCES.includes(p.appearance as Appearance) ? (p.appearance as Appearance) : "system",
    accentLight: hex(p.accentLight),
    accentDark: hex(p.accentDark),
    motion: p.motion === "reduce" ? "reduce" : "system",
  };
}

function prefersDark(): boolean {
  return typeof matchMedia !== "undefined" && matchMedia("(prefers-color-scheme: dark)").matches;
}

/** Apply preferences to <html>. Custom accents are applied only if they pass WCAG AA. */
export function applyPrefs(p: PrefsState): void {
  const html = document.documentElement;
  const resolved = resolveAppearance(p.appearance, prefersDark());
  html.lang = p.lang;
  html.dir = p.lang === "ar" ? "rtl" : "ltr";
  html.dataset.palette = p.palette;
  html.dataset.appearance = resolved;
  html.dataset.motion = p.motion;
  const accent = resolved === "light" ? p.accentLight : p.accentDark;
  const check = accent ? checkAccent(accent, SURFACES[p.palette][resolved]) : null;
  if (accent && check?.ok) {
    html.style.setProperty("--accent", accent);
    html.style.setProperty("--accent-text", check.text);
    try {
      localStorage.setItem(ACCENT_KEY, JSON.stringify([`${p.palette}|${resolved}|${accent}`, check.text]));
    } catch {
      /* without storage the accent appears once the page is ready */
    }
  } else {
    html.style.removeProperty("--accent");
    html.style.removeProperty("--accent-text");
  }
}

export function PrefsProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<PrefsState>(DEFAULT_PREFS);
  const [dark, setDark] = useState(false);

  useEffect(() => {
    let loaded = DEFAULT_PREFS;
    try {
      const stored = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null");
      loaded = sanitize(stored);
      // First visit: follow the browser's language (same rule as prefsBootScript).
      if (!stored?.lang && /^ar/i.test(navigator.language)) loaded = { ...loaded, lang: "ar" };
    } catch {
      /* corrupted storage falls back to defaults */
    }
    setState(loaded);
    applyPrefs(loaded);
    setDark(resolveAppearance(loaded.appearance, prefersDark()) !== "light");
    const mq = matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => {
      const cur = sanitize(JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null"));
      applyPrefs(cur);
      setDark(resolveAppearance(cur.appearance, mq.matches) !== "light");
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  const set = useCallback((patch: Partial<PrefsState>) => {
    setState((prev) => {
      const next = sanitize({ ...prev, ...patch });
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        /* storage may be unavailable (private mode); still apply for this session */
      }
      applyPrefs(next);
      setDark(resolveAppearance(next.appearance, prefersDark()) !== "light");
      return next;
    });
  }, []);

  const t = useCallback((key: string) => translate(state.lang, key), [state.lang]);

  return <PrefsContext.Provider value={{ ...state, set, t, isDark: dark }}>{children}</PrefsContext.Provider>;
}

export function usePrefs(): Prefs {
  const ctx = useContext(PrefsContext);
  if (!ctx) throw new Error("usePrefs outside PrefsProvider");
  return ctx;
}

// Runs before first paint: language, direction, palette, appearance and an accent that was already checked never flash.
// Custom accents are re-validated by applyPrefs after hydration.
export const prefsBootScript = `(function(){try{var p=JSON.parse(localStorage.getItem('${STORAGE_KEY}')||'{}')||{};var h=document.documentElement;var l=p.lang==='ar'||(!p.lang&&/^ar/i.test(navigator.language))?'ar':'en';h.lang=l;h.dir=l==='ar'?'rtl':'ltr';var pal=['owl','ironeye','forest','standard','enterprise'].indexOf(p.palette)>=0?p.palette:'owl';h.dataset.palette=pal;var a=p.appearance;if(a!=='light'&&a!=='dark'&&a!=='oled'){a=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';}h.dataset.appearance=a;h.dataset.motion=p.motion==='reduce'?'reduce':'system';var c=a==='light'?p.accentLight:p.accentDark;var k=JSON.parse(localStorage.getItem('${ACCENT_KEY}')||'[]');if(c&&k[0]===pal+'|'+a+'|'+c&&/^#[0-9a-f]{6}$/i.test(c)){h.style.setProperty('--accent',c);h.style.setProperty('--accent-text',k[1]);}}catch(e){}})();`;
