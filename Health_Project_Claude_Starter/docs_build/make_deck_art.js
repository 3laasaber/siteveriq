// Generates the custom illustrations used by build_presentation.js into figures/deck/.
// Everything is drawn from code (SVG rendered with sharp): no stock photos or icon sets.
// The dataset "portraits" use the real record counts from metrics.json (one dot per record).
// Usage (from this folder):  node make_deck_art.js
const fs = require("fs");
const path = require("path");
const sharp = require("sharp");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.join(ROOT, "figures", "deck");
fs.mkdirSync(OUT, { recursive: true });
const M = JSON.parse(fs.readFileSync(path.join(ROOT, "metrics.json"), "utf8"));

const TEAL = "14A3A1", TEAL_LIGHT = "7FD6D3", TEAL_DEEP = "0E7C7E", NAVY = "0B1B2E", NEUTRAL = "C9D3DF";

const mix = (a, b, t) => {
  const pa = [0, 2, 4].map((i) => parseInt(a.slice(i, i + 2), 16));
  const pb = [0, 2, 4].map((i) => parseInt(b.slice(i, i + 2), 16));
  return pa.map((v, i) => Math.round(v + (pb[i] - v) * t).toString(16).padStart(2, "0")).join("");
};
const save = (name, svg) => sharp(Buffer.from(svg)).png().toFile(path.join(OUT, name));

// 1. Halftone sphere: a lit sphere made of dots, with orbit rings and a pulse trace.
function halftoneSphere() {
  const S = 1600, cx = 800, cy = 800, R = 560, step = 22;
  const L = [-0.55, -0.6, 0.58];
  const ln = Math.hypot(...L); L.forEach((v, i) => (L[i] = v / ln));
  let dots = "";
  for (let y = cy - R; y <= cy + R; y += step) {
    const offset = ((y - (cy - R)) / step) % 2 ? step / 2 : 0;
    for (let x = cx - R + offset; x <= cx + R; x += step) {
      const dx = (x - cx) / R, dy = (y - cy) / R, d2 = dx * dx + dy * dy;
      if (d2 > 1) continue;
      const nz = Math.sqrt(1 - d2);
      const shade = Math.max(0, dx * L[0] + dy * L[1] + nz * L[2]);
      const r = step * 0.47 * (0.12 + 0.88 * Math.pow(shade, 0.9));
      if (r < 1.1) continue;
      const col = mix(TEAL_DEEP, TEAL_LIGHT, Math.pow(shade, 1.4));
      dots += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(2)}" fill="#${col}"/>`;
    }
  }
  const rings = [
    `<ellipse cx="${cx}" cy="${cy}" rx="${R * 1.32}" ry="${R * 0.36}" fill="none" stroke="#${TEAL_LIGHT}" stroke-opacity="0.35" stroke-width="2.4" transform="rotate(-18 ${cx} ${cy})"/>`,
    `<ellipse cx="${cx}" cy="${cy}" rx="${R * 1.18}" ry="${R * 1.18}" fill="none" stroke="#${TEAL_LIGHT}" stroke-opacity="0.16" stroke-width="2" stroke-dasharray="3 14"/>`,
  ].join("");
  // pulse trace across the sphere
  const base = cy + 40;
  const pts = [[60, base], [520, base], [570, base - 24], [610, base + 10], [650, base], [700, base], [735, base + 40],
    [780, base - 300], [830, base + 150], [870, base], [960, base], [1010, base - 60], [1070, base], [1540, base]];
  const pulse = `<polyline points="${pts.map((p) => p.join(",")).join(" ")}" fill="none" stroke="#F3F5F4" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"/>`;
  const node = `<circle cx="1540" cy="${base}" r="11" fill="#F3F5F4"/><circle cx="1540" cy="${base}" r="26" fill="none" stroke="#F3F5F4" stroke-opacity="0.45" stroke-width="2.5"/>`;
  return save("hero_sphere.png", `<svg xmlns="http://www.w3.org/2000/svg" width="${S}" height="${S}">${rings}${dots}${pulse}${node}</svg>`);
}

// 2. Topographic line illustrations: nested contours of a blood drop and a kidney.
function contours(pathD, cx, cy, n, stroke, w, h, extra = "") {
  let g = "";
  for (let i = 0; i < n; i++) {
    const k = 1 - i * (0.8 / n);
    const op = (0.95 - i * (0.55 / n)).toFixed(2);
    g += `<path d="${pathD}" fill="none" stroke="#${stroke}" stroke-opacity="${op}" stroke-width="3" ` +
      `transform="translate(${cx} ${cy}) scale(${k.toFixed(3)}) translate(${-cx} ${-cy})" vector-effect="non-scaling-stroke"/>`;
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">${g}${extra}</svg>`;
}
function drop(stroke, name) {
  const d = "M 300 40 C 330 110 520 330 520 500 C 520 640 420 740 300 740 C 180 740 80 640 80 500 C 80 330 270 110 300 40 Z";
  // a small hexagonal ring (glucose) sits in the core
  const hx = 300, hy = 530, r = 46;
  const hex = Array.from({ length: 6 }, (_, i) => {
    const a = Math.PI / 6 + (i * Math.PI) / 3; return `${(hx + r * Math.cos(a)).toFixed(1)},${(hy + r * Math.sin(a)).toFixed(1)}`;
  }).join(" ");
  const extra = `<polygon points="${hex}" fill="#${stroke}" fill-opacity="0.18" stroke="#${stroke}" stroke-width="4"/>`;
  return save(name, contours(d, 300, 520, 9, stroke, 600, 780, extra));
}
function kidney(stroke, name) {
  const d = "M 330 50 C 500 50 590 210 590 400 C 590 600 490 750 330 750 C 200 750 140 660 175 570 C 200 505 262 475 262 400 " +
    "C 262 325 200 295 175 230 C 140 140 200 50 330 50 Z";
  // ureter and vessels leaving the hilum
  const extra = [
    `<path d="M 262 400 C 200 400 150 430 110 520 C 85 580 80 660 92 770" fill="none" stroke="#${stroke}" stroke-width="5" stroke-linecap="round"/>`,
    `<path d="M 262 380 C 190 370 120 330 30 330" fill="none" stroke="#${stroke}" stroke-width="5" stroke-linecap="round"/>`,
    `<path d="M 262 420 C 190 430 120 460 30 460" fill="none" stroke="#${stroke}" stroke-opacity="0.6" stroke-width="5" stroke-linecap="round"/>`,
  ].join("");
  return save(name, contours(d, 440, 400, 8, stroke, 640, 800, extra));
}

// 3. Dataset portraits: one dot per record, same dot pitch for both datasets.
function portrait(name, cols, groups) {
  const pitch = 30, r = 10.5, pad = 14;
  const total = groups.reduce((s, g) => s + g.n, 0);
  const rows = Math.ceil(total / cols);
  let i = 0, out = "";
  for (const g of groups) {
    for (let k = 0; k < g.n; k++, i++) {
      const x = pad + (i % cols) * pitch + pitch / 2, y = pad + Math.floor(i / cols) * pitch + pitch / 2;
      out += g.hollow
        ? `<circle cx="${x}" cy="${y}" r="${r - 1.6}" fill="none" stroke="#${g.color}" stroke-width="2.6"/>`
        : `<circle cx="${x}" cy="${y}" r="${r}" fill="#${g.color}"/>`;
    }
  }
  const W = pad * 2 + cols * pitch, H = pad * 2 + rows * pitch;
  return save(name, `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}">${out}</svg>`);
}

(async () => {
  const dd = M.diabetes.dataset, kd = M.kidney.dataset;
  await halftoneSphere();
  await drop(TEAL_LIGHT, "drop_on_dark.png");
  await kidney(TEAL_LIGHT, "kidney_on_dark.png");
  await portrait("portrait_diabetes.png", 26, [
    { n: dd.class_counts_clean.Positive, color: TEAL_DEEP },
    { n: dd.class_counts_clean.Negative, color: NAVY },
    { n: dd.duplicate_rows, color: NEUTRAL, hollow: true },
  ]);
  await portrait("portrait_kidney.png", 20, [
    { n: kd.class_counts_raw.ckd, color: TEAL_DEEP },
    { n: kd.class_counts_raw.notckd, color: NAVY },
  ]);
  console.log("art written to", OUT, fs.readdirSync(OUT));
})();
