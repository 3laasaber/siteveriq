import type { Finding, Mission, SiteInfo, Step, Suspect } from "./api";

/** Events of docs/live-contract.md. The recording holds the same events. */
export type Box = { x: number; y: number; w: number; h: number };
export type FrameEvent = { type: "frame"; at: number; seq?: number; jpeg: string; url?: string };
export type CursorEvent = { type: "cursor"; at: number; seq?: number; kind: "move" | "down" | "up"; x: number; y: number };
export type TargetEvent = { type: "target"; at: number; seq?: number; box: Box };
export type VisualEvent = FrameEvent | CursorEvent | TargetEvent;

export type LiveAction = {
  step: number; kind: string; label: string; reason?: string; expect?: string; value?: string;
  /** A whole test, made of the clicks and typing that follow it. */
  test?: boolean;
  /** Chosen by the model on the way to a goal. */
  goal?: boolean;
  mission?: string | null; at: number; done: boolean; ok?: boolean; observed?: string;
  /** The test ran, but says nothing about the site, for good or bad. */
  undecided?: boolean;
};
export type LiveFinding = Pick<Finding, "fingerprint" | "severity" | "kind" | "text"> & { step: number | null; at: number };
export type LiveSuspect = Suspect & { at: number };
export type Thinking = { about: string; model: string | null; at: number };
/** One request of the page to a server. The address comes without its values. */
export type NetCall = { method: string; url: string; status: number; kind: string; ms: number | null; at: number };
export type Use = { calls: number; tokens: number; cost_usd: number; memory_mb: number | null };
export type BrowserState = "running" | "paused" | "user_control";

export type LiveState = {
  browser: BrowserState;
  wanted: BrowserState;
  action: LiveAction | null;
  /** The test the current action belongs to. */
  goal: LiveAction | null;
  actions: LiveAction[];
  thinking: Thinking | null;
  site: SiteInfo | null;
  missions: Mission[];
  suspects: LiveSuspect[];
  findings: LiveFinding[];
  notes: string[];
  net: NetCall[];
  /** Errors the page itself reported. */
  errors: { text: string; at: number }[];
  use: Use | null;
  /** The page in the latest picture. */
  address: string | null;
  /** The browser's open tabs; `active` is the one in the picture. */
  tabs: { list: { title: string; url: string }[]; active: number };
  end: string | null;
};

export const EMPTY: LiveState = {
  browser: "running", wanted: "running", action: null, goal: null, actions: [], thinking: null, site: null, missions: [],
  suspects: [], findings: [], notes: [], net: [], errors: [], use: null, address: null, tabs: { list: [], active: 0 }, end: null,
};
const MAX_ACTIONS = 400;

type Raw = { type: string; at: number; seq?: number } & Record<string, unknown>;

function upsert<T extends { id: string }>(list: T[], item: T): T[] {
  const i = list.findIndex((x) => x.id === item.id);
  return i < 0 ? [...list, item] : list.map((x, j) => (j === i ? { ...x, ...item } : x));
}

/** One event applied to the state. Pictures and pointer moves return the same object, so nothing re-renders for them. */
export function reduce(s: LiveState, e: Raw): LiveState {
  switch (e.type) {
    case "hello": {
      const browser = (e.state as BrowserState) ?? "running";
      return { ...s, browser, wanted: browser };
    }
    case "state": {
      const browser = e.state as BrowserState;
      // The state the browser reached is also the last one that was asked for, unless a newer request is pending.
      return { ...s, browser, wanted: s.wanted === s.browser ? browser : s.wanted };
    }
    case "wanted":
      return { ...s, wanted: e.state as BrowserState };
    case "action": {
      const done = e.phase === "done";
      const a: LiveAction = {
        step: Number(e.step), kind: String(e.kind ?? ""), label: String(e.label ?? ""), at: e.at, done,
        ...(e.test ? { test: true } : {}), ...(e.goal ? { goal: true } : {}), ...pick(e, ["reason", "expect", "value", "observed", "mission"]), ...(typeof e.ok === "boolean" ? { ok: e.ok } : {}), ...(e.undecided ? { undecided: true } : {}),
      };
      const from = done ? s.actions.findLastIndex((x) => x.step === a.step && x.kind === a.kind && !!x.test === !!a.test) : -1;
      if (from >= 0) {
        const merged = { ...s.actions[from], ...a, at: s.actions[from].at, label: a.label || s.actions[from].label };
        return { ...s, action: merged, goal: a.test ? null : s.goal, actions: s.actions.map((x, i) => (i === from ? merged : x)) };
      }
      const last = s.actions[s.actions.length - 1];
      const before = last && !last.done && !last.test ? [...s.actions.slice(0, -1), { ...last, done: true }] : s.actions;
      // The model thinks while the browser works: an action does not end a thought.
      return { ...s, action: a, goal: a.test ? (done ? null : a) : s.goal, actions: [...before, a].slice(-MAX_ACTIONS) };
    }
    case "thinking":
      return { ...s, thinking: e.phase === "done" ? null : { about: String(e.about), model: (e.model as string) ?? null, at: e.at } };
    case "plan":
      return { ...s, site: (e.site as SiteInfo) ?? null, missions: (e.missions as Mission[]) ?? [] };
    case "mission":
      return { ...s, missions: upsert(s.missions, pick(e, ["id", "title", "why", "status", "result", "page", "goal", "by"]) as Mission) };
    case "suspect":
      return { ...s, suspects: upsert(s.suspects, { ...(pick(e, ["id", "title", "expected", "observed", "status", "severity", "reason"]) as Suspect), at: e.at }) };
    case "finding": {
      if (s.findings.some((f) => f.fingerprint === e.fingerprint)) return s;
      const f = { ...pick(e, ["fingerprint", "severity", "kind", "text"]), step: (e.step as number) ?? null, at: e.at } as LiveFinding;
      return { ...s, findings: [...s.findings, f] };
    }
    case "note":
      return { ...s, notes: [...s.notes, String(e.text)].slice(-20) };
    case "net":
      return { ...s, net: [...s.net, { ...(pick(e, ["method", "url", "status", "kind"]) as Omit<NetCall, "ms" | "at">), ms: (e.ms as number) ?? null, at: e.at }].slice(-80) };
    case "console":
      return { ...s, errors: [...s.errors, { text: String(e.text), at: e.at }].slice(-40) };
    case "use":
      return { ...s, use: { calls: Number(e.calls), tokens: Number(e.tokens), cost_usd: Number(e.cost_usd), memory_mb: (e.memory_mb as number) ?? null } };
    case "tabs":
      return { ...s, tabs: { list: (e.tabs as LiveState["tabs"]["list"]) ?? [], active: Number(e.active) || 0 } };
    case "frame":
      return typeof e.url === "string" && e.url !== s.address ? { ...s, address: e.url } : s;
    case "end":
      return { ...s, end: String(e.status ?? "finished"), thinking: null, goal: null };
    default:
      return s;
  }
}

function pick(e: Raw, keys: string[]): Record<string, unknown> {
  return Object.fromEntries(keys.filter((k) => e[k] !== undefined && e[k] !== null).map((k) => [k, e[k]]));
}

export type Conn = "connecting" | "live" | "lost" | "asleep" | "denied" | "full" | "ended";
export const STALL_MS = 6000;
const HIDDEN_MS = 30_000;
const BACKOFF = [500, 1000, 2000, 4000, 8000];

/** Lines of a streamed response, without keeping what was already handed out. */
async function* lines(body: ReadableStream<Uint8Array>): AsyncGenerator<string> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let parts: string[] = []; // a picture arrives in many pieces: join once, at the end of its line
  for (;;) {
    const { done, value } = await reader.read();
    let text = decoder.decode(value, { stream: !done });
    for (let nl = text.indexOf("\n"); nl >= 0; nl = text.indexOf("\n")) {
      parts.push(text.slice(0, nl));
      yield parts.join("");
      parts = [];
      text = text.slice(nl + 1);
    }
    if (text) parts.push(text);
    if (done) {
      if (parts.length) yield parts.join("");
      return;
    }
  }
}

type Handlers = {
  /** Pictures, pointer and target: drawn directly, never kept in React state. */
  visual: (e: VisualEvent) => void;
  change: (state: LiveState, conn: Conn) => void;
  /** The server says this scan is not running (any more). */
  gone: () => void;
};

/** One viewer connection: reads the event stream, notices when it goes silent and reconnects. */
export class LiveFeed {
  state = EMPTY;
  conn: Conn = "connecting";
  /** Server clock minus this device's clock, in seconds. */
  clockOffset = 0;
  private seen = 0;
  private heardAt = 0;
  private failures = 0;
  private abort: AbortController | null = null;
  private retry: ReturnType<typeof setTimeout> | null = null;
  private watch: ReturnType<typeof setInterval> | null = null;
  private hidden: ReturnType<typeof setTimeout> | null = null;
  private queued = false;
  private stopped = false;

  constructor(private runId: string, private on: Handlers) {}

  start() {
    document.addEventListener("visibilitychange", this.onVisibility);
    this.watch = setInterval(() => {
      if (this.conn === "live" && Date.now() - this.heardAt > STALL_MS) this.lose();
    }, 500);
    this.connect();
  }

  stop() {
    this.stopped = true;
    document.removeEventListener("visibilitychange", this.onVisibility);
    if (this.watch) clearInterval(this.watch);
    if (this.hidden) clearTimeout(this.hidden);
    this.close();
  }

  private onVisibility = () => {
    if (this.hidden) clearTimeout(this.hidden);
    if (document.visibilityState === "hidden") {
      this.hidden = setTimeout(() => {
        if (this.conn === "ended" || this.conn === "denied") return;
        this.close();
        this.set("asleep");
      }, HIDDEN_MS);
    } else if (this.conn === "asleep") {
      this.failures = 0;
      this.connect();
    }
  };

  private close() {
    if (this.retry) clearTimeout(this.retry);
    this.retry = null;
    this.abort?.abort();
    this.abort = null;
  }

  private lose(conn: Conn = "lost", wait?: number) {
    this.close();
    if (this.stopped) return;
    this.set(conn);
    this.retry = setTimeout(() => this.connect(), wait ?? BACKOFF[Math.min(this.failures++, BACKOFF.length - 1)]);
  }

  private set(conn: Conn) {
    if (this.conn === conn) return;
    this.conn = conn;
    this.notify();
  }

  /** At most one React update per 80 ms, however many events arrive. */
  private notify() {
    if (this.queued || this.stopped) return;
    this.queued = true;
    setTimeout(() => {
      this.queued = false;
      if (!this.stopped) this.on.change(this.state, this.conn);
    }, 80);
  }

  private async connect() {
    this.close();
    if (this.stopped) return;
    const mine = (this.abort = new AbortController());
    // A connection that never answers counts as lost too.
    const slow = setTimeout(() => mine === this.abort && this.lose(), STALL_MS);
    try {
      const res = await fetch(`/api/runs/${encodeURIComponent(this.runId)}/live`, {
        credentials: "same-origin", cache: "no-store", signal: mine.signal, headers: { Accept: "text/event-stream" },
      });
      clearTimeout(slow);
      if (mine !== this.abort) return;
      if (res.status === 429) return this.lose("full", 10_000);
      if (res.status === 401 || res.status === 403 || res.status === 404) return this.set("denied");
      if (res.status === 409) {
        this.on.gone();
        this.retry = setTimeout(() => this.connect(), 1500);
        return;
      }
      if (!res.ok || !res.body) return this.lose();
      for await (const line of lines(res.body)) {
        if (mine !== this.abort) return;
        if (!line.startsWith("data:")) continue;
        this.receive(JSON.parse(line.slice(5)) as Raw);
      }
      if (mine === this.abort && this.conn !== "ended" && this.conn !== "denied") this.lose();
    } catch {
      if (mine === this.abort) this.lose();
    } finally {
      clearTimeout(slow);
    }
  }

  private receive(e: Raw) {
    this.heardAt = Date.now();
    this.failures = 0;
    if (e.type === "hello" || e.type === "ping") this.clockOffset = e.at - Date.now() / 1000;
    if (e.type === "denied") {
      this.set("denied");
      this.close();
      return;
    }
    if (this.conn !== "live") this.set("live");
    if (e.type === "frame" || e.type === "cursor" || e.type === "target") {
      if (e.type !== "frame" && e.seq !== undefined && e.seq <= this.seen) return;
      this.on.visual(e as unknown as VisualEvent);
    } else if (e.type !== "hello" && e.type !== "ping" && e.seq !== undefined) {
      if (e.seq <= this.seen) return; // the kept history is sent again after a reconnect
      this.seen = e.seq;
    }
    const next = reduce(this.state, e);
    if (next !== this.state) {
      this.state = next;
      this.notify();
    }
    if (e.type === "end") {
      this.set("ended");
      this.close();
      this.on.gone();
    }
  }
}

/** The recording, with every picture as a binary object outside the JavaScript heap. */
export type RecordedEvent = Raw & { picture?: Blob };
export type Recording = { events: RecordedEvent[]; start: number; end: number };

export async function loadRecording(runId: string, signal: AbortSignal, onPart: (r: Recording) => void): Promise<Recording> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/recording`, { credentials: "same-origin", signal });
  if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
  const events: RecordedEvent[] = [];
  const out = () => ({ events, start: events[0]?.at ?? 0, end: events[events.length - 1]?.at ?? 0 });
  let pictures = 0;
  for await (const line of lines(res.body)) {
    if (!line.trim()) continue;
    const e = JSON.parse(line) as RecordedEvent & { jpeg?: string };
    if (e.type === "frame") {
      e.picture = jpegBlob(e.jpeg!);
      delete e.jpeg;
    }
    events.push(e);
    if (e.type === "frame" && ++pictures === 1) onPart(out()); // the first picture can be shown while the rest arrives
  }
  return out();
}

/** The piece of the recording that shows how one problem was found, cut out by the server. */
export type Clip = { events: RecordedEvent[]; againAt: number | null };

export async function loadClip(runId: string, fingerprint: string, signal: AbortSignal): Promise<Clip> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/clip/${encodeURIComponent(fingerprint)}`, { credentials: "same-origin", signal });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const c = (await res.json()) as { again_at: number | null; events: (RecordedEvent & { jpeg?: string })[] };
  for (const e of c.events) {
    if (e.type !== "frame") continue;
    e.picture = jpegBlob(e.jpeg!);
    delete e.jpeg;
  }
  return { events: c.events, againAt: c.again_at };
}

export function jpegBlob(base64: string): Blob {
  const raw = atob(base64);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  return new Blob([bytes], { type: "image/jpeg" });
}

/** Address shown above the picture. Recordings made before pictures carried it show the page being opened, or only the site. */
export function addressAt(state: LiveState, site: string): string {
  if (state.address && /^https?:/.test(state.address)) return state.address;
  const action = state.action;
  if (action?.kind === "visit" && /^https?:/.test(action.label)) return action.label;
  try {
    return new URL(site).origin;
  } catch {
    return site;
  }
}

export function pathOf(url: string): string {
  try {
    const u = new URL(url);
    return u.pathname + u.search;
  } catch {
    return url;
  }
}

const FORM = /^form_\w+:\w+ (\S+) \[[^\]]*\](?::(.*))?$/;

/** A step towards a goal, chosen by the model. Its label names the control last. */
const GOAL_STEP: Record<string, string> = { type: "do.type", choose: "do.select", tick: "do.check", send_form: "do.t_form", go_back: "do.goback" };
const AGENT_TESTS = ["search", "sort", "filter", "range", "column", "pages", "markup", "letters", "limit", "form", "bad", "click", "tile", "back"];
/** Steps that code adds at the end; their label is an address, an account or both. */
const AGENT_CHECKS: [string, RegExp][] = [["access", /^open (\S+) as (.+)$/], ["click", /^(sign out) as (.+)$/], ["file", /^(\S+)$/]];

/** What a step does and why, in the reader's language. */
export function describeAction(a: Pick<LiveAction, "kind" | "label" | "reason" | "step" | "test">, t: (k: string) => string): { what: string; path?: string; field?: string; why?: string } {
  const did = a.test ? GOAL_STEP[a.kind] : undefined;
  const on = did && /"([^"]*)"(?=[^"]*$)/.exec(a.label)?.[1];
  if (did && (on || a.kind === "go_back")) return { what: t(did), field: on, why: a.reason };
  if (a.kind === "goto") return { what: t("do.visit"), path: pathOf(a.label) };
  if (a.test && AGENT_TESTS.includes(a.kind)) {
    const names = [...a.label.matchAll(/"([^"]+)"/g)].map((m) => m[1]); // the control, then the field given a wrong value
    if (a.kind === "bad" && names[1]) return { what: t("do.t_bad"), path: names[0], field: names[1], why: a.reason };
    if (a.kind !== "bad" && names[0]) return { what: t(`do.t_${a.kind}`), field: names[0], why: a.reason };
    if (["range", "pages", "markup"].includes(a.kind)) return { what: t(`do.t_${a.kind}0`), why: a.reason };
  } else if (!a.test && ["type", "select", "check", "click"].includes(a.kind) && a.label && !/^sign out as /.test(a.label)) {
    return { what: t(`do.${a.kind}`), field: a.label };
  }
  for (const [kind, shape] of a.test ? [] : AGENT_CHECKS) {
    const m = kind === a.kind && shape.exec(a.label);
    if (m) return { what: t(kind === "click" ? "do.signout" : `do.${kind}`), path: m[1], field: m[2], why: a.reason };
  }
  if (a.kind === "visit" && /^https?:/.test(a.label)) {
    return { what: t("do.visit"), path: pathOf(a.label), why: a.step === 1 ? t("why.seed") : t("why.visit") };
  }
  const form = FORM.exec(a.label);
  if (form && /^form_(valid|i18n|missing)$/.test(a.kind)) {
    return { what: t(`do.${a.kind}`), path: pathOf(form[1]), field: form[2], why: t(`why.${a.kind}`) };
  }
  return { what: a.label || a.kind, why: a.reason };
}
