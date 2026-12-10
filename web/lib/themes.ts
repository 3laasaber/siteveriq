// Theme model: a palette (brand family) rendered in an appearance (light,
// dark, or OLED true-black). Surfaces are listed here so custom accents can
// be contrast-checked against the exact colours they will sit on.

export type Palette = "iron" | "forest" | "standard" | "enterprise";
export type Appearance = "system" | "light" | "dark" | "oled";
export type Resolved = "light" | "dark" | "oled";

export const PALETTES: Palette[] = ["iron", "forest", "standard", "enterprise"];
export const APPEARANCES: Appearance[] = ["system", "light", "dark", "oled"];

export const SURFACES: Record<Palette, Record<Resolved, string>> = {
  iron: { light: "#ffffff", dark: "#0d1117", oled: "#0a0a0a" },
  forest: { light: "#fffdf8", dark: "#13271e", oled: "#0a0a0a" },
  standard: { light: "#ffffff", dark: "#171a20", oled: "#0a0a0a" },
  enterprise: { light: "#ffffff", dark: "#111a2b", oled: "#0a0a0a" },
};

export function resolveAppearance(a: Appearance, prefersDark: boolean): Resolved {
  if (a === "system") return prefersDark ? "dark" : "light";
  return a;
}

/** Each palette's own accent, per surface family: the starting point for a custom accent. */
export const DEFAULT_ACCENTS: Record<Palette, { light: string; dark: string }> = {
  iron: { light: "#086a7e", dark: "#38d9ef" },
  forest: { light: "#1f5c45", dark: "#8fe0b4" },
  standard: { light: "#2446c7", dark: "#8aa6ff" },
  enterprise: { light: "#0b4a8b", dark: "#7db3ff" },
};
