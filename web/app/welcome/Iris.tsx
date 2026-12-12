"use client";

import { useEffect, useRef } from "react";

/**
 * The hero's lens: layered SVG rings placed at different depths in a CSS 3D scene. It tilts toward the
 * pointer and with scroll, and its scan ring turns slowly. No WebGL or 3D library: a few compositor-only
 * transforms. With reduced motion it is a still image; off screen its animation is paused.
 */
export function Iris() {
  const stage = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    const reduce = () =>
      matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.dataset.motion === "reduce";
    const io = new IntersectionObserver(([e]) => (el.dataset.paused = e.isIntersecting ? "" : "true"));
    io.observe(el);
    if (reduce()) return () => io.disconnect();
    let raf = 0;
    let px = 0, py = 0, sy = 0;
    const apply = () => {
      raf = 0;
      el.style.setProperty("--rx", `${(py * -10 + sy * 14).toFixed(2)}deg`);
      el.style.setProperty("--ry", `${(px * 14).toFixed(2)}deg`);
    };
    const queue = () => (raf ||= requestAnimationFrame(apply));
    const onMove = (e: PointerEvent) => {
      if (e.pointerType !== "mouse") return;
      px = e.clientX / innerWidth - 0.5;
      py = e.clientY / innerHeight - 0.5;
      queue();
    };
    const onScroll = () => {
      sy = Math.min(1, scrollY / innerHeight);
      queue();
    };
    addEventListener("pointermove", onMove, { passive: true });
    addEventListener("scroll", onScroll, { passive: true });
    return () => {
      io.disconnect();
      removeEventListener("pointermove", onMove);
      removeEventListener("scroll", onScroll);
      cancelAnimationFrame(raf);
    };
  }, []);

  const ticks = Array.from({ length: 60 }, (_, i) => i);
  const blades = Array.from({ length: 6 }, (_, i) => i);
  return (
    <div className="iris-scene" aria-hidden="true">
      <div className="iris-stage" ref={stage}>
        <svg className="iris-layer l0" viewBox="-100 -100 200 200">
          <circle r="96" className="ring-faint" />
          {ticks.map((i) => (
            <line key={i} x1="0" y1={i % 5 ? -90 : -86} x2="0" y2="-94" transform={`rotate(${i * 6})`} className="tick" />
          ))}
        </svg>
        <svg className="iris-layer l1 spin" viewBox="-100 -100 200 200">
          <circle r="74" className="ring-scan" pathLength="100" />
        </svg>
        <svg className="iris-layer l15 spin-slow" viewBox="-100 -100 200 200">
          {blades.map((i) => (
            <path key={i} d="M0-62A62 62 0 0 1 43.8-43.8" transform={`rotate(${i * 60})`} className="blade" />
          ))}
        </svg>
        <svg className="iris-layer l2" viewBox="-100 -100 200 200">
          <path d="M-70 0C-48-34-24-46 0-46S48-34 70 0C48 34 24 46 0 46S-48 34-70 0Z" className="lid" />
        </svg>
        <svg className="iris-layer l3" viewBox="-100 -100 200 200">
          <circle r="30" className="iris-ring" />
          <circle r="21" className="iris-inner" />
        </svg>
        <svg className="iris-layer l4" viewBox="-100 -100 200 200">
          <circle r="11" className="pupil" />
          <circle r="3.4" cx="-4" cy="-5" className="glint" />
        </svg>
      </div>
    </div>
  );
}
