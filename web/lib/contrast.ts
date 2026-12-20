// WCAG 2.x relative luminance and contrast ratio. Used to accept or reject
// custom accent colours before they are ever applied to the UI.

export function parseHex(hex: string): [number, number, number] | null {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) return null;
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function channel(c: number): number {
  const s = c / 255;
  return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
}

export function luminance(hex: string): number {
  const rgb = parseHex(hex);
  if (!rgb) throw new Error(`invalid colour ${hex}`);
  return 0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1]) + 0.0722 * channel(rgb[2]);
}

export function contrastRatio(a: string, b: string): number {
  const [l1, l2] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (l1 + 0.05) / (l2 + 0.05);
}

/** Text colour (near-black or white) with the higher contrast on `bg`. */
export function onColor(bg: string): string {
  return contrastRatio(bg, "#ffffff") >= contrastRatio(bg, "#0b0d10") ? "#ffffff" : "#0b0d10";
}

export type AccentCheck = {
  ok: boolean;
  onSurface: number; // accent used as text/links on the surface
  onAccent: number; // button label on accent background
  text: string;
};

/** WCAG AA for normal text (4.5:1) both as link colour and as a button background. */
export function checkAccent(accent: string, surface: string): AccentCheck {
  const text = onColor(accent);
  const onSurface = contrastRatio(accent, surface);
  const onAccent = contrastRatio(accent, text);
  return { ok: onSurface >= 4.5 && onAccent >= 4.5, onSurface, onAccent, text };
}
