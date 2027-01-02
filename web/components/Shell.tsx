"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { ApiError, api } from "@/lib/api";
import { useLocal } from "@/lib/local";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { DayNightSwitch } from "./DayNightSwitch";
import { DemoInboxLink } from "./DemoInboxLink";
import { CommandPalette } from "./CommandPalette";
import { Icon } from "./Icon";
import { IronEyeMark } from "./IronEyeMark";

/** Signed-out pages: a signed-in visitor is sent on to the app. */
const PUBLIC = new Set(["/login", "/register", "/forgot-password", "/reset-password"]);
/** Pages opened from emailed links: they work signed in or out. */
const OPEN = new Set(["/verify-email", "/invite", "/inbox", "/open"]);
/** Pages with their own full layout (the public landing page). */
const LANDING = new Set(["/welcome", "/pricing", "/terms", "/privacy", "/refunds"]);

/** `primary` items stay in the phone bottom bar; the rest move into the "More" sheet there. */
const NAV: { href: string; key: string; primary: boolean; demoOnly?: boolean; operatorOnly?: boolean; localOnly?: boolean; notLocal?: boolean }[] = [
  { href: "/", key: "overview", primary: true },
  { href: "/runs", key: "runs", primary: true },
  { href: "/runs/new", key: "newRun", primary: true },
  { href: "/monitoring", key: "monitoring", primary: true },
  { href: "/assistant", key: "chatbot", primary: false },
  { href: "/dashboard", key: "dashboard", primary: false },
  { href: "/domains", key: "domains", primary: false },
  { href: "/team", key: "team", primary: false, notLocal: true },
  { href: "/billing", key: "billing", primary: false, notLocal: true },
  { href: "/schedules", key: "schedules", primary: false },
  { href: "/assessment", key: "assessment", primary: false },
  { href: "/load", key: "load", primary: false },
  { href: "/audit", key: "audit", primary: false },
  { href: "/demo", key: "demo", primary: false, demoOnly: true },
  { href: "/machine", key: "machine", primary: false, operatorOnly: true },
  { href: "/local", key: "local", primary: false, localOnly: true },
  { href: "/settings", key: "settings", primary: false },
];

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  if (href === "/runs") return pathname === "/runs" || (pathname.startsWith("/runs/") && pathname !== "/runs/new");
  if (href === "/billing") return pathname.startsWith("/billing");
  if (href === "/monitoring") return pathname.startsWith("/monitoring");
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
  if (pathname === "/monitoring") return { title: "monitoring", lead: "monitoringLead" };
  if (pathname === "/monitoring/server") return { title: "serverSetup", lead: "serverSetupLead" };
  if (pathname.startsWith("/monitoring/server/")) return { title: "serverDetail", lead: "serverDetailLead" };
  if (pathname.startsWith("/monitoring/")) return { title: "monitorDetail", lead: "monitorDetailLead" };
  if (pathname === "/assistant") return { title: "chatbot", lead: "chatbotTitleLead" };
  if (pathname === "/dashboard") return { title: "dashboard", lead: "dashboardLead" };
  if (pathname === "/schedules") return { title: "schedules", lead: "schedulesLead" };
  if (pathname === "/machine") return { title: "machine", lead: "machineLead" };
  if (pathname === "/assessment") return { title: "assessment", lead: "assessmentLead" };
  if (pathname === "/load") return { title: "load", lead: "loadLead" };
  if (pathname === "/audit") return { title: "audit", lead: "auditLead" };
  if (pathname === "/local") return { title: "local", lead: "localLead" };
  if (pathname === "/demo") return { title: "demo", lead: "demoLead" };
  return { title: "appName", lead: "tagline" };
}

export function LangToggle() {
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
          <Link href="/welcome" className="appbar-brand auth-brand">
            <span className="brand-mark" aria-hidden="true">
              <IronEyeMark size={20} />
            </span>
            <span className="brand-name">{t("appName")}</span>
          </Link>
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

/** Phones only (hidden by CSS on wider screens): the secondary destinations in a sheet above the bar. */
function MoreMenu({ pathname, nav }: { pathname: string; nav: typeof NAV }) {
  const { t } = usePrefs();
  const [open, setOpen] = useState(false);
  const items = nav.filter((i) => !i.primary);
  const active = items.some((i) => isActive(pathname, i.href));
  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);
  return (
    <div className="nav-more">
      <button
        type="button"
        className="nav-link"
        aria-expanded={open}
        aria-controls="more-sheet"
        data-active={active || undefined}
        onClick={() => setOpen((o) => !o)}
        data-testid="nav-more"
      >
        <Icon name="more" size={22} />
        <span className="nav-label">{t("more")}</span>
      </button>
      {open && (
        <ul id="more-sheet" className="more-sheet" data-testid="more-sheet">
          {items.map((item) => (
            <li key={item.href}>
              <Link href={item.href} aria-current={isActive(pathname, item.href) ? "page" : undefined}
                data-testid={`more-${item.key}`}>
                <Icon name={item.key} size={20} />
                <span>{t(item.key)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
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
              (err: unknown) => {
                setState("error");
                setMsg(err instanceof ApiError ? err.message : t("apiDown"));
              },
            )
          }
        >
          {t("resend")}
        </button>
      )}
      {state === "error" && <span>{msg}</span>}
      <DemoInboxLink />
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
  const local = useLocal();
  const [demo, setDemo] = useState(false);
  useEffect(() => {
    api.health().then((h) => setDemo(!!h.fixture_only)).catch(() => {});
  }, []);
  // The rail and the command palette offer the same destinations.
  const operator = !!me?.user.operator;
  const nav = useMemo(() => NAV.filter((i) => (demo || !i.demoOnly) && (operator || !i.operatorOnly) && (local ? !i.notLocal : !i.localOnly)), [demo, operator, local]);

  const isLanding = LANDING.has(pathname);
  // Someone who had a session in this tab (and signed out, or whose session ended) goes to sign-in, not to the
  // landing page.
  const hadSession = useRef(false);
  if (status === "authed") hadSession.current = true;

  useEffect(() => {
    if (isOpen || isLanding) return;
    if ((status === "anon" || status === "unavailable") && pathname === "/" && !hadSession.current) {
      // Signed-out visitors to the root see the product, not a sign-in form. So do visitors where no API is deployed
      // behind the web app (the host answered instead): the landing works from its committed snapshot. A failed or
      // cancelled request ("error") does not redirect: it also happens while the page is navigating away.
      if (local === undefined) return;
      router.replace(local ? "/login" : "/welcome");
    } else if (status === "anon" && !isPublic) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    } else if (status === "authed" && isPublic) {
      const next = new URLSearchParams(window.location.search).get("next");
      // Only same-site paths: never redirect to another origin after sign-in.
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/");
    }
  }, [status, isPublic, isOpen, isLanding, pathname, router, local]);

  if (isLanding) return <>{children}</>;
  if (isPublic || isOpen) return <PublicLayout>{children}</PublicLayout>;

  return (
    <>
      <a className="skip" href="#main">
        {t("skip")}
      </a>
      <div className="shell">
        <nav className="rail" aria-label={t("mainNav")}>
          <div className="rail-inner" style={{ "--nav-count": nav.length } as CSSProperties}>
            <Link href="/" className="rail-brand">
              <IronEyeMark size={28} />
              <span className="visually-hidden">{t("appName")}</span>
            </Link>
            {nav.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={`nav-link${item.primary ? "" : " nav-secondary"}`}
                aria-current={isActive(pathname, item.href) ? "page" : undefined}
                data-testid={`nav-${item.key}`}
              >
                <Icon name={item.key} size={22} />
                <span className="nav-label">{t(item.key)}</span>
              </Link>
            ))}
            <MoreMenu pathname={pathname} nav={nav} />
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
                    <IronEyeMark size={20} />
                  </span>
                )}
                <span className="brand-name">{me?.org.name ?? t("appName")}</span>
              </Link>
              <h1>{t(heading.title)}</h1>
              <p className="lead">{t(heading.lead)}</p>
            </div>
            <div className="appbar-actions">
              {me && <CommandPalette nav={nav} />}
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
                {demo && <p className="notice demo-banner" data-testid="demo-banner">{t("demo.banner")}</p>}
                {me && !me.user.email_verified && <VerifyBanner />}
                {children}
              </>
            ) : status === "error" || status === "unavailable" ? (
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
