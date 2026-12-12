// Theme model: a palette (brand family) rendered in an appearance (light,
// dark, or OLED true-black). Surfaces are listed here so custom accents can
// be contrast-checked against the exact colours they will sit on.

export type Palette = "owl" | "ironeye" | "forest" | "standard" | "enterprise";
export type Appearance = "system" | "light" | "dark" | "oled";
export type Resolved = "light" | "dark" | "oled";

export const PALETTES: Palette[] = ["owl", "ironeye", "forest", "standard", "enterprise"];
export const APPEARANCES: Appearance[] = ["system", "light", "dark", "oled"];

export const SURFACES: Record<Palette, Record<Resolved, string>> = {
  owl: { light: "#fffaf0", dark: "#2a170c", oled: "#0a0a0a" },
  ironeye: { light: "#ffffff", dark: "#0f1724", oled: "#0a0a0a" },
  forest: { light: "#fffdf8", dark: "#13271e", oled: "#0a0a0a" },
  standard: { light: "#ffffff", dark: "#171a20", oled: "#0a0a0a" },
  enterprise: { light: "#ffffff", dark: "#111a2b", oled: "#0a0a0a" },
};

export function resolveAppearance(a: Appearance, prefersDark: boolean): Resolved {
  if (a === "system") return prefersDark ? "dark" : "light";
  return a;
}
