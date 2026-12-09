"use client";

import { usePrefs } from "@/lib/prefs";

/** Glass "day/night" landscape switch, developed from the original in design PR #5.
 *
 *  - Native <button role="switch">: Space/Enter toggle, state announced via aria-checked.
 *  - The choice is saved through prefs (localStorage) and applied before paint by the boot script.
 *  - Motion is transitions only (no infinite loops); all of it is removed under reduced motion.
 *  - `size="lg"` is the large preview used in Settings; the header uses the compact size. */
export function DayNightSwitch({ size = "sm", testId = "daynight" }: { size?: "sm" | "lg"; testId?: string }) {
  const { isDark, set, t } = usePrefs();
  return (
    <button
      type="button"
      role="switch"
      aria-checked={isDark}
      aria-label={t("darkAppearance")}
      className={`daynight${size === "lg" ? " lg" : ""}`}
      data-testid={testId}
      onClick={() => set({ appearance: isDark ? "light" : "dark" })}
    >
      <span className="dn-sky dn-day" aria-hidden="true" />
      <span className="dn-sky dn-night" aria-hidden="true" />
      <svg className="scene" viewBox="0 0 220 100" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">
        <defs>
          <radialGradient id="dn-sun-halo">
            <stop offset="0" stopColor="#fff6d0" stopOpacity="0.9" />
            <stop offset="1" stopColor="#fff6d0" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="dn-window-glow">
            <stop offset="0" stopColor="#ffd57a" stopOpacity="0.85" />
            <stop offset="1" stopColor="#ffd57a" stopOpacity="0" />
          </radialGradient>
          <mask id="dn-crescent">
            <rect width="220" height="100" fill="#fff" />
            <circle cx="63" cy="23" r="10" fill="#000" />
          </mask>
        </defs>

        <g className="dn-stars" fill="#eef2ff">
          <circle className="s1" cx="24" cy="14" r="1.3" />
          <circle className="s2" cx="92" cy="10" r="1.1" />
          <circle className="s3" cx="118" cy="24" r="0.9" />
          <circle className="s1" cx="148" cy="12" r="1.4" />
          <circle className="s2" cx="196" cy="20" r="1" />
          <circle className="s3" cx="176" cy="40" r="0.8" />
          <circle className="s2" cx="36" cy="38" r="0.8" />
        </g>

        <g className="dn-sun">
          <circle cx="170" cy="32" r="28" fill="url(#dn-sun-halo)" />
          <circle cx="170" cy="32" r="13" fill="#fff0b5" />
        </g>
        <g className="dn-moon">
          <circle cx="56" cy="28" r="20" fill="url(#dn-sun-halo)" opacity="0.35" />
          <circle cx="56" cy="28" r="11" fill="#f4f1e6" mask="url(#dn-crescent)" />
        </g>

        <g className="dn-clouds" fill="#fff8f2">
          <path d="M110 30a7 7 0 0 1 13-3 6 6 0 0 1 9 5h-24a4 4 0 0 1 2-2z" />
          <path d="M184 52a5 5 0 0 1 9-2 4 4 0 0 1 7 4h-18a3 3 0 0 1 2-2z" opacity="0.8" />
        </g>

        <path className="dn-far" d="M0 66L30 44 58 58 92 36 128 58 160 46 196 60 220 52V100H0Z" />
        <path className="dn-near" d="M0 74L34 56 62 68 86 60 124 76 166 62 220 72V100H0Z" />
        <path className="dn-ground" d="M0 80Q60 72 112 84T220 78V100H0Z" />

        <ellipse className="dn-pond" cx="150" cy="91" rx="38" ry="5.5" />
        <path className="dn-glint" d="M128 91h14M152 89h10M160 93h12" />

        <g className="dn-tree">
          <path d="M198 40l-12 24h8l-10 9h28l-10-9h8z" />
          <path d="M196 72h4v12h-4z" />
        </g>

        <g className="dn-house">
          <circle className="dn-glow" cx="38" cy="76" r="20" fill="url(#dn-window-glow)" />
          <path className="dn-wall" d="M18 66h40v22H18z" />
          <path className="dn-roof" d="M13 68l25-20 25 20z" />
          <path className="dn-door" d="M34 74h8v14h-8z" />
          <path className="dn-window" d="M22 72h7v7h-7zM47 72h7v7h-7z" />
        </g>
      </svg>
      <span className="orb" aria-hidden="true" />
    </button>
  );
}
