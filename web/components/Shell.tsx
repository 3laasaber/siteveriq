"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { BrandLockup, BrandMark } from "./BrandMark";
import { CommandPalette } from "./CommandPalette";
import { DayNightSwitch } from "./DayNightSwitch";
import { DemoInboxLink } from "./DemoInboxLink";
import { Icon } from "./Icon";

/** Signed-out pages: a signed-in visitor is sent on to the app. */
const PUBLIC = new Set(["/login", "/register", "/forgot-password", "/reset-password"]);
/** Pages opened from emailed links: they work signed in or out. */
const OPEN = new Set(["/verify-email", "/invite", "/inbox"]);
/** The public home page brings its own header and footer. */
const LANDING = "/welcome";

/**
 * `primary` items stay in the phone bottom bar; the rest move into the "More" sheet there.
 * `group` labels the sections of the wide sidebar (Operate, Defend, Workspace).
 */
const NAV = [
  { href: "/", key: "overview", primary: true, group: "operate" },
  { href: "/runs", key: "runs", primary: true, group: "operate" },
  { href: "/runs/new", key: "newRun", primary: true, group: "operate" },
  { href: "/monitoring", key: "monitoring", primary: true, group: "defend" },
  { href: "/domains", key: "domains", primary: false, group: "defend" },
  { href: "/team", key: "team", primary: false, group: "workspace" },
  { href: "/billing", key: "billing", primary: false, group: "workspace" },
  { href: "/settings", key: "settings", primary: false, group: "workspace" },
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
  if (pathname.startsWith("/monitoring/")) return { title: "monitorDetail", lead: "monitorDetailLead" };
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
          <Link href={LANDING} className="auth-brand" aria-label={t("land.nav.label")}>
            <BrandLockup size={30} />
          </Link>
          <div className="appbar-actions">
            <LangToggle />
            <DayNightSwitch />
          </div>
        </header>
        <main id="main" tabIndex={-1} className="auth-main">
          {children}
        </main>
        <aside className="auth-aside" aria-label={t("land.facts.label")}>
          <svg className="auth-reticle" viewBox="0 0 400 400" aria-hidden="true" focusable="false">
            <circle cx="200" cy="200" r="190" />
            <circle cx="200" cy="200" r="140" />
            <circle cx="200" cy="200" r="90" className="r-accent" />
            <circle cx="200" cy="200" r="28" className="r-core" />
            <path d="M200 0v70M200 330v70M0 200h70M330 200h70" />
            <path d="M200 110a90 90 0 0 1 90 90" className="r-sweep" />
          </svg>
          <div className="auth-aside-inner">
            <p className="auth-aside-title">{t("auth.asideTitle")}</p>
            <p className="auth-aside-lead">{t("auth.asideLead")}</p>
            <ul className="auth-facts">
              {(
                [
                  ["browser", "scan"],
                  ["hash", "hash"],
                  ["scope", "lock"],
                  ["budget", "gauge"],
                ] as const
              ).map(([k, icon]) => (
                <li key={k}>
                  <Icon name={icon} size={18} />
                  <span>{t(`land.facts.${k}`)}</span>
                </li>
              ))}
            </ul>
          </div>
        </aside>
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
function MoreMenu({ pathname }: { pathname: string }) {
  const { t } = usePrefs();
  const [open, setOpen] = useState(false);
  const items = NAV.filter((i) => !i.primary);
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
  // An explicit sign-out goes to the sign-in page, not to the home page a signed-out visit to "/" gets.
  const signingOut = useRef(false);

  useEffect(() => {
    if (isOpen || pathname === LANDING) return;
    if (status === "anon" && signingOut.current) {
      if (pathname === "/login") signingOut.current = false;
      return;
    }
    if (status === "anon" && pathname === "/") {
      // Signed-out visitors to the root see the product's home page rather than a bare sign-in form.
      router.replace(LANDING);
    } else if (status === "anon" && !isPublic) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    } else if (status === "authed" && isPublic) {
      const next = new URLSearchParams(window.location.search).get("next");
      // Only same-site paths: never redirect to another origin after sign-in.
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/");
    }
  }, [status, isPublic, isOpen, pathname, router]);

  if (pathname === LANDING) return <>{children}</>;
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
              <BrandMark size={34} />
              <span className="rail-word" dir="ltr" lang="en" aria-hidden="true">
                Iron<span>Eye</span>
              </span>
              <span className="visually-hidden">{t("appName")} — {t("commandCenter")}</span>
            </Link>
            {NAV.map((item, i) => (
              <span key={item.href} className="nav-item">
                {(i === 0 || NAV[i - 1].group !== item.group) && (
                  <span className="nav-group" aria-hidden="true">
                    {t(`nav.group.${item.group}`)}
                  </span>
                )}
                <Link
                  href={item.href}
                  className={`nav-link${item.primary ? "" : " nav-secondary"}`}
                  aria-current={isActive(pathname, item.href) ? "page" : undefined}
                  data-testid={`nav-${item.key}`}
                >
                  <Icon name={item.key} size={22} />
                  <span className="nav-label">{t(item.key)}</span>
                </Link>
              </span>
            ))}
            <MoreMenu pathname={pathname} />
            {me && (
              <div className="rail-foot">
                <span className="rail-org">{me.org.name}</span>
                <span className="rail-user">{me.user.email}</span>
              </div>
            )}
          </div>
        </nav>
        <div className="content">
          <header className="appbar">
            <div className="appbar-title">
              <Link href="/" className="appbar-brand" aria-label={`${me?.org.name ?? t("appName")} — ${t("overview")}`}>
                {me?.org.logo ? (
                  <img className="brand-logo" src={api.logoUrl(me.org.logo)} alt="" data-testid="brand-logo" />
                ) : (
                  <BrandMark size={28} />
                )}
                <span className="brand-name">{me?.org.name ?? t("appName")}</span>
              </Link>
              <h1>{t(heading.title)}</h1>
              <p className="lead">{t(heading.lead)}</p>
            </div>
            <div className="appbar-actions">
              <CommandPalette nav={NAV} />
              {me && <OrgSwitcher />}
              <LangToggle />
              <DayNightSwitch />
              {me && (
                <button
                  type="button"
                  className="icon-button"
                  onClick={async () => {
                    signingOut.current = true;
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
