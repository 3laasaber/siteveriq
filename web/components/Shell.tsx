"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { usePrefs } from "@/lib/prefs";
import { DayNightSwitch } from "./DayNightSwitch";

const ICONS: Record<string, ReactNode> = {
  overview: <path d="M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-4H4zM14 4v4h6V4z" />,
  runs: <path d="M4 6h16M4 12h10M4 18h7M17 15l3 3-3 3" />,
  newRun: <path d="M12 5v14M5 12h14" />,
  settings: <path d="M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM4 12h2M18 12h2M12 4v2M12 18v2M6.3 6.3l1.4 1.4M16.3 16.3l1.4 1.4M6.3 17.7l1.4-1.4M16.3 7.7l1.4-1.4" />,
};

const NAV = [
  { href: "/", key: "overview" },
  { href: "/runs", key: "runs" },
  { href: "/runs/new", key: "newRun" },
  { href: "/settings", key: "settings" },
];

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  if (href === "/runs") return pathname === "/runs" || (pathname.startsWith("/runs/") && pathname !== "/runs/new");
  return pathname === href;
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { t, lang, set } = usePrefs();
  return (
    <>
      <a className="skip" href="#main">
        {t("skip")}
      </a>
      <div className="shell">
        <nav className="rail" aria-label={t("mainNav")}>
          <div className="rail-inner">
            <Link href="/" className="rail-brand">
              SV<span className="visually-hidden"> {t("appName")}</span>
            </Link>
            {NAV.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className="nav-link"
                aria-current={isActive(pathname, item.href) ? "page" : undefined}
                data-testid={`nav-${item.key}`}
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  {ICONS[item.key]}
                </svg>
                <span className="nav-label">{t(item.key)}</span>
              </Link>
            ))}
            <span className="rail-spacer" />
          </div>
        </nav>
        <div className="content">
          <header className="topbar">
            <div className="title">
              <span className="brandline">{t("appName")}</span>
              <span className="muted" style={{ fontSize: "0.85rem" }}>
                {t("tagline")}
              </span>
            </div>
            <div className="topbar-actions">
              <button
                type="button"
                className="lang-toggle"
                lang={lang === "ar" ? "en" : "ar"}
                onClick={() => set({ lang: lang === "ar" ? "en" : "ar" })}
                data-testid="lang-toggle"
              >
                {lang === "ar" ? "EN" : "ع"}
                <span className="visually-hidden"> — {t("switchLanguage")}</span>
              </button>
              <DayNightSwitch />
            </div>
          </header>
          <main id="main" tabIndex={-1} className="page">
            {children}
          </main>
        </div>
      </div>
    </>
  );
}
