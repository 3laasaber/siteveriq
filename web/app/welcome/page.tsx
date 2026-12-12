"use client";

import Link from "next/link";
import { useMemo } from "react";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";
import { OwlPatrol, patrolStops } from "@/components/OwlPatrol";
import { PublicChrome } from "@/components/PublicChrome";
import { formatNumber } from "@/app/ui";
import { COPY } from "./copy";
import { Demo } from "./Demo";
import { HeroOwl } from "./Owl";
import { snapshot as snap } from "./snapshot";

const PROPS = ["cart", "form", "link", "shield"];

/** Public landing page. Every number on it comes from the recorded demo run in public/demo/snapshot.json. */
export default function Welcome() {
  const { lang } = usePrefs();
  const { status } = useSession();
  const c = COPY[lang];
  const authed = status === "authed";
  const caught = snap.defects.filter((d) => d.found).length;
  const stops = useMemo(() => patrolStops(snap.findings, snap.steps, lang), [lang]);
  const n = (v: number) => formatNumber(v, lang);
  const start = <Link className="button big" href={authed ? "/" : "/register"}>{authed ? c.open : c.start}</Link>;

  return (
    <PublicChrome>
      <section className="lp-hero">
        <div>
          <h1>{c.title} <em>{c.titleEm}</em></h1>
          <p className="lp-lead">{c.lead}</p>
          <div className="lp-ctas">
            {start}
            <a className="button big ghost" href="#demo" data-testid="lp-demo-cta">{c.watch}</a>
          </div>
        </div>
        <div className="hero-stage">
          <HeroOwl alt={c.owlAlt} />
          {PROPS.map((p, i) => (
            <div className="hero-prop" key={p} data-i={i}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={`/owl/${p}.webp`} alt="" width={200} height={200} />
              <span>{c.props[i]}</span>
            </div>
          ))}
        </div>
      </section>

      <section id="demo" className="lp-night" aria-labelledby="demo-h">
        <div className="lp-wrap">
          <h2 id="demo-h">{c.patrolTitle}</h2>
          <p className="lp-lead">{c.patrolLead}</p>
          <OwlPatrol stops={stops} steps={snap.steps} src={(name) => `/demo/${name}`} />
          <dl className="lp-stats">
            <div><dt>{c.stats[0]}</dt><dd>{n(caught)}/{n(snap.defects.length)}</dd></div>
            <div><dt>{c.stats[1]}</dt><dd>{n(snap.run.usage.steps)}</dd></div>
            <div><dt>{c.stats[2]}</dt><dd>{n(Math.round(snap.run.usage.browser_seconds))} {c.sec}</dd></div>
            <div><dt>{c.stats[3]}</dt><dd data-testid="lp-score">{n(snap.score)}</dd></div>
          </dl>
        </div>
      </section>

      <section id="does" className="lp-section lp-wrap" aria-labelledby="does-h">
        <h2 id="does-h">{c.doesTitle}</h2>
        <p className="lp-lead">{c.doesLead}</p>
        <ul className="lp-grid">
          {c.features.map(([pic, title, body]) => (
            <li key={pic}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={`/owl/${pic}.webp`} alt="" width={200} height={200} loading="lazy" />
              <div><h3>{title}</h3><p>{body}</p></div>
            </li>
          ))}
        </ul>
        <ul className="lp-more">{c.more.map((m) => <li key={m}>{m}</li>)}</ul>
      </section>

      <section id="record" className="lp-section lp-wrap" aria-labelledby="record-h">
        <h2 id="record-h">{c.evTitle}</h2>
        <p className="lp-lead">{c.evLead}</p>
        <details className="lp-details" data-testid="demo-details">
          <summary>{c.evOpen}</summary>
          <Demo snap={snap} />
        </details>
      </section>

      <section id="faq" className="lp-section lp-wrap lp-faq" aria-labelledby="faq-h">
        <h2 id="faq-h">{c.faqTitle}</h2>
        <div>
          {c.faq.map(([q, a], i) => (
            <details className="lp-details" key={q} open={i === 0}>
              <summary>{q}</summary>
              <p>{a}</p>
            </details>
          ))}
        </div>
      </section>

      <section className="lp-end lp-wrap" aria-labelledby="end-h">
        <div>
          <h2 id="end-h">{c.endTitle}</h2>
          <p className="lp-lead">{c.endLead}</p>
          {start}
        </div>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/owl/happy.webp" alt="" width={900} height={900} loading="lazy" />
      </section>
    </PublicChrome>
  );
}
