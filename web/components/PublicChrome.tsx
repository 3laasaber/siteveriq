"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { COPY } from "@/app/welcome/copy";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { DayNightSwitch } from "./DayNightSwitch";
import { IronEyeMark } from "./IronEyeMark";
import { LangToggle } from "./Shell";
import "@/app/welcome/landing.css";

/** Header and footer shared by the landing, price and legal pages. */
export function PublicChrome({ children }: { children: ReactNode }) {
  const { t, lang } = usePrefs();
  const { status } = useSession();
  const c = COPY[lang];
  return (
    <div className="lp">
      <a className="skip" href="#lp-main">{t("skip")}</a>
      <header className="lp-top">
        <Link href="/welcome" className="lp-brand">
          <IronEyeMark size={32} />
          <span>{t("appName")}</span>
        </Link>
        <nav className="lp-nav" aria-label={t("mainNav")}>
          <Link href="/welcome#demo">{c.navDemo}</Link>
          <Link href="/welcome#does">{c.navDoes}</Link>
          <Link href="/pricing">{c.navPrices}</Link>
          <Link href="/welcome#faq">{c.navFaq}</Link>
        </nav>
        <div className="lp-actions">
          <LangToggle />
          <DayNightSwitch />
          {status === "authed" ? (
            <Link className="button small" href="/" data-testid="lp-open">{c.open}</Link>
          ) : (
            <Link className="button small" href="/login" data-testid="lp-signin">{c.signIn}</Link>
          )}
        </div>
      </header>
      <main id="lp-main" tabIndex={-1}>{children}</main>
      <footer className="lp-footer">
        <nav aria-label={t("appName")}>
          <Link href="/pricing">{t("pricing")}</Link>
          <Link href="/terms">{t("legal.terms")}</Link>
          <Link href="/privacy">{t("legal.privacy")}</Link>
          <Link href="/refunds">{t("legal.refunds")}</Link>
        </nav>
        <p>{c.footer}</p>
      </footer>
    </div>
  );
}
