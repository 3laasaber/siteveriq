"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { DayNightSwitch } from "./DayNightSwitch";
import { Icon } from "./Icon";

/** Signed-out pages: a signed-in visitor is sent on to the app. */
const PUBLIC = new Set(["/login", "/register", "/forgot-password", "/reset-password"]);
/** Pages opened from emailed links: they work signed in or out. */
const OPEN = new Set(["/verify-email", "/invite"]);

const NAV = [
  { href: "/", key: "overview" },
  { href: "/runs", key: "runs" },
  { href: "/runs/new", key: "newRun" },
  { href: "/domains", key: "domains" },
  { href: "/team", key: "team" },
  { href: "/billing", key: "billing" },
  { href: "/settings", key: "settings" },
];

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  if (href === "/runs") return pathname === "/runs" || (pathname.startsWith("/runs/") && pathname !== "/runs/new");
  if (href === "/billing") return pathname.startsWith("/billing");
  return pathname === href;
}

/** One page header per route: title + lead live in the same row as the global controls. */
function pageHeading(pathname: string): { title: string; lead: string } {
  if (pathname === "/") return { title: "overviewTitle", lead: "overviewLead" };
  if (pathname === "/runs") return { title: "recentRuns", lead: "runsLead" };
  if (pathname === "/runs/new") return { title: "newRun", lead: "newRunLead" };
  if (pathname.startsWith("/runs/")) return { title: "runDetail", lead: "runDetailLead" };
  if (pathname === "/settings") return { title: "settings", lead: "settingsLead" };
  if (pathname === "/domains") return { title: "domains", lead: "domainsLead" };
  if (pathname === "/team") return { title: "team", lead: "teamLead" };
  if (pathname.startsWith("/billing")) return { title: "billing", lead: "billingLead" };
  return { title: "appName", lead: "tagline" };
}

function LangToggle() {
  const { t, lang, set } = usePrefs();
  return (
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
  );
}

/** Sign-in and sign-up: same tokens and controls, no navigation. */
function PublicLayout({ children }: { children: ReactNode }) {
  const { t } = usePrefs();
  return (
    <>
      <a className="skip" href="#main">
        {t("skip")}
      </a>
      <div className="auth-shell">
        <header className="auth-top">
          <span className="appbar-brand auth-brand">
            <span className="brand-mark" aria-hidden="true">
              SV
            </span>
            <span className="brand-name">{t("appName")}</span>
          </span>
          <div className="appbar-actions">
            <LangToggle />
            <DayNightSwitch />
          </div>
        </header>
        <main id="main" tabIndex={-1} className="auth-main">
          {children}
        </main>
      </div>
    </>
  );
}

function OrgSwitcher() {
  const { t } = usePrefs();
  const { me, signedIn } = useSession();
  const router = useRouter();
  if (!me) return null;
  if (me.orgs.length < 2) {
    return (
      <span className="org-chip" data-testid="org-name" title={me.user.email}>
        {me.org.name}
      </span>
    );
  }
  return (
    <label className="org-chip org-select">
      <span className="visually-hidden">{t("switchOrg")}</span>
      <select
        value={me.org.id}
        data-testid="org-switch"
        onChange={async (e) => {
          const next = await api.switchOrg(e.target.value);
          signedIn(next);
          router.push("/");
        }}
      >
        {me.orgs.map((o) => (
          <option key={o.id} value={o.id}>
            {o.name}
          </option>
        ))}
      </select>
    </label>
  );
}

function VerifyBanner() {
  const { t } = usePrefs();
  const [state, setState] = useState<"idle" | "sent" | "error">("idle");
  const [msg, setMsg] = useState("");
  return (
    <div className="notice verify-banner" role="status" data-testid="verify-banner">
      <span>{t("verifyBanner")}</span>
      {state === "sent" ? (
        <span>{t("resent")}</span>
      ) : (
        <button
          type="button"
          className="button secondary small"
          onClick={() =>
            api.resendVerification().then(
              () => setState("sent"),
              (err: Error) => {
                setState("error");
                setMsg(err.message);
              },
            )
          }
        >
          {t("resend")}
        </button>
      )}
      {state === "error" && <span>{msg}</span>}
    </div>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { t } = usePrefs();
  const { status, me, signOut, refresh } = useSession();
  const isPublic = PUBLIC.has(pathname);
  const isOpen = OPEN.has(pathname);
  const heading = pageHeading(pathname);

  useEffect(() => {
    if (isOpen) return;
    if (status === "anon" && !isPublic) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    } else if (status === "authed" && isPublic) {
      const next = new URLSearchParams(window.location.search).get("next");
      // Only same-site paths: never redirect to another origin after sign-in.
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/");
    }
  }, [status, isPublic, isOpen, pathname, router]);

  if (isPublic || isOpen) return <PublicLayout>{children}</PublicLayout>;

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
                {me?.org.logo ? (
                  <img className="brand-logo" src={api.logoUrl(me.org.logo)} alt="" data-testid="brand-logo" />
                ) : (
                  <span className="brand-mark" aria-hidden="true">
                    SV
                  </span>
                )}
                <span className="brand-name">{me?.org.name ?? t("appName")}</span>
              </Link>
              <h1>{t(heading.title)}</h1>
              <p className="lead">{t(heading.lead)}</p>
            </div>
            <div className="appbar-actions">
              {me && <OrgSwitcher />}
              <LangToggle />
              <DayNightSwitch />
              {me && (
                <button
                  type="button"
                  className="icon-button"
                  onClick={async () => {
                    await signOut();
                    router.replace("/login");
                  }}
                  aria-label={t("signOut")}
                  title={t("signOut")}
                  data-testid="sign-out"
                >
                  <Icon name="signOut" size={18} />
                </button>
              )}
            </div>
          </header>
          <main id="main" tabIndex={-1} className="page">
            {status === "authed" ? (
              <>
                {me && !me.user.email_verified && <VerifyBanner />}
                {children}
              </>
            ) : status === "error" ? (
              <div className="alert" role="alert">
                <p>{t("apiDown")}</p>
                <button type="button" className="button secondary" onClick={() => refresh()}>
                  {t("retry")}
                </button>
              </div>
            ) : (
              <p className="muted" aria-live="polite">
                {t("loading")}
              </p>
            )}
          </main>
        </div>
      </div>
    </>
  );
}
