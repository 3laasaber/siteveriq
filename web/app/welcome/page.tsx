"use client";

import Link from "next/link";
import { useEffect } from "react";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { DayNightSwitch } from "@/components/DayNightSwitch";
import { IronEyeMark } from "@/components/IronEyeMark";
import { Icon } from "@/components/Icon";
import { LangToggle } from "@/components/Shell";
import { formatNumber, formatUsd } from "@/app/ui";
import { Iris } from "./Iris";
import { Story } from "./Story";
import { Demo } from "./Demo";
import { snapshot as snap } from "./snapshot";
import "./landing.css";

const SAFETY = ["s1", "s2", "s3", "s4", "s5"] as const;
const SAFETY_ICON = { s1: "domains", s2: "coin", s3: "team", s4: "sparkle", s5: "shield" } as const;

/** Public landing page. Every number on it comes from the recorded demo run in public/demo/snapshot.json. */
export default function Welcome() {
  const { t, lang } = usePrefs();
  const { status } = useSession();
  const caught = snap.defects.filter((d) => d.found).length;
  const shotStep = snap.steps.find((s) => s.screenshot === "step-002.jpg") ?? snap.steps[0];

  // Reveal-on-scroll, progressive: content is visible without JavaScript and with reduced motion.
  useEffect(() => {
    const root = document.documentElement;
    root.classList.add("lp-js");
    const io = new IntersectionObserver(
      (es) => es.forEach((e) => e.isIntersecting && (e.target.classList.add("in"), io.unobserve(e.target))),
      { rootMargin: "0px 0px -10% 0px" },
    );
    document.querySelectorAll(".reveal").forEach((el) => io.observe(el));
    return () => {
      io.disconnect();
      root.classList.remove("lp-js");
    };
  }, []);

  return (
    <div className="lp">
      <a className="skip" href="#lp-main">{t("skip")}</a>
      <header className="lp-top">
        <Link href="/welcome" className="lp-brand">
          <IronEyeMark size={30} />
          <span>{t("appName")}</span>
        </Link>
        <nav className="lp-nav" aria-label={t("mainNav")}>
          <a href="#how">{t("lp.nav.how")}</a>
          <a href="#demo">{t("lp.nav.demo")}</a>
          <a href="#safety">{t("lp.nav.safety")}</a>
        </nav>
        <div className="lp-actions">
          <LangToggle />
          <DayNightSwitch />
          {status === "authed" ? (
            <Link className="button small" href="/" data-testid="lp-open">{t("lp.open")}</Link>
          ) : (
            <Link className="button small" href="/login" data-testid="lp-signin">{t("lp.signIn")}</Link>
          )}
        </div>
      </header>

      <main id="lp-main" tabIndex={-1}>
        <section className="lp-hero">
          <div className="lp-hero-copy">
            <p className="lp-eyebrow">{t("lp.eyebrow")}</p>
            <h1>{t("lp.title")}</h1>
            <p className="lp-lead">{t("lp.lead")}</p>
            <div className="lp-ctas">
              <a className="button" href="#demo" data-testid="lp-demo-cta">
                <Icon name="play" size={18} /> {t("lp.ctaDemo")}
              </a>
              <Link className="button ghost" href={status === "authed" ? "/" : "/login"}>
                {status === "authed" ? t("lp.open") : t("lp.signIn")}
              </Link>
            </div>
            <dl className="lp-stats" aria-label={t("lp.heroStats")}>
              <div><dt>{t("lp.stat.defects")}</dt><dd>{formatNumber(caught, lang)}/{formatNumber(snap.defects.length, lang)}</dd></div>
              <div><dt>{t("lp.stat.steps")}</dt><dd>{formatNumber(snap.run.usage.steps, lang)}</dd></div>
              <div><dt>{t("lp.stat.time")}</dt><dd>{formatNumber(Math.round(snap.run.usage.browser_seconds), lang)} s</dd></div>
              <div><dt>{t("lp.stat.cost")}</dt><dd>{formatUsd(snap.cost.run_usd, lang)}</dd></div>
            </dl>
            <p className="lp-stats-note">{t("lp.heroStats")}</p>
          </div>
          <Iris />
        </section>

        <section id="how" className="lp-section" aria-labelledby="how-h">
          <p className="lp-eyebrow">{t("lp.how.eyebrow")}</p>
          <h2 id="how-h">{t("lp.how.title")}</h2>
          <Story shot={`/demo/${shotStep.screenshot}`} hash={shotStep.screenshot_sha256 ?? ""}
            steps={snap.run.usage.steps} maxSteps={snap.run.max_steps} />
        </section>

        <section id="demo" className="lp-section" aria-labelledby="demo-h">
          <p className="lp-eyebrow">{t("lp.demo.eyebrow")}</p>
          <h2 id="demo-h">{t("lp.demo.title")}</h2>
          <p className="lp-section-lead">{t("lp.demo.lead").replace("{n}", formatNumber(snap.defects.length, lang))}</p>
          <div className="reveal"><Demo snap={snap} /></div>
        </section>

        <section id="safety" className="lp-section" aria-labelledby="safety-h">
          <p className="lp-eyebrow">{t("lp.safety.eyebrow")}</p>
          <h2 id="safety-h">{t("lp.safety.title")}</h2>
          <ul className="lp-safety">
            {SAFETY.map((s, i) => (
              <li key={s} className="reveal" style={{ ["--i" as string]: i }}>
                <span className="lp-safety-icon" aria-hidden="true"><Icon name={SAFETY_ICON[s]} size={22} /></span>
                <h3>{t(`lp.${s}.t`)}</h3>
                <p>{t(`lp.${s}.b`)}</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="lp-final" aria-labelledby="final-h">
          <IronEyeMark size={56} />
          <h2 id="final-h">{t("lp.final.title")}</h2>
          <div className="lp-ctas">
            <Link className="button" href={status === "authed" ? "/" : "/login"}>
              {status === "authed" ? t("lp.open") : t("lp.signIn")}
            </Link>
            <a className="button ghost" href="#demo">{t("lp.ctaDemo")}</a>
          </div>
        </section>
      </main>
      <footer className="lp-footer">
        <IronEyeMark size={20} />
        <p>{t("lp.footer")}</p>
      </footer>
    </div>
  );
}
