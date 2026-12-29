"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { RunDetail } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { fill } from "@/lib/i18n-live";
import { EMPTY, loadRecording, reduce, type Box, type CursorEvent, type LiveState, type Recording } from "@/lib/live";
import { formatNumber } from "@/app/ui";
import { Icon } from "@/components/Icon";
import { Stage, type StageHandle } from "./Stage";
import { Address, NowCard, Tabs, addressAt, clock } from "./Panels";

/** Quiet stretches longer than this are shortened to it when "skip quiet time" is on. */
const QUIET_S = 0.9;
const SPEEDS = [0.5, 1, 2, 4];

/** Playback time of every event: real time, or real time with the quiet stretches shortened. */
function timesOf(rec: Recording, skip: boolean): number[] {
  let t = 0;
  return rec.events.map((e, i) => {
    const gap = i ? Math.max(0, e.at - rec.events[i - 1].at) : 0;
    t += skip ? Math.min(gap, QUIET_S) : gap;
    return t;
  });
}

/** Index of the last event at or before a playback time. */
function indexAt(times: number[], t: number): number {
  let lo = 0, hi = times.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (times[mid] <= t) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}

export type Moment = { fingerprint: string; step: number | null; n: number };

/** The finished scan played back in the same window as the live picture, and always labelled as a recording. */
export function Player({ run, moment }: { run: RunDetail; moment: Moment | null }) {
  const { t, lang } = usePrefs();
  const stage = useRef<StageHandle | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const [rec, setRec] = useState<Recording | null>(null);
  const [phase, setPhase] = useState<"idle" | "loading" | "ready" | "failed">("idle");
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [skip, setSkip] = useState(true);
  const [shown, setShown] = useState<{ state: LiveState; at: number; clock: number }>({ state: EMPTY, at: 0, clock: 0 });
  const pos = useRef({ t: 0, index: -1, state: EMPTY });

  // Load when the player is on screen.
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const abort = new AbortController();
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      setPhase("loading");
      loadRecording(run.id, abort.signal, (r) => stage.current?.picture(r.events.find((x) => x.picture)?.picture ?? new Blob()))
        .then((r) => {
          setRec(r);
          setPhase("ready");
        })
        .catch(() => !abort.signal.aborted && setPhase("failed"));
    }, { rootMargin: "300px" });
    io.observe(el);
    return () => {
      io.disconnect();
      abort.abort();
    };
  }, [run.id]);

  const times = useMemo(() => (rec ? timesOf(rec, skip) : []), [rec, skip]);
  const total = times[times.length - 1] ?? 0;

  /** Go to a playback time: forwards by applying events, backwards by starting over. */
  const seek = useCallback((to: number, jump: boolean) => {
    if (!rec || !times.length) return;
    const t = Math.max(0, Math.min(times[times.length - 1], to));
    const index = indexAt(times, t);
    const p = pos.current;
    if (index < p.index) Object.assign(p, { index: -1, state: EMPTY });
    let picture: Blob | null = null, cursor: CursorEvent | null = null, target: Box | null = null;
    for (let i = p.index + 1; i <= index; i++) {
      const e = rec.events[i];
      if (e.picture) {
        picture = e.picture;
        p.state = reduce(p.state, e);
      }
      else if (e.type === "cursor" || e.type === "target") {
        if (jump) {
          if (e.type === "cursor") cursor = e as unknown as CursorEvent;
          else target = (e as unknown as { box: Box }).box;
        } else stage.current?.show(e as unknown as CursorEvent);
      } else {
        if (e.type === "action") target = null;
        p.state = reduce(p.state, e);
      }
    }
    if (picture) stage.current?.picture(picture);
    if (jump) stage.current?.place(cursor, target);
    p.index = index;
    p.t = t;
    setShown({ state: p.state, at: t, clock: rec.events[index].at + (skip ? 0 : t - times[index]) });
  }, [rec, times, skip]);

  // The first picture, and the same moment again when "skip quiet time" changes the time scale.
  const scale = useRef<number[]>([]);
  useEffect(() => {
    if (!times.length) return;
    const i = pos.current.index;
    // Chromium's first picture is the empty tab: open on the second one, the site itself.
    const first = rec!.events.flatMap((e, j) => (e.picture ? [j] : [])).slice(0, 2).pop() ?? 0;
    const keep = times[scale.current.length === times.length && i >= 0 ? i : first];
    scale.current = times;
    Object.assign(pos.current, { index: -1, state: EMPTY });
    seek(keep, true);
  }, [rec, times, seek]);

  useEffect(() => {
    if (!playing) return;
    let last = performance.now(), raf = 0, painted = 0;
    const step = (now: number) => {
      const dt = Math.min(0.25, (now - last) / 1000); // a background tab must not make it jump
      last = now;
      pos.current.t += dt * speed;
      if (now - painted > 60) {
        painted = now;
        seek(pos.current.t, false);
      }
      if (pos.current.t >= total) {
        seek(total, false);
        setPlaying(false);
      } else raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [playing, speed, total, seek]);

  // Findings as marks on the bar; those close together share one mark, coloured by the most severe.
  const marks = useMemo(() => {
    if (!rec) return [];
    const rank = ["critical", "high", "medium", "low"];
    const out: { at: number; severity: string; titles: string[]; ids: string[]; step: number | null }[] = [];
    rec.events.forEach((e, i) => {
      if (e.type !== "finding" || e.severity === "info") return;
      const text = e.text as Record<string, { title: string }> | undefined;
      const title = text?.[lang]?.title ?? text?.en?.title ?? String(e.kind);
      const last = out[out.length - 1];
      if (last && total && (times[i] - last.at) / total < 0.012) {
        last.titles.push(title);
        last.ids.push(String(e.fingerprint));
        if (rank.indexOf(String(e.severity)) < rank.indexOf(last.severity)) last.severity = String(e.severity);
      } else out.push({ at: times[i], severity: String(e.severity), titles: [title], ids: [String(e.fingerprint)], step: (e.step as number) ?? null });
    });
    return out;
  }, [rec, times, total, lang]);

  /** Where to start watching a problem: when the step that found it began. */
  const lead = useCallback((at: number, step: number | null) => {
    if (!rec) return at;
    const i = rec.events.findIndex((e) => e.type === "action" && e.step === step && e.phase !== "done");
    return i >= 0 ? Math.max(0, times[i] - 0.3) : Math.max(0, at - 2);
  }, [rec, times]);

  const asked = useRef(0);
  useEffect(() => {
    if (!rec || !moment || asked.current === moment.n) return;
    asked.current = moment.n;
    const i = rec.events.findIndex((e) => e.type === "finding" && e.fingerprint === moment.fingerprint);
    const step = i >= 0 ? (rec.events[i].step as number) ?? moment.step : moment.step;
    seek(lead(i >= 0 ? times[i] : 0, step), true);
    setPlaying(true);
  }, [moment, rec, times, seek, lead]);

  const ended = phase === "ready" && shown.at >= total - 0.01;
  const starts = marks.map((m) => lead(m.at, m.step));
  const next = marks.findIndex((m, i) => starts[i] > shown.at + 0.05);
  const jump = (i: number) => {
    seek(starts[i], true);
    setPlaying(true);
  };
  const prev = starts.reduce((found, s, i) => (s < shown.at - 1.2 ? i : found), -1);
  const current = shown.state;
  const pictures = rec?.events.some((e) => e.picture) ?? true;

  return (
    <div className="player" ref={root} data-testid="player" data-phase={phase} data-playing={playing || undefined}>
      <section className="window" aria-label={t("rec.title")}>
        <header className="window-bar">
          <p className="tag tag-recording" data-testid="recording-badge"><i aria-hidden="true" />{t("rec.tag")}</p>
          <Address url={addressAt(current, run.target_url)} label={t("ops.address")} />
        </header>
        <Tabs tabs={current.tabs} />
        <Stage ref={stage} label={t("rec.title")}
          hint={phase === "failed" ? t("rec.failed") : phase === "ready" && !pictures ? t("rec.empty") : t("rec.loading")} />
        <div className="transport">
          <button type="button" className="transport-play" disabled={phase !== "ready"} data-testid="rec-play"
            onClick={() => {
              if (ended) seek(0, true);
              setPlaying(!playing);
            }} aria-label={t(playing ? "rec.pause" : ended ? "rec.again" : "rec.play")}>
            <Icon name={playing ? "pause" : "play"} size={22} />
          </button>
          <div className="seek" dir="ltr">
            <div className="seek-marks">
              {marks.map((m, i) => (
                <button key={i} type="button" tabIndex={-1} aria-hidden="true" data-sev={m.severity} title={m.titles.join("\n")}
                  style={{ left: `${total ? (m.at / total) * 100 : 0}%` }} onClick={() => jump(i)} data-testid="rec-mark" />
              ))}
            </div>
            <input type="range" min={0} max={Math.max(0.1, total)} step={0.1} value={shown.at} disabled={phase !== "ready"}
              aria-label={t("rec.seek")} aria-valuetext={`${clock(shown.at, lang)} / ${clock(total, lang)}`}
              style={{ ["--done" as string]: `${total ? (shown.at / total) * 100 : 0}%` }}
              onChange={(e) => {
                setPlaying(false);
                seek(Number(e.target.value), true);
              }} data-testid="rec-seek" />
          </div>
          <span className="transport-time" data-testid="rec-time"><bdi>{clock(shown.at, lang)} / {clock(total, lang)}</bdi></span>
        </div>
        <div className="transport-more">
          <button type="button" className="bar-button wide" disabled={prev < 0} onClick={() => jump(prev)}>{t("rec.prev")}</button>
          <button type="button" className="bar-button wide" disabled={next < 0} onClick={() => jump(next)} data-testid="rec-next">{t("rec.next")}</button>
          <label className="transport-check">
            <input type="checkbox" checked={skip} onChange={(e) => setSkip(e.target.checked)} data-testid="rec-skip" /> {t("rec.skip")}
          </label>
          <label className="transport-speed">
            {t("rec.speed")}
            <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} data-testid="rec-speed">
              {SPEEDS.map((s) => <option key={s} value={s}>{formatNumber(s, lang)}×</option>)}
            </select>
          </label>
        </div>
      </section>
      <div className="player-side">
        <p className="help">{t("rec.lead")}</p>
        {(current.action || current.thinking) && <NowCard action={current.action} thinking={current.thinking} now={() => shown.clock} idle="—" title={t("rec.moment")} />}
        <PlayerFindings state={current} />
      </div>
    </div>
  );
}

/** What had been found up to this moment, newest first. */
function PlayerFindings({ state }: { state: LiveState }) {
  const { t, lang } = usePrefs();
  const list = state.findings.filter((f) => f.severity !== "info").slice(-4).reverse();
  if (!list.length) return null;
  return (
    <div className="player-found">
      <h3>{t("rec.found")}</h3>
      <ul className="probs">
        {list.map((f) => (
          <li key={f.fingerprint} data-sev={f.severity}>
            <p className="prob-title" dir="auto">{f.text?.[lang]?.title ?? f.text?.en?.title ?? f.kind}</p>
            <p className="help">{t(`sev.${f.severity}`)}{f.step !== null && <>{lang === "ar" ? "،" : ","} {fill(t("prob.atStep"), { n: formatNumber(f.step, lang) })}</>}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
