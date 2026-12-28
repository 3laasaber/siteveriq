"use client";

import { useEffect, useImperativeHandle, useRef, type CSSProperties, type KeyboardEvent, type PointerEvent, type ReactNode, type Ref } from "react";
import { jpegBlob, type Box, type CursorEvent, type VisualEvent } from "@/lib/live";
import type { LiveInput } from "@/lib/api";

export type StageHandle = {
  show: (e: VisualEvent) => void;
  picture: (blob: Blob) => void;
  /** Put the pointer and the highlight somewhere without animation (after a jump in a recording). */
  place: (cursor: CursorEvent | null, target: Box | null) => void;
};

const KEYS: Record<string, string> = Object.fromEntries(
  ["Enter", "Escape", "Tab", "Backspace", "Delete", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End", "PageUp", "PageDown"].map((k) => [k, k]),
);
const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.dataset.motion === "reduce";
const TARGET_MS = 1800;

/**
 * The browser picture. Frames go straight to a canvas: one decode at a time, the newest frame wins, at most one draw
 * per animation frame. The pointer and the highlight are elements above it, positioned as fractions of the picture.
 */
export function Stage({ ref, label, input, zoom = 1, hint, dim }: {
  ref: Ref<StageHandle>;
  label: string;
  /** Set only while this person controls the browser. */
  input?: ((e: LiveInput) => void) | null;
  zoom?: number;
  hint?: ReactNode;
  dim?: boolean;
}) {
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const pointer = useRef<HTMLDivElement>(null);
  const target = useRef<HTMLDivElement>(null);
  const rings = useRef<HTMLDivElement>(null);
  const cover = useRef<HTMLDivElement>(null);
  const handle = useRef<StageHandle>(null!);

  useEffect(() => {
    let next: Blob | null = null;
    let decoding = false;
    let bitmap: ImageBitmap | null = null;
    let raf = 0;
    let dead = false;
    let hide: ReturnType<typeof setTimeout> | null = null;
    const at = { x: 0.5, y: 0.5, tx: 0.5, ty: 0.5, shown: false };

    const tick = () => {
      raf = 0;
      const c = canvas.current;
      if (bitmap && c) {
        if (c.width !== bitmap.width || c.height !== bitmap.height) {
          c.width = bitmap.width;
          c.height = bitmap.height;
          box.current?.style.setProperty("--ratio", String(bitmap.width / bitmap.height));
        }
        c.getContext("2d")!.drawImage(bitmap, 0, 0);
        bitmap.close();
        bitmap = null;
        c.dataset.drawn = String(Number(c.dataset.drawn ?? 0) + 1);
        cover.current?.setAttribute("hidden", "");
      }
      const dx = at.tx - at.x, dy = at.ty - at.y;
      const near = Math.abs(dx) + Math.abs(dy) < 0.0006;
      const k = near || still() ? 1 : 0.35;
      at.x += dx * k;
      at.y += dy * k;
      if (pointer.current && at.shown) {
        pointer.current.style.transform = `translate(${at.x * 100}cqw, ${at.y * 100}cqh)`;
        pointer.current.hidden = false;
      }
      if (!near) ask();
    };
    const ask = () => {
      raf ||= requestAnimationFrame(tick);
    };
    const decode = async () => {
      if (decoding) return;
      decoding = true;
      while (next && !dead) {
        const blob = next;
        next = null;
        try {
          const b = await createImageBitmap(blob);
          if (dead) b.close();
          else {
            bitmap?.close();
            bitmap = b;
            ask();
          }
        } catch {
          /* a damaged picture is skipped; the next one replaces it */
        }
      }
      decoding = false;
    };
    const mark = (b: Box | null) => {
      const el = target.current;
      if (!el) return;
      if (hide) clearTimeout(hide);
      el.hidden = !b;
      if (!b) return;
      el.style.cssText = `left:${b.x * 100}%;top:${b.y * 100}%;width:${b.w * 100}%;height:${b.h * 100}%`;
      hide = setTimeout(() => (el.hidden = true), TARGET_MS);
    };
    const ripple = (x: number, y: number) => {
      const ring = document.createElement("i");
      ring.className = "stage-ring";
      ring.style.cssText = `left:${x * 100}%;top:${y * 100}%`;
      rings.current?.append(ring);
      setTimeout(() => ring.remove(), 620);
    };
    handle.current = {
      picture: (blob) => {
        next = blob;
        void decode();
      },
      show: (e) => {
        if (e.type === "frame") {
          next = jpegBlob(e.jpeg);
          void decode();
        } else if (e.type === "target") {
          mark(e.box);
        } else {
          at.tx = e.x;
          at.ty = e.y;
          if (!at.shown || e.kind === "down") Object.assign(at, { x: e.x, y: e.y, shown: true });
          if (pointer.current) pointer.current.dataset.kind = e.kind;
          if (e.kind === "down") ripple(e.x, e.y);
          ask();
        }
      },
      place: (c, b) => {
        mark(b);
        at.shown = !!c;
        if (pointer.current) pointer.current.hidden = !c;
        if (c) Object.assign(at, { x: c.x, y: c.y, tx: c.x, ty: c.y });
        ask();
      },
    };
    return () => {
      dead = true;
      cancelAnimationFrame(raf);
      if (hide) clearTimeout(hide);
      bitmap?.close();
    };
  }, []);
  useImperativeHandle(ref, () => ({
    show: (e) => handle.current.show(e),
    picture: (b) => handle.current.picture(b),
    place: (c, b) => handle.current.place(c, b),
  }), []);

  // ----- a person in control: mouse, touch, wheel and keyboard go to the page -----
  const pan = useRef({ x: 50, y: 50 });
  const drag = useRef<{ x: number; y: number; moved: boolean; touch: boolean } | null>(null);
  const place = (e: { clientX: number; clientY: number }) => {
    const r = canvas.current!.getBoundingClientRect();
    const f = (v: number) => Math.min(1, Math.max(0, v));
    return { x: f((e.clientX - r.left) / r.width), y: f((e.clientY - r.top) / r.height) };
  };
  useEffect(() => {
    const el = box.current;
    if (!el || !input) return;
    let dy = 0, spot = { x: 0.5, y: 0.5 };
    let timer: ReturnType<typeof setTimeout> | null = null;
    const wheel = (e: WheelEvent) => {
      if (e.ctrlKey) return; // browser zoom stays with the reader
      e.preventDefault();
      dy += e.deltaMode === 1 ? e.deltaY * 32 : e.deltaY;
      spot = place(e);
      timer ||= setTimeout(() => {
        timer = null;
        input({ kind: "scroll", ...spot, dy: Math.max(-2000, Math.min(2000, dy)) });
        dy = 0;
      }, 60);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => {
      el.removeEventListener("wheel", wheel);
      if (timer) clearTimeout(timer);
    };
  }, [input]);
  useEffect(() => {
    if (zoom === 1) pan.current = { x: 50, y: 50 };
    box.current?.style.setProperty("--zx", `${pan.current.x}%`);
    box.current?.style.setProperty("--zy", `${pan.current.y}%`);
  }, [zoom]);

  const down = (e: PointerEvent<HTMLCanvasElement>) => {
    if (!input || e.button > 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = { x: e.clientX, y: e.clientY, moved: false, touch: e.pointerType !== "mouse" };
  };
  const move = (e: PointerEvent<HTMLCanvasElement>) => {
    if (!input) return;
    const d = drag.current;
    if (!d) return e.pointerType === "mouse" ? input({ kind: "move", ...place(e) }) : undefined;
    const dx = e.clientX - d.x, dy = e.clientY - d.y;
    if (!d.moved && Math.hypot(dx, dy) < 8) return;
    d.moved = true;
    if (!d.touch) return;
    d.x = e.clientX;
    d.y = e.clientY;
    if (zoom > 1) {
      const r = box.current!.getBoundingClientRect();
      const f = (v: number) => Math.min(100, Math.max(0, v));
      pan.current = { x: f(pan.current.x - (dx / r.width) * 100), y: f(pan.current.y - (dy / r.height) * 100) };
      box.current!.style.setProperty("--zx", `${pan.current.x}%`);
      box.current!.style.setProperty("--zy", `${pan.current.y}%`);
    } else {
      const r = canvas.current!.getBoundingClientRect();
      input({ kind: "scroll", ...place(e), dy: Math.max(-2000, Math.min(2000, (-dy / r.height) * 800)) });
    }
  };
  const up = (e: PointerEvent<HTMLCanvasElement>) => {
    const d = drag.current;
    drag.current = null;
    if (input && d && !d.moved) input({ kind: "click", ...place(e) });
  };
  const key = (e: KeyboardEvent<HTMLCanvasElement>) => {
    // Shift + Tab is the way out for keyboard users, and shortcuts stay with the reader's own browser.
    if (!input || e.ctrlKey || e.metaKey || e.altKey || (e.key === "Tab" && e.shiftKey)) return;
    if (e.key === " ") input({ kind: "key", key: "Space" });
    else if (KEYS[e.key]) input({ kind: "key", key: KEYS[e.key] });
    else if (e.key.length === 1) input({ kind: "text", text: e.key });
    else return;
    e.preventDefault();
  };

  return (
    <div className="stage" ref={box} dir="ltr" data-control={input ? true : undefined} data-dim={dim || undefined}
      style={{ ["--zoom" as string]: zoom } as CSSProperties}>
      <div className="stage-picture">
        <canvas ref={canvas} width={1280} height={800} data-testid="stage-canvas"
          role={input ? "application" : "img"} aria-label={label} tabIndex={input ? 0 : undefined}
          onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={() => (drag.current = null)}
          onKeyDown={key} onContextMenu={input ? (e) => e.preventDefault() : undefined}
          onPaste={input ? (e) => {
            e.preventDefault();
            const text = e.clipboardData.getData("text/plain").slice(0, 500);
            if (text) input({ kind: "text", text });
          } : undefined} />
        <div className="stage-over" aria-hidden="true">
          <div className="stage-target" ref={target} hidden data-testid="stage-target" />
          <div ref={rings} />
          <div className="stage-pointer" ref={pointer} hidden data-testid="stage-pointer">
            <svg width="26" height="30" viewBox="0 0 26 30"><path d="M3 2l18.5 14.2-8.3 1.1-1 .2 4.6 8.7-4.2 2.1-4.5-8.8L3 24.6z" /></svg>
          </div>
        </div>
      </div>
      <div className="stage-cover" ref={cover} dir="auto">{hint}</div>
    </div>
  );
}
