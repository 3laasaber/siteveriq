"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, type Finding } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { fill } from "@/lib/i18n-live";
import { addressAt, loadClip, pathOf, reduce, EMPTY, type Clip, type CursorEvent, type LiveAction, type LiveState } from "@/lib/live";
import { formatNumber } from "@/app/ui";
import { Icon } from "@/components/Icon";
import { Stage, type StageHandle } from "@/components/live/Stage";
import { ActionText, Address, clock } from "@/components/live/Panels";
import type { Spot } from "@/components/OwlPatrol";
import { titleOf } from "./Verdict";

const QUIET_S = 0.9;
const SHORTEST_S = 3; // a fixed check is over in half a second: it is slowed down until it can be followed

/** How far to go in on the place, so that it can be read and what is around it stays in view. */
const near = (s: Spot) => Math.max(1, Math.min(2, 0.5 / Math.max(s.w, s.h)));

type Line = { at: number; action?: LiveAction; again?: boolean; saw?: string; ours?: boolean };

/** When each event is shown, the lines beside the picture, and how much slower than in reality it plays. */
function script(clip: Clip, result: string) {
  let t = 0;
  const raw = clip.events.map((e, i) => (t += i ? Math.min(QUIET_S, Math.max(0, e.at - clip.events[i - 1].at)) : 0));
  const slow = t > 0 && t < SHORTEST_S ? Math.min(4, SHORTEST_S / t) : 1;
  const times = raw.map((x) => x * slow);
  const lines: Line[] = [];
  let again = false;
  clip.events.forEach((e, i) => {
    if (clip.againAt !== null && e.at >= clip.againAt && !again) {
      again = true;
      lines.push({ at: times[i], again });
    }
    if (again) return; // the same steps once more: one line says it
    if (e.type === "action" && e.phase === "start" && !e.test) {
      lines.push({ at: times[i], action: { ...(e as unknown as LiveAction), label: String(e.label ?? ""), done: true } });
    } else if (e.type === "suspect" && e.observed) lines.push({ at: times[i], saw: String(e.observed) });
  });
  const total = times[times.length - 1] ?? 0;
  if (!lines.some((l) => l.saw)) lines.push({ at: total, saw: result, ours: true });
  return { times, lines, slow, total };
}

/**
 * One problem: the place marked on the page, and the piece of the scan's own recording that shows how it was found.
 * The recording ends on the marked place.
 */
export function HowFound({ f, runId, recorded }: { f: Finding; runId: string; recorded: boolean }) {
  const { t, lang } = usePrefs();
  const spot = (f.evidence.spot as Spot | undefined) ?? null;
  const shot = spot?.shot ?? (typeof f.evidence.screenshot === "string" ? f.evidence.screenshot : null);
  const stage = useRef<StageHandle | null>(null);
  const playButton = useRef<HTMLButtonElement>(null);
  const [clip, setClip] = useState<Clip | null>(null);
  const [mode, setMode] = useState<"place" | "loading" | "play" | "pause" | "failed">("place");
  const [now, setNow] = useState<{ t: number; state: LiveState }>({ t: 0, state: EMPTY });
  const pos = useRef({ t: 0, index: -1, state: EMPTY });
  const result = f.text?.[lang]?.detail ?? f.detail;
  const plan = useMemo(() => (clip ? script(clip, result) : null), [clip, result]);

  const seek = useCallback((to: number, jump: boolean) => {
    if (!clip || !plan) return;
    const p = pos.current;
    p.t = Math.max(0, Math.min(plan.total, to));
    if (jump) Object.assign(p, { index: -1, state: EMPTY });
    let picture: Blob | null = null, cursor: CursorEvent | null = null;
    for (; p.index + 1 < clip.events.length && plan.times[p.index + 1] <= p.t + 1e-6; p.index++) {
      const e = clip.events[p.index + 1];
      if (e.picture) picture = e.picture;
      if (e.type === "cursor" && jump) cursor = e as unknown as CursorEvent;
      else if ((e.type === "cursor" || e.type === "target") && !jump) stage.current?.show(e as unknown as CursorEvent);
      p.state = reduce(p.state, e);
    }
    // The first picture of the piece stands in until its moment comes.
    picture ??= jump ? clip.events.find((e) => e.picture)?.picture ?? null : null;
    if (picture) stage.current?.picture(picture);
    if (jump) stage.current?.place(cursor, null);
    setNow({ t: p.t, state: p.state });
  }, [clip, plan]);

  useEffect(() => {
    if (mode !== "play" || !plan) return;
    let last = performance.now(), raf = 0, painted = 0, at = pos.current.t;
    const step = (now: number) => {
      at += Math.min(0.25, (now - last) / 1000); // a background tab must not make it jump
      last = now;
      if (now - painted > 50) {
        painted = now;
        seek(at, false);
      }
      if (at < plan.total + 0.7) raf = requestAnimationFrame(step);
      else {
        seek(plan.total, false);
        setMode(shot ? "place" : "pause");
      }
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [mode, plan, seek, shot]);

  const alive = useRef<AbortController | null>(null);
  useEffect(() => () => alive.current?.abort(), []);
  // Playing starts once the picture area is there to draw on.
  const [start, setStart] = useState<number | null>(null);
  useEffect(() => {
    if (start === null || !clip) return;
    seek(start, true);
    setStart(null);
    setMode("play");
  }, [start, clip, seek]);
  const play = (from: number) => {
    playButton.current?.focus({ preventScroll: true });
    if (clip) return setStart(from);
    setMode("loading");
    alive.current?.abort();
    const mine = (alive.current = new AbortController());
    loadClip(runId, f.fingerprint, mine.signal).then(
      (c) => {
        setClip(c);
        setStart(from);
      },
      () => !mine.signal.aborted && setMode("failed"),
    );
  };

  const path = f.url ? pathOf(f.url) : "";
  const where = !shot ? "how.unseen" : spot ? "how.marked" : "how.whole";
  const [before, after] = t(where).split("{path}");
  const place = <p className="how-where" data-testid="how-where"><Icon name="pointer" size={16} /> <span>{before}<bdi className="path" dir="ltr">{path}</bdi>{after}</span></p>;
  if (!shot) return <div className="how">{place}</div>;

  const showing = mode === "play" || mode === "pause";
  const current = plan ? plan.lines.findLastIndex((l) => l.at <= now.t + 0.01) : -1;
  const phone = ["phone", "tablet"].includes(spot?.device ?? "") ? spot?.device : undefined; // an upright picture
  return (
    <figure className="how" data-testid="how-found" data-mode={mode}>
      <div className="window">
        <header className="window-bar">
          {showing ? <p className="tag tag-recording"><i aria-hidden="true" />{t("rec.tag")}</p> : <p className="tag"><Icon name="pointer" size={16} /> {t("how.place")}</p>}
          <Address url={showing ? addressAt(now.state, f.url ?? "") : f.url ?? ""} label={t("ops.address")} />
        </header>
        <div className="how-picture">
          {clip && <Stage ref={stage} label={`${t("rec.tag")}: ${titleOf(f, lang)}`} />}
          {!showing && (
            <div className="how-place" dir="ltr">
              <a href={api.artifactUrl(runId, shot)} target="_blank" rel="noopener noreferrer" data-phone={phone}
                style={spot ? { ["--near" as string]: near(spot), transformOrigin: `${(spot.x + spot.w / 2) * 100}% ${(spot.y + spot.h / 2) * 100}%` } : undefined}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={api.artifactUrl(runId, shot)} alt={`${t("how.place")}: ${titleOf(f, lang)}`} width={phone === "tablet" ? 820 : phone ? 390 : 1280} height={phone === "tablet" ? 1180 : phone ? 844 : 800} />
                {spot && <i className="patrol-mark" data-sev={f.severity} data-testid="how-mark" aria-hidden="true"
                  style={{ left: `${spot.x * 100}%`, top: `${spot.y * 100}%`, width: `${spot.w * 100}%`, height: `${spot.h * 100}%` }} />}
              </a>
            </div>
          )}
        </div>
        {recorded && (
          <div className="transport how-transport">
            <button ref={playButton} type="button" className="how-play" aria-disabled={mode === "loading" || undefined} data-testid="how-play"
              onClick={() => (mode === "loading" ? undefined : mode === "play" ? setMode("pause") : mode === "pause" && plan && now.t < plan.total ? setMode("play") : play(0))}>
              <Icon name={mode === "play" ? "pause" : "play"} size={20} />
              {t(mode === "loading" ? "rec.loading" : mode === "play" ? "how.pause" : mode === "pause" ? "how.go" : clip ? "how.again" : "how.watch")}
            </button>
            {plan && (
              <>
                <div className="seek" dir="ltr">
                  <input type="range" min={0} max={plan.total} step={0.1} value={now.t} aria-label={t("rec.seek")}
                    aria-valuetext={`${clock(now.t, lang)} / ${clock(plan.total, lang)}`} style={{ ["--done" as string]: `${(now.t / plan.total) * 100}%` }}
                    onChange={(e) => {
                      setMode("pause");
                      seek(Number(e.target.value), true);
                    }} data-testid="how-seek" />
                </div>
                <span className="transport-time"><bdi>{clock(now.t, lang)} / {clock(plan.total, lang)}</bdi></span>
              </>
            )}
          </div>
        )}
      </div>
      <figcaption>
        {place}
        {mode === "failed" && <p className="how-failed" role="alert">{t("how.failed")}</p>}
        {plan && (
          <ol className="how-steps" aria-label={t("how.steps")} data-testid="how-steps">
            {plan.lines.map((l, i) => (
              <li key={i} aria-current={showing && i === current ? "step" : undefined} data-kind={l.again ? "again" : l.saw ? "saw" : undefined}>
                <button type="button" onClick={() => play(l.at)}>
                  {l.action ? <><ActionText a={l.action} />{l.action.value && <>: <bdi className="how-value">{l.action.value}</bdi></>}</>
                    : l.again ? t("how.repeat") : <><b>{t("how.saw")}</b> {l.ours ? l.saw : <bdi>{l.saw}</bdi>}</>}
                </button>
              </li>
            ))}
          </ol>
        )}
        {plan && plan.slow > 1.2 && <p className="help">{fill(t("how.slow"), { n: formatNumber(Math.round(plan.slow), lang) })}</p>}
      </figcaption>
    </figure>
  );
}
