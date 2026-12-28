"use client";

import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import { ApiError, api, type LiveInput } from "@/lib/api";
import { EMPTY, LiveFeed, type Conn, type LiveState } from "@/lib/live";
import type { StageHandle } from "./Stage";

/** The live connection of one running scan. Pictures go to the stage; everything else becomes React state. */
export function useLive(runId: string, stage: RefObject<StageHandle | null>, onGone: () => void) {
  const [view, setView] = useState<{ state: LiveState; conn: Conn }>({ state: EMPTY, conn: "connecting" });
  const feed = useRef<LiveFeed | null>(null);
  const gone = useRef(onGone);
  useEffect(() => {
    gone.current = onGone;
  });
  useEffect(() => {
    const f = new LiveFeed(runId, {
      visual: (e) => stage.current?.show(e),
      change: (state, conn) => setView({ state, conn }),
      gone: () => gone.current(),
    });
    feed.current = f;
    f.start();
    return () => f.stop();
  }, [runId, stage]);
  /** Seconds on the server's clock: the clocks of two machines are rarely equal. */
  const now = useCallback(() => Date.now() / 1000 + (feed.current?.clockOffset ?? 0), []);
  return { ...view, now };
}

/** Keeps input in order, one request at a time; moves and typed letters that pile up are joined. */
class InputLine {
  private waiting: LiveInput[] = [];
  private busy = false;
  constructor(private runId: string, private failed: (e: unknown) => void) {}

  push = (e: LiveInput) => {
    const last = this.waiting[this.waiting.length - 1];
    if (last && last.kind === e.kind && e.kind === "move") this.waiting[this.waiting.length - 1] = e;
    else if (last && last.kind === "text" && e.kind === "text" && (last.text! + e.text!).length <= 500) last.text! += e.text!;
    else if (last && last.kind === "scroll" && e.kind === "scroll") last.dy = Math.max(-2000, Math.min(2000, last.dy! + e.dy!));
    else this.waiting.push({ ...e });
    void this.send();
  };

  private async send() {
    if (this.busy) return;
    this.busy = true;
    while (this.waiting.length) {
      const e = this.waiting.shift()!;
      try {
        await api.input(this.runId, e);
      } catch (error) {
        this.waiting = [];
        this.failed(error);
      }
      // Pointer moves only matter for hover effects: a few a second are enough.
      if (e.kind === "move" && this.waiting.every((w) => w.kind === "move")) await new Promise((r) => setTimeout(r, 120));
    }
    this.busy = false;
  }
}

/** Pause, resume, take over and give back. `mine` is only true after the server confirmed it to this tab. */
export function useControl(runId: string, live: { state: LiveState; conn: Conn }) {
  const key = `live-mine:${runId}`;
  const [mine, setMine] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<{ code: "held" | "lost" | "other"; text?: string } | null>(null);
  useEffect(() => setMine(sessionStorage.getItem(key) === "1"), [key]);
  const own = useCallback((v: boolean) => {
    setMine(v);
    if (v) sessionStorage.setItem(key, "1");
    else sessionStorage.removeItem(key);
  }, [key]);

  // The browser went back to work without this person giving it back (time limit, or another tab).
  const { browser, wanted } = live.state;
  const had = useRef(false);
  useEffect(() => {
    if (browser === "user_control") had.current = true;
    else if (had.current && wanted !== "user_control") {
      had.current = false;
      own(false);
    }
  }, [browser, wanted, own]);

  const act = async (action: "pause" | "resume" | "takeover" | "release") => {
    setBusy(true);
    setProblem(null);
    try {
      const r = await api.control(runId, action);
      own(r.mine);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setProblem({ code: "held", text: e.message });
      else setProblem({ code: "other", text: e instanceof Error ? e.message : String(e) });
    }
    setBusy(false);
  };

  const line = useRef<InputLine | null>(null);
  useEffect(() => {
    line.current = new InputLine(runId, (e) => {
      if (e instanceof ApiError && e.status === 409) {
        own(false);
        setProblem({ code: "lost" });
      } else setProblem({ code: "other", text: e instanceof Error ? e.message : String(e) });
    });
  }, [runId, own]);
  const input = useCallback((e: LiveInput) => line.current?.push(e), []);
  const active = mine && browser === "user_control" && live.conn === "live";
  return { mine, active, busy, problem, act, input };
}
