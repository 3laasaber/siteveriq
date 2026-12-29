"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePrefs } from "@/lib/prefs";
import { SeverityBadge, formatNumber } from "@/app/ui";
import { Icon } from "./Icon";

export type Spot = { shot: string; x: number; y: number; w: number; h: number; device?: string };
type Severity = "critical" | "high" | "medium" | "low" | "info";
type SourceFinding = {
  fingerprint: string; kind: string; severity: Severity; url: string | null; step_idx: number | null;
  title?: string; detail?: string; evidence: Record<string, unknown>;
  text?: Partial<Record<"en" | "ar", { title: string; detail: string; why?: string; fix?: string }>>;
};
export type PatrolStep = { idx: number; url: string | null; screenshot: string | null };
export type Stop = {
  id: string; severity: Severity; title: string; detail: string; why?: string; fix?: string;
  shot: string; spot: Spot | null; step: number | null; url: string | null;
};

/** The step's own picture first, then close-ups, then the phone. */
const shotRank = (name: string) => ["step", "focus", "mobile"].indexOf(name.split("-")[0]);

/** Findings that can be shown on a recorded screenshot, in the order the browser met them. */
export function patrolStops(findings: SourceFinding[], steps: PatrolStep[], lang: "en" | "ar"): Stop[] {
  const shotOf = new Map(steps.map((s) => [s.idx, s.screenshot]));
  const stops: Stop[] = [];
  for (const f of findings) {
    const spot = (f.evidence.spot as Spot | undefined) ?? null;
    const shot = spot?.shot ?? (f.evidence.screenshot as string | undefined) ?? (f.step_idx ? shotOf.get(f.step_idx) : null);
    if (!shot || f.kind === "egress_blocked") continue;
    const text = f.text?.[lang] ?? f.text?.en;
    stops.push({
      id: f.fingerprint, severity: f.severity, title: text?.title ?? f.title ?? "", detail: text?.detail ?? f.detail ?? "",
      why: text?.why, fix: text?.fix, shot, spot, step: f.step_idx, url: f.url,
    });
  }
  return stops.sort((a, b) =>
    // Notes come after the real problems, so a walk starts with something to fix.
    Number(a.severity === "info") - Number(b.severity === "info") || (a.step ?? 0) - (b.step ?? 0) || shotRank(a.shot) - shotRank(b.shot) || a.shot.localeCompare(b.shot) || (a.spot?.y ?? 0) - (b.spot?.y ?? 0));
}

const POSES = ["walk_0", "walk_1", "walk_2", "walk_3", "walk_4", "walk_5", "walk_6", "walk_7",
  "w_tap", "w_look", "w_shock", "w_cheer", "w_idle"] as const;
type Pose = (typeof POSES)[number];
const STOPPED = Symbol("stopped");

/** rAF is suspended in background tabs; the timer keeps waits finite there. */
const frame = () =>
  new Promise<void>((done) => {
    let called = false;
    const once = () => {
      if (called) return;
      called = true;
      done();
    };
    requestAnimationFrame(once);
    setTimeout(once, 60);
  });

const prefersStill = () =>
  matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.dataset.motion === "reduce";

/**
 * The owl walks over the screenshots recorded during a run and stops at each finding, where the browser
 * measured it. While a run is live she follows the newest step and stops at findings as they arrive.
 * Everything she points at is also listed as text on the page, so the stage itself is decorative.
 */
export function OwlPatrol({ stops, steps, src, live = false }: {
  stops: Stop[]; steps: PatrolStep[]; src: (name: string) => string; live?: boolean;
}) {
  const { t, lang } = usePrefs();
  const [at, setAt] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [marked, setMarked] = useState(false);
  const [loaded, setLoaded] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const stage = useRef<HTMLDivElement>(null);
  const picture = useRef<HTMLDivElement>(null);
  const owl = useRef<HTMLDivElement>(null);
  const pos = useRef({ x: -999, y: 0, shot: "" });
  const token = useRef(0);
  const held = useRef(false); // the visitor paused or is stepping by hand: never restart by itself

  const latest = useMemo(() => [...steps].reverse().find((s) => s.screenshot) ?? null, [steps]);
  const stop: Stop | undefined = stops[at];
  const shot = stop?.shot ?? latest?.screenshot ?? null;

  const pose = useCallback((name: Pose, flip?: boolean) => {
    const el = owl.current;
    if (!el) return;
    el.querySelectorAll("img").forEach((i) => i.classList.toggle("on", i.dataset.pose === name));
    if (flip !== undefined) el.classList.toggle("flip", flip);
  }, []);

  // Start when the stage is on screen; a visitor who asked for less motion starts each step by hand.
  useEffect(() => {
    const el = stage.current;
    if (!el || (!stops.length && !live)) return;
    const io = new IntersectionObserver(([e]) => {
      if (!held.current && !prefersStill()) setPlaying(e.isIntersecting);
    }, { threshold: 0.35 });
    io.observe(el);
    return () => io.disconnect();
  }, [stops.length, live]);

  useEffect(() => {
    if (!shot || loaded !== shot || !owl.current || !picture.current || !stage.current) return;
    const mine = ++token.current;
    const el = owl.current, box = picture.current, host = stage.current;
    const still = prefersStill();
    const check = () => {
      if (token.current !== mine) throw STOPPED;
    };
    const wait = async (ms: number) => {
      const t0 = performance.now();
      while (performance.now() - t0 < ms) {
        await frame();
        check();
      }
    };
    const put = (hop = 0) => {
      el.style.transform = `translate(${pos.current.x}px, ${pos.current.y - hop}px)`;
    };
    const walk = async (x: number, y: number) => {
      const { x: x0, y: y0 } = pos.current;
      const d = Math.hypot(x - x0, y - y0);
      if (still || d < 5) {
        Object.assign(pos.current, { x, y });
        put();
        return;
      }
      const ms = Math.min(1800, (d / (el.offsetWidth * 2.2)) * 1000 + 160);
      const t0 = performance.now();
      for (let k = 0; k < 1;) {
        await frame();
        check();
        k = Math.min(1, (performance.now() - t0) / ms);
        const ease = k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2;
        Object.assign(pos.current, { x: x0 + (x - x0) * ease, y: y0 + (y - y0) * ease });
        pose(`walk_${Math.floor((performance.now() - t0) / 70) % 8}` as Pose, x < x0);
        put(Math.abs(Math.sin((performance.now() - t0) / 90)) * 5);
      }
      put();
    };
    /** Beside the element, beak towards it; above or below when neither side has room. */
    const place = (s: Spot | null): [number, number, boolean] => {
      const size = el.offsetWidth, W = host.clientWidth, H = host.clientHeight;
      const b = box.getBoundingClientRect(), o = host.getBoundingClientRect();
      const clampY = (y: number) => Math.max(0, Math.min(H - size, y));
      if (!s) return [Math.max(0, b.left - o.left + b.width * 0.06), clampY(b.top - o.top + b.height * 0.9 - size), false];
      const x = b.left - o.left + s.x * b.width, y = b.top - o.top + s.y * b.height, w = s.w * b.width, h = s.h * b.height;
      if (x - size * 0.84 >= -size * 0.1) return [x - size * 0.84, clampY(y + h / 2 - size * 0.58), false];
      if (x + w + size * 0.84 <= W + size * 0.1) return [x + w - size * 0.16, clampY(y + h / 2 - size * 0.58), true];
      return [Math.min(W - size, x + w * 0.65), clampY(y + h + size * 0.9 <= H ? y + h - size * 0.1 : y - size * 0.92), false];
    };

    (async () => {
      setMarked(false);
      const size = el.offsetWidth;
      if (pos.current.shot !== shot) {
        const from = still ? pos.current : { x: -size, y: Math.max(0, host.clientHeight * 0.6 - size / 2) };
        Object.assign(pos.current, { x: from.x, y: from.y, shot });
        put();
      }
      el.style.opacity = "1";
      if (!stop) {
        // Live, nothing new to show: she keeps looking around the page the browser is on.
        const path = [[0.15, 0.3], [0.6, 0.45], [0.3, 0.7], [0.75, 0.2]];
        for (let i = 0; live; i++) {
          const [fx, fy] = path[i % path.length];
          await walk(fx * (host.clientWidth - size), fy * (host.clientHeight - size));
          pose("w_look");
          await wait(still ? 4000 : 900);
        }
        return;
      }
      const [x, y, flip] = place(stop.spot);
      await walk(x, y);
      pose("w_look", flip);
      await wait(still ? 0 : 420);
      setMarked(true);
      pose(stop.severity === "high" || stop.severity === "critical" ? "w_shock" : stop.severity === "info" ? "w_idle" : "w_tap", flip);
      if (done) pose("w_cheer", flip);
      if (!playing) return;
      await wait(3200 + Math.min(3800, (stop.title.length + stop.detail.length) * 28));
      if (at + 1 < stops.length || live) {
        setAt(at + 1);
      } else {
        held.current = true;
        setDone(true);
        setPlaying(false);
      }
    })().catch((e) => {
      if (e !== STOPPED) throw e;
    });
    const onResize = () => {
      if (!stop) return;
      const [x, y] = place(stop.spot);
      Object.assign(pos.current, { x, y });
      put();
    };
    let first = true;
    const guard = new ResizeObserver(() => {
      if (first) first = false;
      else onResize();
    });
    guard.observe(host);
    return () => {
      token.current++;
      guard.disconnect();
    };
    // `stop?.id` and not `stop`: polling a live run makes new objects for the same finding.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shot, loaded, stop?.id, playing, live, at, done, pose]);

  if (!shot) return null;
  const go = (to: number) => {
    setPlaying(false);
    held.current = true;
    setDone(false);
    setAt(Math.max(0, Math.min(stops.length - 1, to)));
  };
  const phone = ["phone", "tablet"].includes(stop?.spot?.device ?? "") ? stop?.spot?.device : undefined; // an upright picture

  return (
    <div className="patrol" data-testid="owl-patrol" data-live={live || undefined}>
      <div className="patrol-stage" ref={stage} dir="ltr" aria-hidden="true">
        <div className="patrol-picture" ref={picture} data-phone={phone}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            key={shot}
            src={src(shot)}
            alt=""
            width={phone === "tablet" ? 820 : phone ? 390 : 1280}
            height={phone === "tablet" ? 1180 : phone ? 844 : 800}
            onLoad={() => setLoaded(shot)}
            // A picture that was already in the cache can finish before React attaches onLoad.
            ref={(el) => {
              if (el?.complete && el.naturalWidth && loaded !== shot) setLoaded(shot);
            }}
          />
          {stop?.spot && marked && (
            <i className="patrol-mark" data-sev={stop.severity} data-testid="patrol-mark" style={{
              left: `${stop.spot.x * 100}%`, top: `${stop.spot.y * 100}%`,
              width: `${stop.spot.w * 100}%`, height: `${stop.spot.h * 100}%`,
            }} />
          )}
        </div>
        <div className="patrol-owl" ref={owl} style={{ opacity: 0 }}>
          {POSES.map((p) => (
            // eslint-disable-next-line @next/next/no-img-element
            <img key={p} data-pose={p} src={`/owl/${p}.webp`} alt="" className={p === "w_idle" ? "on" : undefined} />
          ))}
        </div>
      </div>

      <div className="patrol-side">
        {stop ? (
          <div className="patrol-card" aria-live={playing ? "off" : "polite"} data-testid="patrol-card">
            <p className="patrol-count">
              <SeverityBadge severity={stop.severity} />
              <span>
                {formatNumber(at + 1, lang)} / {formatNumber(stops.length, lang)}
                {phone ? ` · ${t(phone === "tablet" ? "patrol.tablet" : "patrol.phone")}` : ""}
              </span>
            </p>
            <h3>{stop.title}</h3>
            <p>{stop.detail}</p>
            {stop.why && <p className="patrol-why">{stop.why}</p>}
            {stop.fix && (
              <p className="patrol-fix">
                <b>{t("howToFix")}</b> {stop.fix}
              </p>
            )}
            {!stop.spot && <p className="help">{t("patrol.wholePage")}</p>}
            {stop.url && <p className="mono help" dir="ltr">{stop.url}</p>}
          </div>
        ) : (
          <div className="patrol-card" data-testid="patrol-card">
            <h3>{t("patrol.looking")}</h3>
            {latest && <p className="mono help" dir="ltr">{latest.url}</p>}
          </div>
        )}
        {stops.length > 0 && (
          <div className="patrol-controls">
            <button type="button" className="button small" data-testid="patrol-play" onClick={() => {
              held.current = true;
              if (done) {
                setDone(false);
                setAt(0);
              }
              setPlaying((p) => !p);
            }}>
              <Icon name={playing ? "pause" : "play"} size={16} /> {playing ? t("patrol.pause") : done ? t("patrol.again") : t("patrol.play")}
            </button>
            <button type="button" className="button secondary small" onClick={() => go(at - 1)} disabled={at <= 0}>
              {t("patrol.prev")}
            </button>
            <button type="button" className="button secondary small" onClick={() => go(at + 1)} disabled={at >= stops.length - 1}
              data-testid="patrol-next">
              {t("patrol.next")}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
