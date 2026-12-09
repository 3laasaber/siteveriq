"use client";

import Link from "next/link";
import { usePrefs, type Theme } from "@/lib/prefs";

export function Header() {
  const { lang, setLang, theme, setTheme, t } = usePrefs();
  return (
    <>
      <a className="skip" href="#main">
        {t("skip")}
      </a>
      <header className="topbar">
        <div className="brand">
          <Link href="/">{t("appName")}</Link>
          <span className="tagline">{t("tagline")}</span>
        </div>
        <div className="prefs">
          <label>
            <span>{t("language")}</span>
            <select value={lang} onChange={(e) => setLang(e.target.value === "ar" ? "ar" : "en")} data-testid="lang-select">
              <option value="en">English</option>
              <option value="ar">العربية</option>
            </select>
          </label>
          <label>
            <span>{t("theme")}</span>
            <select value={theme} onChange={(e) => setTheme(e.target.value as Theme)} data-testid="theme-select">
              <option value="system">{t("themeSystem")}</option>
              <option value="light">{t("themeLight")}</option>
              <option value="dark">{t("themeDark")}</option>
            </select>
          </label>
        </div>
      </header>
    </>
  );
}
