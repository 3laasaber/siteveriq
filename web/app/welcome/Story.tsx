"use client";

import { useEffect, useRef, useState } from "react";
import { usePrefs } from "@/lib/prefs";
import { IronEyeMark } from "@/components/IronEyeMark";

const CHAPTERS = ["ch1", "ch2", "ch3", "ch4"] as const;

/**
 * Scroll storytelling: the chapters scroll past a sticky visual that changes with the chapter in view. On
 * phones the visual sits inside each chapter instead, so nothing depends on sticky positioning.
 */
export function Story({ shot, hash, steps, maxSteps }: { shot: string; hash: string; steps: number; maxSteps: number }) {
  const { t } = usePrefs();
  const [active, setActive] = useState(0);
  const refs = useRef<(HTMLElement | null)[]>([]);
  useEffect(() => {
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) if (e.isIntersecting) setActive(Number((e.target as HTMLElement).dataset.i));
      },
      { rootMargin: "-45% 0px -45% 0px" },
    );
    refs.current.forEach((el) => el && io.observe(el));
    return () => io.disconnect();
  }, []);
  const visual = (i: number) => <Visual i={i} shot={shot} hash={hash} steps={steps} maxSteps={maxSteps} />;
  return (
    <div className="story">
      <div className="story-sticky" aria-hidden="true">
        <div className="story-visual" data-active={active}>
          {CHAPTERS.map((_, i) => (
            <div key={i} className="story-frame" data-on={i === active || undefined}>
              {visual(i)}
            </div>
          ))}
        </div>
        <ol className="story-progress">
          {CHAPTERS.map((_, i) => (
            <li key={i} data-on={i <= active || undefined} />
          ))}
        </ol>
      </div>
      <ol className="story-chapters">
        {CHAPTERS.map((c, i) => (
          <li key={c} ref={(el) => { refs.current[i] = el; }} data-i={i} className="chapter" data-on={i === active || undefined}>
            <span className="chapter-n" aria-hidden="true">0{i + 1}</span>
            <h3>{t(`lp.${c}.title`)}</h3>
            <p>{t(`lp.${c}.body`)}</p>
            <div className="chapter-visual" aria-hidden="true">{visual(i)}</div>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Visual({ i, shot, hash, steps, maxSteps }: { i: number; shot: string; hash: string; steps: number; maxSteps: number }) {
  const { t } = usePrefs();
  if (i === 0)
    return (
      <div className="vis vis-dns">
        <p className="vis-label">{t("lp.v1.record")}</p>
        <code dir="ltr">_siteveriq.shop.example TXT &quot;siteveriq-verify=…&quot;</code>
        <p className="vis-ok"><IronEyeMark size={18} /> {t("lp.v1.verified")} · <span dir="ltr">shop.example</span></p>
      </div>
    );
  if (i === 1)
    return (
      <div className="vis vis-browser">
        <div className="vis-chrome"><i /><i /><i /><span dir="ltr">http://demo-shop/cart</span></div>
        <div className="vis-page">
          <span className="vis-line w70" /><span className="vis-line w40" /><span className="vis-btn" />
          <span className="vis-cursor" />
        </div>
        <p className="vis-label">{t("lp.v2.budget")}</p>
        <div className="vis-meter"><span style={{ inlineSize: `${Math.round((steps / maxSteps) * 100)}%` }} /></div>
        <p className="vis-small" dir="ltr">{steps} / {maxSteps}</p>
      </div>
    );
  if (i === 2)
    return (
      <figure className="vis vis-shot">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={shot} alt="" width={1280} height={800} loading="lazy" decoding="async" />
        <figcaption><span className="vis-label">{t("lp.v3.hash")}</span> <code dir="ltr">{hash.slice(0, 24)}…</code></figcaption>
      </figure>
    );
  return (
    <div className="vis vis-watch">
      <svg viewBox="0 0 240 60" className="vis-pulse"><path d="M0 30h70l10-18 14 36 12-26 8 8h126" /></svg>
      <p className="vis-label">Content-Security-Policy-Report-Only</p>
      <p className="vis-ok">{t("lp.v4.manual")}</p>
    </div>
  );
}
