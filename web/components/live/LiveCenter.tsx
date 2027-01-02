"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError, type RunDetail } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { fill } from "@/lib/i18n-live";
import type { Conn, LiveState } from "@/lib/live";
import { Icon } from "@/components/Icon";
import { Stage, type StageHandle } from "./Stage";
import { useControl, useLive } from "./useLive";
import { ActionLog, Address, Budget, MissionList, NowCard, ProblemList, Tabs, Traffic, addressAt, problemsOf } from "./Panels";

/** The one word that says what the picture is. "Live" only while events really arrive. */
export function badgeOf(conn: Conn, s: LiveState, mine: boolean): string {
  if (conn !== "live") return conn;
  if (s.wanted !== s.browser) return s.wanted === "paused" ? "pausing" : s.wanted === "user_control" ? "taking" : "resuming";
  if (s.browser === "paused") return "paused";
  if (s.browser === "user_control") return mine ? "you" : "other";
  return "live";
}

const POSE: Record<string, string> = { live: "w_look", you: "w_cheer", other: "w_look", paused: "w_idle", pausing: "w_idle", lost: "w_shock", ended: "w_cheer" };

/** Seconds of scan time: the server counts them without pauses, this only ticks between its reports. */
function useScanSeconds(run: RunDetail, running: boolean): number {
  const reported = typeof run.usage.elapsed_seconds === "number" ? run.usage.elapsed_seconds : 0;
  const [extra, setExtra] = useState(0);
  useEffect(() => setExtra(0), [reported]);
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setExtra((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [running, reported]);
  return reported + extra;
}

export function LiveCenter({ run, onGone, onStop, stopping }: {
  run: RunDetail; onGone: () => void; onStop: () => void; stopping: boolean;
}) {
  const { t, lang } = usePrefs();
  const stage = useRef<StageHandle | null>(null);
  const live = useLive(run.id, stage, onGone);
  const { state, conn, now } = live;
  const control = useControl(run.id, live);
  const [asking, setAsking] = useState(false);
  const [big, setBig] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [text, setText] = useState("");
  const badge = badgeOf(conn, state, control.mine);
  const you = control.active;
  const guided = run.planner === "agent" && conn === "live" && run.status === "running";
  const skip = (what: "test" | "goal") => () => void api.guide(run.id, { skip: what }).catch(() => {});
  const addGoal = async (goal: string) => {
    try {
      await api.guide(run.id, { goal });
      return null;
    } catch (e) {
      return e instanceof ApiError && e.status === 429 ? t("plan.addLimit") : `${t("ctl.failed")} ${e instanceof Error ? e.message : String(e)}`;
    }
  };
  const seconds = useScanSeconds(run, conn === "live" && state.browser === "running" && run.status === "running");
  const give = useRef<HTMLButtonElement>(null);
  const root = useRef<HTMLDivElement>(null);

  // Taking control moves the keyboard into the picture; giving it back removes the zoom.
  useEffect(() => {
    if (!you) return setZoom(1);
    root.current?.querySelector<HTMLElement>("canvas")?.focus({ preventScroll: true });
    // On a phone the banner and the text field need the room above the picture.
    if (matchMedia("(max-width: 760px)").matches) root.current?.querySelector(".window")?.scrollIntoView({ block: "start" });
  }, [you]);
  const { input: send } = control;

  // Screen readers hear state changes and new problems, one short sentence each, and nothing else.
  const { problems } = problemsOf(state, lang);
  const newest = problems.find((p) => p.status === "confirmed");
  const [said, setSaid] = useState("");
  const told = useRef({ badge: "", problem: "" });
  useEffect(() => {
    const id = setTimeout(() => {
      if (told.current.badge !== badge) setSaid(t(`conn.${badge}`));
      else if (newest && told.current.problem !== newest.id) setSaid(fill(t("prob.new"), { title: newest.title }));
      told.current = { badge, problem: newest?.id ?? "" };
    }, 1200);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [badge, newest?.id]);

  const note = badge === "pausing" || badge === "taking" ? t("ctl.pausingNote") : badge === "paused" ? t("ctl.pausedNote")
    : badge === "you" ? t("ctl.youNote") : badge === "other" ? t("ctl.otherNote")
    : badge === "lost" || badge === "asleep" || badge === "denied" || badge === "full" ? t(`conn.${badge}Note`) : null;
  const key = (k: string) => () => send({ kind: "key", key: k });
  const [latest, who] = (state.notes.at(-1) ?? "").split(":", 2);

  return (
    <div className="ops" ref={root} data-testid="live-center" data-conn={conn} data-state={badge} data-big={big || undefined}>
      <div className="visually-hidden" aria-live="polite" data-testid="live-announcer">{said}</div>
      <Budget steps={state.action?.step ?? run.steps.length} maxSteps={run.max_steps} seconds={seconds} maxSeconds={run.max_seconds}
        cost={Number(run.usage.ai_cost_usd ?? 0)} maxCost={run.max_ai_cost_usd} use={state.use} />

      <section className="window" aria-label={t("ops.stage")}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img className="window-owl" src={`/owl/${POSE[badge] ?? "w_idle"}.webp`} alt="" width={96} height={96} />
        <header className="window-bar">
          <p className={`tag tag-${badge}`} data-testid="live-badge"><i aria-hidden="true" />{t(`conn.${badge}`)}</p>
          <Address url={addressAt(state, run.target_url)} label={t("ops.address")} />
          <button type="button" className="bar-button" aria-pressed={big} onClick={() => setBig(!big)} title={t(big ? "ops.shrink" : "ops.expand")}>
            <Icon name={big ? "shrink" : "expand"} size={18} label={t(big ? "ops.shrink" : "ops.expand")} />
          </button>
        </header>
        <Tabs tabs={state.tabs} use={you ? send : null} />

        {(note || control.problem) && (
          <div className={`banner banner-${badge}`} data-testid="stage-banner">
            <p>
              {note && <><b>{t(`conn.${badge}`)}.</b> {note}</>}
              {control.problem && <span role="alert"> {control.problem.code === "held" ? t("ctl.otherHolds") : control.problem.code === "lost" ? t("ctl.lostControl")
                : `${t("ctl.failed")} ${control.problem.text}`}</span>}
            </p>
            {control.mine && (
              <button ref={give} type="button" className="button small" onClick={() => control.act("release")} disabled={control.busy} data-testid="give-back">
                <Icon name="release" size={16} /> {t("ctl.give")}
              </button>
            )}
          </div>
        )}

        {latest && <p className="banner" role="status" data-testid="live-note">{fill(t(`note.${latest}`), { role: who ?? "" })}</p>}

        <Stage ref={stage} label={t("ops.picture")} input={you ? send : null} zoom={zoom}
          dim={conn !== "live" && conn !== "connecting"}
          hint={run.status === "queued" ? t("ops.queued") : t("ops.waitingPicture")} />

        {you && (
          <div className="person" data-testid="person-tools">
            <p className="help person-touch">{t("ctl.youTouch")}</p>
            <form onSubmit={(e) => {
              e.preventDefault();
              if (text) send({ kind: "text", text });
              setText("");
            }}>
              <input aria-label={t("ctl.typeLabel")} placeholder={t("ctl.typeLabel")} value={text} maxLength={500} dir="auto"
                autoComplete="off" autoCapitalize="off" onChange={(e) => setText(e.target.value)} data-testid="person-text" />
              <button type="submit" className="bar-button wide">{t("ctl.type")}</button>
              <button type="button" className="bar-button wide" onClick={key("Enter")}>{t("ctl.enter")}</button>
              <button type="button" className="bar-button wide" onClick={key("Backspace")}>{t("ctl.backspace")}</button>
            </form>
            <div className="person-row">
              <button type="button" className="bar-button wide" onClick={() => send({ kind: "back" })}>{t("ctl.back")}</button>
              <button type="button" className="bar-button" onClick={() => send({ kind: "scroll", x: 0.5, y: 0.5, dy: -500 })} title={t("ctl.up")}><Icon name="up" size={18} label={t("ctl.up")} /></button>
              <button type="button" className="bar-button" onClick={() => send({ kind: "scroll", x: 0.5, y: 0.5, dy: 500 })} title={t("ctl.down")}><Icon name="down" size={18} label={t("ctl.down")} /></button>
              <button type="button" className="bar-button" onClick={() => setZoom(zoom > 1 ? 1 : 2.4)} aria-pressed={zoom > 1} title={t(zoom > 1 ? "ctl.zoomOut" : "ctl.zoom")}>
                <Icon name={zoom > 1 ? "zoomOut" : "zoomIn"} size={18} label={t("ctl.zoom")} />
              </button>
            </div>
          </div>
        )}

        <footer className="dock" role="group" aria-label={t("ctl.group")}>
          {asking || stopping || run.cancel_requested ? (
            <>
              <p className="dock-ask">{stopping || run.cancel_requested ? t("ctl.stopping") : t("ctl.stopAsk")}</p>
              {!stopping && !run.cancel_requested && (
                <>
                  <button type="button" className="dock-button danger" onClick={onStop} data-testid="stop-yes">{t("ctl.stopYes")}</button>
                  <button type="button" className="dock-button" onClick={() => setAsking(false)} autoFocus>{t("ctl.stopNo")}</button>
                </>
              )}
            </>
          ) : (
            <>
              {!control.mine && (state.wanted === "running" ? (
                <button type="button" className="dock-button" onClick={() => control.act("pause")} disabled={control.busy || conn !== "live"} data-testid="pause">
                  <Icon name="pause" size={18} /> {t("ctl.pause")}
                </button>
              ) : state.wanted === "paused" ? (
                <button type="button" className="dock-button main" onClick={() => control.act("resume")} disabled={control.busy || conn !== "live"} data-testid="resume">
                  <Icon name="play" size={18} /> {t("ctl.resume")}
                </button>
              ) : null)}
              {!control.mine && (
                <button type="button" className="dock-button" onClick={() => control.act("takeover")} disabled={control.busy || conn !== "live"} data-testid="take-control">
                  <Icon name="pointer" size={18} /> {t("ctl.take")}
                </button>
              )}
              {you && <p className="help person-keys">{t("ctl.youKeys")}</p>}
              <button type="button" className="dock-button danger end" onClick={() => setAsking(true)} data-testid="stop">
                <Icon name="stop" size={18} /> {t("ctl.stop")}
              </button>
            </>
          )}
        </footer>
      </section>

      <div className="ops-side">
        <div className="ops-side-in">
          <NowCard action={state.action} goal={state.goal} thinking={state.thinking} now={now} idle={run.status === "queued" ? t("ops.queued") : conn === "ended" ? t("ops.finishing") : t("now.start")} onSkip={guided ? skip("test") : undefined} />
          <ProblemList state={state} />
          {(state.missions.length > 0 || guided) && (
            <MissionList missions={state.missions} site={state.site} onSkip={guided ? skip("goal") : undefined} onAdd={guided && run.agent?.model?.provider !== "none" ? addGoal : undefined} />
          )}
        </div>
      </div>

      <ActionLog state={state} start={run.started_at} />
      <Traffic state={state} />
    </div>
  );
}
