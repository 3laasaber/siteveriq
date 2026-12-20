"use client";

import { useEffect, useRef, useState } from "react";

const GAZES = ["hero_00", "hero_10", "hero_20", "hero_01", "hero_11", "hero_21", "hero_blink"];

/** The big owl: follows the pointer with her eyes and blinks. Still, and one picture only, with reduced motion. */
export function HeroOwl({ alt }: { alt: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [gaze, setGaze] = useState("hero_01");
  const [blink, setBlink] = useState(false);
  const [alive, setAlive] = useState(false);

  useEffect(() => {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.dataset.motion === "reduce";
    if (still) return;
    let timer: ReturnType<typeof setTimeout>;
    const idle = setTimeout(() => setAlive(true), 600); // the other frames load after the page itself
    const loop = () => {
      timer = setTimeout(() => {
        setBlink(true);
        timer = setTimeout(() => {
          setBlink(false);
          loop();
        }, 130);
      }, 2400 + Math.random() * 2600);
    };
    loop();
    const move = (e: PointerEvent) => {
      const r = box.current?.getBoundingClientRect();
      if (!r || r.bottom < 0) return;
      const dx = e.clientX - r.left - r.width / 2, dy = e.clientY - r.top - r.height * 0.38;
      setGaze(`hero_${dx < -150 ? 0 : dx > 150 ? 2 : 1}${dy > 170 ? 0 : 1}`);
    };
    addEventListener("pointermove", move);
    return () => {
      clearTimeout(idle);
      clearTimeout(timer);
      removeEventListener("pointermove", move);
    };
  }, []);

  const shown = alive ? (blink ? "hero_blink" : gaze) : "hero_01";
  return (
    <div className="hero-owl" ref={box} role="img" aria-label={alt}>
      {(alive ? GAZES : ["hero_01"]).map((g) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img key={g} src={`/owl/${g}.webp`} alt="" width={900} height={900} className={g === shown ? "on" : undefined} />
      ))}
    </div>
  );
}
