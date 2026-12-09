"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { usePrefs } from "@/lib/prefs";
import { DayNightSwitch } from "./DayNightSwitch";
import { Icon } from "./Icon";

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

/** One page header per route: title + lead live in the same row as the global controls. */
function pageHeading(pathname: string): { title: string; lead: string } {
  if (pathname === "/") return { title: "overviewTitle", lead: "overviewLead" };
  if (pathname === "/runs") return { title: "recentRuns", lead: "runsLead" };
  if (pathname === "/runs/new") return { title: "newRun", lead: "newRunLead" };
  if (pathname.startsWith("/runs/")) return { title: "runDetail", lead: "runDetailLead" };
  if (pathname === "/settings") return { title: "settings", lead: "savedLocally" };
  return { title: "appName", lead: "tagline" };
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { t, lang, set } = usePrefs();
  const heading = pageHeading(pathname);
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
                <Icon name={item.key} size={22} />
                <span className="nav-label">{t(item.key)}</span>
              </Link>
            ))}
          </div>
        </nav>
        <div className="content">
          <header className="appbar">
            <div className="appbar-title">
              <Link href="/" className="appbar-brand">
                <span className="brand-mark" aria-hidden="true">
                  SV
                </span>
                <span className="brand-name">{t("appName")}</span>
              </Link>
              <h1>{t(heading.title)}</h1>
              <p className="lead">{t(heading.lead)}</p>
            </div>
            <div className="appbar-actions">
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
