"use client";

import { usePrefs } from "@/lib/prefs";

/** Original glass "day/night" switch, adapted from design PR #5.
 *  Native button with role=switch: Space/Enter toggle, state is announced,
 *  the choice is saved, and motion is disabled under reduced-motion. */
export function DayNightSwitch() {
  const { isDark, set, t } = usePrefs();
  return (
    <button
      type="button"
      role="switch"
      aria-checked={isDark}
      aria-label={t("darkAppearance")}
      className="daynight"
      data-testid="daynight"
      onClick={() => set({ appearance: isDark ? "light" : "dark" })}
    >
      <svg className="scene" viewBox="0 0 98 42" preserveAspectRatio="none" aria-hidden="true">
        <circle className="sun" cx="74" cy="12" r="8" />
        <g className="stars" fill="#e8edf7">
          <circle cx="16" cy="7" r="0.9" />
          <circle cx="44" cy="10" r="1" />
          <circle cx="78" cy="6" r="0.8" />
          <circle cx="60" cy="17" r="0.8" />
        </g>
        <path className="hill" d="M0 32L21 15 38 25 51 19 74 31 98 22V42H0Z" />
        <path className="ground" d="M0 32Q32 28 54 35T98 30V42H0Z" />
        <path fill="#263b31" d="M85 13l-9 16h6l-6 5h18l-7-5h5zM83 33h3v9h-3z" />
      </svg>
      <span className="orb" aria-hidden="true" />
    </button>
  );
}
