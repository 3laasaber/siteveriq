"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { translate, type Lang } from "./i18n";

export type Theme = "system" | "light" | "dark";

type Prefs = {
  lang: Lang;
  theme: Theme;
  setLang: (l: Lang) => void;
  setTheme: (t: Theme) => void;
  t: (key: string) => string;
};

const PrefsContext = createContext<Prefs | null>(null);

function apply(lang: Lang, theme: Theme) {
  const html = document.documentElement;
  html.lang = lang;
  html.dir = lang === "ar" ? "rtl" : "ltr";
  html.dataset.theme = theme;
}

export function PrefsProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");
  const [theme, setThemeState] = useState<Theme>("system");

  useEffect(() => {
    const l = localStorage.getItem("sv-lang") === "ar" ? "ar" : "en";
    const stored = localStorage.getItem("sv-theme");
    const th: Theme = stored === "light" || stored === "dark" ? stored : "system";
    setLangState(l);
    setThemeState(th);
    apply(l, th);
  }, []);

  const setLang = useCallback((l: Lang) => {
    localStorage.setItem("sv-lang", l);
    setLangState(l);
    apply(l, (localStorage.getItem("sv-theme") as Theme) || "system");
  }, []);

  const setTheme = useCallback((th: Theme) => {
    localStorage.setItem("sv-theme", th);
    setThemeState(th);
    apply((localStorage.getItem("sv-lang") as Lang) || "en", th);
  }, []);

  const t = useCallback((key: string) => translate(lang, key), [lang]);

  return <PrefsContext.Provider value={{ lang, theme, setLang, setTheme, t }}>{children}</PrefsContext.Provider>;
}

export function usePrefs(): Prefs {
  const ctx = useContext(PrefsContext);
  if (!ctx) throw new Error("usePrefs outside PrefsProvider");
  return ctx;
}

// Runs before first paint so the saved language, direction and theme never flash.
export const prefsBootScript = `(function(){try{var l=localStorage.getItem('sv-lang')==='ar'?'ar':'en';var t=localStorage.getItem('sv-theme');var h=document.documentElement;h.lang=l;h.dir=l==='ar'?'rtl':'ltr';h.dataset.theme=(t==='light'||t==='dark')?t:'system';}catch(e){}})();`;
