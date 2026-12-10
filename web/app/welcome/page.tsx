"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { BrandLockup } from "@/components/BrandMark";
import { DayNightSwitch } from "@/components/DayNightSwitch";
import { Icon } from "@/components/Icon";
import { LiveDemo, useShowcase } from "@/components/LiveDemo";
import { api, type Showcase } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { formatNumber, formatUsd } from "../ui";

/** Adds `in` to an element once it is near the viewport (transform-only reveal: content is never hidden). */
function useReveal<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(
      (entries) => entries.forEach((e) => e.isIntersecting && e.target.classList.add("in")),
      { rootMargin: "0px 0px -10% 0px" },
    );
    el.querySelectorAll(".reveal").forEach((n) => io.observe(n));
    return () => io.disconnect();
  }, []);
  return ref;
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

/**
 * The hero visual: an iris of rings around the IronEye eye, with three evidence cards floating at different depths.
 * Pointer movement tilts the scene (fine pointers only, never with reduced motion). The cards show the live
 * demo's real values when it is available and plain product facts otherwise; nothing is invented.
 */
function IrisScene({ demo }: { demo: Showcase | null }) {
  const { t, lang } = usePrefs();
  const scene = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = scene.current;
    if (!el) return;
    const fine = matchMedia("(hover: hover) and (pointer: fine)").matches;
    const reduce = () =>
      matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.dataset.motion === "reduce";
    if (!fine) return;
    let raf = 0;
    const onMove = (e: PointerEvent) => {
      if (reduce()) return;
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const r = el.getBoundingClientRect();
        const x = (e.clientX - r.left) / r.width - 0.5;
        const y = (e.clientY - r.top) / r.height - 0.5;
        el.style.setProperty("--rx", `${(-y * 10).toFixed(2)}deg`);
        el.style.setProperty("--ry", `${(x * 12).toFixed(2)}deg`);
      });
    };
    const onLeave = () => {
      el.style.setProperty("--rx", "0deg");
      el.style.setProperty("--ry", "0deg");
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    el.addEventListener("pointerleave", onLeave);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("pointermove", onMove);
      el.removeEventListener("pointerleave", onLeave);
    };
  }, []);

  const top = demo?.findings.find((f) => f.severity === "high") ?? demo?.findings[0];
  const sealed = demo?.steps.find((s) => s.sha256);
  const u = demo?.run.usage ?? {};
  const ticks = Array.from({ length: 60 }, (_, i) => i);

  return (
    <div className="iris-scene" ref={scene} aria-hidden="true">
      <div className="iris-stage">
        <svg className="iris" viewBox="0 0 520 520">
          <defs>
            <radialGradient id="iris-core" cx="50%" cy="50%" r="50%">
              <stop offset="0" stopColor="#d6faff" />
              <stop offset="0.35" stopColor="#38d9ef" />
              <stop offset="0.8" stopColor="#0b8aa2" />
              <stop offset="1" stopColor="#08444f" />
            </radialGradient>
            <linearGradient id="iris-arc" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="var(--signal)" stopOpacity="0.9" />
              <stop offset="1" stopColor="var(--signal)" stopOpacity="0" />
            </linearGradient>
            <radialGradient id="iris-halo" cx="50%" cy="50%" r="50%">
              <stop offset="0.45" stopColor="var(--signal)" stopOpacity="0.18" />
              <stop offset="1" stopColor="var(--signal)" stopOpacity="0" />
            </radialGradient>
            <clipPath id="eye-clip">
              <path d="M110 260c45-78 95-110 150-110s105 32 150 110c-45 78-95 110-150 110s-105-32-150-110z" />
            </clipPath>
          </defs>
          <circle cx="260" cy="260" r="250" fill="url(#iris-halo)" />
          <g className="iris-ticks">
            {ticks.map((i) => (
              <line
                key={i}
                x1="260"
                y1={i % 5 === 0 ? 22 : 30}
                x2="260"
                y2="40"
                transform={`rotate(${i * 6} 260 260)`}
                stroke="var(--line)"
                strokeWidth={i % 5 === 0 ? 2 : 1}
              />
            ))}
          </g>
          <circle className="iris-ring r1" cx="260" cy="260" r="200" fill="none" stroke="url(#iris-arc)" strokeWidth="2" strokeDasharray="420 840" />
          <circle className="iris-ring r2" cx="260" cy="260" r="170" fill="none" stroke="var(--line)" strokeWidth="1" strokeDasharray="2 8" />
          <circle className="iris-ring r3" cx="260" cy="260" r="140" fill="none" stroke="var(--signal)" strokeOpacity="0.35" strokeWidth="1.5" strokeDasharray="90 40 10 40" />
          {/* the eye */}
          <path className="eye-white" d="M110 260c45-78 95-110 150-110s105 32 150 110c-45 78-95 110-150 110s-105-32-150-110z" />
          <g clipPath="url(#eye-clip)">
            <circle cx="260" cy="260" r="76" fill="url(#iris-core)" />
            <g stroke="#08444f" strokeWidth="2.5" strokeLinecap="round" opacity="0.75">
              {[0, 60, 120, 180, 240, 300].map((a) => (
                <line key={a} x1="260" y1="200" x2="260" y2="226" transform={`rotate(${a} 260 260)`} />
              ))}
            </g>
            <rect x="243" y="243" width="34" height="34" rx="9" fill="#05101a" />
            <circle cx="286" cy="236" r="8" fill="#ffffff" opacity="0.9" />
            <rect className="scanline" x="90" y="255" width="340" height="3" rx="1.5" fill="var(--signal)" opacity="0.65" />
          </g>
          <path className="eye-lid" d="M110 260c45-78 95-110 150-110s105 32 150 110c-45 78-95 110-150 110s-105-32-150-110z" fill="none" />
        </svg>
        <div className="float-card fc-1">
          <span className="fc-label">
            <Icon name="eye" size={14} /> {t("findings")}
          </span>
          {top ? (
            <>
              <span className={`badge sev-${top.severity}`}>{t(`sev.${top.severity}`)}</span>
              <strong>{top.text[lang]?.title ?? top.text.en?.title}</strong>
            </>
          ) : (
            <strong>{t("land.s3.t")}</strong>
          )}
        </div>
        <div className="float-card fc-2">
          <span className="fc-label">
            <Icon name="hash" size={14} /> SHA-256
          </span>
          <code dir="ltr">{sealed?.sha256 ? `${sealed.sha256.slice(0, 16)}…` : "e3b0c44298fc1c14…"}</code>
          <span className="fc-ok">
            <Icon name="check" size={14} /> {t("land.v3.sealed")}
          </span>
        </div>
        <div className="float-card fc-3">
          <span className="fc-label">
            <Icon name="gauge" size={14} /> {t("land.v2.limits")}
          </span>
          {demo ? (
            <span className="fc-limits">
              <span>
                {formatNumber(u.steps ?? 0, lang)}/{formatNumber(demo.run.max_steps, lang)} {t("steps")}
              </span>
              <span>
                {formatNumber(Math.round(u.browser_seconds ?? 0), lang)}/{formatNumber(demo.run.max_seconds, lang)} {t("seconds")}
              </span>
              <span>
                {t("land.demo.cost")}: <bdi>{formatUsd(u.ai_cost_usd ?? 0, lang)}</bdi>
              </span>
            </span>
          ) : (
            <strong>{t("land.facts.budget")}</strong>
          )}
        </div>
      </div>
    </div>
  );
}

function StoryStep({ n, title, body, visual }: { n: number; title: string; body: string; visual: ReactNode }) {
  return (
    <li className="story-step reveal" style={{ ["--n" as string]: n } as CSSProperties}>
      <div className="story-text">
        <span className="story-num" aria-hidden="true">
          {String(n).padStart(2, "0")}
        </span>
        <h3>{title}</h3>
        <p>{body}</p>
      </div>
      <div className="story-visual" aria-hidden="true">
        {visual}
      </div>
    </li>
  );
}

export default function WelcomePage() {
  const { t, lang } = usePrefs();
  const { status } = useSession();
  const demo = useShowcase();
  const page = useReveal<HTMLDivElement>();
  const story = useRef<HTMLOListElement>(null);
  const data = demo.state === "ready" ? demo.data : null;

  // Story progress: the connecting line fills as the steps scroll past (one rAF per scroll event at most).
  useEffect(() => {
    const el = story.current;
    if (!el) return;
    let raf = 0;
    const update = () => {
      const r = el.getBoundingClientRect();
      const vh = window.innerHeight;
      const p = Math.min(1, Math.max(0, (vh * 0.6 - r.top) / r.height));
      el.style.setProperty("--progress", p.toFixed(3));
    };
    const onScroll = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("scroll", onScroll);
    };
  }, []);

  const csp = data?.monitor?.recommendations.find((r) => r.key === "header:csp");
  const trial = data?.trial;
  const ctaTitle = trial
    ? t("land.cta.title").replace("{runs}", formatNumber(trial.runs, lang)).replace("{days}", formatNumber(trial.days, lang))
    : t("land.start");
  const authed = status === "authed";
  const firstShot = data?.steps.find((s) => s.screenshot);

  return (
    <div className="landing" ref={page} data-testid="landing">
      <a className="skip" href="#main">
        {t("skip")}
      </a>
      <header className="land-nav">
        <Link href="/welcome" className="land-brand" aria-label={t("land.nav.label")}>
          <BrandLockup size={34} />
        </Link>
        <nav className="land-links" aria-label={t("mainNav")}>
          <a href="#how">{t("land.nav.how")}</a>
          <a href="#demo">{t("land.nav.demo")}</a>
          <a href="#defend">{t("land.nav.defend")}</a>
          <a href="#safety">{t("land.nav.trust")}</a>
        </nav>
        <div className="land-actions">
          <LangToggle />
          <DayNightSwitch />
          {authed ? (
            <Link className="button" href="/" data-testid="land-open">
              {t("land.open")}
            </Link>
          ) : (
            <>
              <Link className="button secondary land-signin" href="/login" data-testid="land-signin">
                {t("land.signIn")}
              </Link>
              <Link className="button land-start-top" href="/register">
                {t("land.start")}
              </Link>
            </>
          )}
        </div>
      </header>

      <main id="main" tabIndex={-1}>
        <section className="hero" aria-labelledby="hero-h">
          <div className="hero-copy">
            <p className="eyebrow hero-eyebrow">
              <span className="live-dot" aria-hidden="true" /> {t("land.eyebrow")}
            </p>
            <h1 id="hero-h" className="hero-title">
              <span>{t("land.h1a")}</span> <span className="hero-accent">{t("land.h1b")}</span>
            </h1>
            <p className="hero-lead">{t("land.lead")}</p>
            <div className="hero-ctas">
              <Link className="button hero-cta" href={authed ? "/" : "/register"} data-testid="hero-start">
                {t(authed ? "land.open" : "land.start")}
                <Icon name="arrow" size={18} />
              </Link>
              <a className="button secondary" href="#demo" data-testid="hero-demo">
                <Icon name="play" size={16} />
                {t("land.watch")}
              </a>
            </div>
          </div>
          <IrisScene demo={data} />
        </section>

        <section className="facts" aria-label={t("land.facts.label")}>
          <ul>
            {(
              [
                ["browser", "scan"],
                ["hash", "hash"],
                ["scope", "lock"],
                ["budget", "gauge"],
                ["bilingual", "language"],
              ] as const
            ).map(([k, icon]) => (
              <li key={k}>
                <Icon name={icon} size={20} />
                <span>{t(`land.facts.${k}`)}</span>
              </li>
            ))}
          </ul>
        </section>

        <section id="how" className="land-section" aria-labelledby="how-h">
          <header className="section-head reveal">
            <p className="eyebrow">{t("land.story.eyebrow")}</p>
            <h2 id="how-h">{t("land.story.title")}</h2>
          </header>
          <ol className="story" ref={story}>
            <StoryStep
              n={1}
              title={t("land.s1.t")}
              body={t("land.s1.b")}
              visual={
                <div className="vis vis-dns">
                  <div className="vis-row">
                    <span className="vis-key">{t("land.v1.record")}</span>
                    <code dir="ltr">_verify.example.com</code>
                  </div>
                  <div className="vis-row">
                    <span className="vis-key">TXT</span>
                    <code dir="ltr">token=••••••••••••</code>
                  </div>
                  <span className="vis-badge ok">
                    <Icon name="check" size={14} /> {t("land.v1.verified")}
                  </span>
                </div>
              }
            />
            <StoryStep
              n={2}
              title={t("land.s2.t")}
              body={t("land.s2.b")}
              visual={
                <div className="vis vis-limits">
                  {(
                    [
                      ["steps", data?.run.usage.steps, data?.run.max_steps],
                      ["seconds", data ? Math.round(data.run.usage.browser_seconds ?? 0) : undefined, data?.run.max_seconds],
                    ] as const
                  ).map(([k, used, max]) => (
                    <div className="vis-meter" key={k}>
                      <span>{t(k === "steps" ? "totalSteps" : "totalBrowser")}</span>
                      <span className="vis-track">
                        <span style={{ inlineSize: used !== undefined && max ? `${Math.min(100, (used / max) * 100)}%` : "62%" }} />
                      </span>
                      <span className="vis-num">
                        {used !== undefined && max ? `${formatNumber(used, lang)} / ${formatNumber(max, lang)}` : "—"}
                      </span>
                    </div>
                  ))}
                  <span className="vis-badge warn">
                    <Icon name="lock" size={14} /> {t("land.v2.blocked")}
                    {data && <strong> × {formatNumber(data.run.usage.blocked_requests ?? 0, lang)}</strong>}
                  </span>
                </div>
              }
            />
            <StoryStep
              n={3}
              title={t("land.s3.t")}
              body={t("land.s3.b")}
              visual={
                <div className="vis vis-evidence">
                  {firstShot?.screenshot ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={api.showcaseArtifactUrl(firstShot.screenshot)} alt="" loading="lazy" />
                  ) : (
                    <span className="vis-shot" />
                  )}
                  <div className="vis-row">
                    <span className="vis-key">SHA-256</span>
                    <code dir="ltr">{firstShot?.sha256 ? `${firstShot.sha256.slice(0, 24)}…` : "—"}</code>
                  </div>
                </div>
              }
            />
            <StoryStep
              n={4}
              title={t("land.s4.t")}
              body={t("land.s4.b")}
              visual={
                <div className="vis vis-rec">
                  <div className="vis-row col">
                    <span className="vis-key">{t("land.v4.change")}</span>
                    <code dir="ltr">
                      {csp?.change ?? "Content-Security-Policy-Report-Only: default-src 'self'; frame-ancestors 'self'"}
                    </code>
                  </div>
                  <div className="vis-row col">
                    <span className="vis-key">{t("land.v4.rollback")}</span>
                    <code dir="ltr">{csp?.rollback ?? "Remove the Content-Security-Policy-Report-Only header."}</code>
                  </div>
                </div>
              }
            />
          </ol>
        </section>

        <section id="demo" className="land-section demo-section" aria-labelledby="demo-h">
          <header className="section-head reveal">
            <p className="eyebrow">{t("land.demo.eyebrow")}</p>
            <h2 id="demo-h">{t("land.demo.title")}</h2>
            <p className="section-lead">{t("land.demo.lead")}</p>
          </header>
          <LiveDemo state={demo} />
        </section>

        <section id="defend" className="land-section" aria-labelledby="defend-h">
          <header className="section-head reveal">
            <p className="eyebrow">{t("land.defend.eyebrow")}</p>
            <h2 id="defend-h">{t("land.defend.title")}</h2>
            <p className="section-lead">{t("land.defend.lead")}</p>
          </header>
          <ol className="flow reveal">
            {(["proposed", "approved", "verified", "rollback"] as const).map((k, i) => (
              <li key={k} className={`flow-node flow-${k}`}>
                <span className="flow-num" aria-hidden="true">
                  {formatNumber(i + 1, lang)}
                </span>
                <span>{t(`land.flow.${k}`)}</span>
              </li>
            ))}
          </ol>
        </section>

        <section id="safety" className="land-section" aria-labelledby="safety-h">
          <header className="section-head reveal">
            <p className="eyebrow">{t("land.safety.eyebrow")}</p>
            <h2 id="safety-h">{t("land.safety.title")}</h2>
          </header>
          <ul className="safety-grid">
            {(["shield", "lock", "gauge", "sparkle"] as const).map((icon, i) => (
              <li key={icon} className="safety-card reveal">
                <span className="safety-icon">
                  <Icon name={icon} size={20} />
                </span>
                <p>{t(`land.safety.${i + 1}`)}</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="cta-band reveal" aria-labelledby="cta-h">
          <h2 id="cta-h">{ctaTitle}</h2>
          <p>{t("land.cta.lead")}</p>
          <Link className="button hero-cta" href={authed ? "/" : "/register"}>
            {t(authed ? "land.open" : "land.start")}
            <Icon name="arrow" size={18} />
          </Link>
        </section>
      </main>

      <footer className="land-footer">
        <BrandLockup size={26} />
        <p>{t("land.footer")}</p>
        {data && <p className="muted">{t("land.preview")}</p>}
        <nav aria-label={t("land.nav.label")} className="land-footer-links">
          <Link href="/login">{t("land.signIn")}</Link>
          <Link href="/register">{t("land.start")}</Link>
        </nav>
      </footer>
    </div>
  );
}
