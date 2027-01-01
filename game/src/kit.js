// Shared building kit: textures painted on canvas, materials, and a builder that merges many small shapes into few meshes.
import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { rng } from "./world.js";

export const U = { night: { value: 0 }, time: { value: 0 }, wet: { value: 0 } }; // shared shader values
export const canvas = (w, h, f) => { const c = document.createElement("canvas"); c.width = w; c.height = h; f(c.getContext("2d"), w, h); return c; };
export const tex = (c, srgb = true, aniso = 8) => { const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = aniso; if (srgb) t.colorSpace = THREE.SRGBColorSpace; return t; };
const speck = (g, w, h, n, a, seed = 1, sz = 2) => { const r = rng(seed); for (let i = 0; i < n; i++) { const v = r() > .5 ? 255 : 0; g.fillStyle = `rgba(${v},${v},${v},${a * r()})`; g.fillRect(r() * w, r() * h, 1 + r() * sz, 1 + r() * sz); } };

// ---------- textures ----------
export const stoneTex = () => tex(canvas(512, 512, (g, w, h) => {
  const r = rng(5); g.fillStyle = "#e9e4da"; g.fillRect(0, 0, w, h); const rows = 8, bh = h / rows;
  for (let j = 0; j < rows; j++) { let x = j % 2 ? -40 : 0; while (x < w) { const bw = 64 + (j % 2 ? 0 : 0); const v = 205 + r() * 48 | 0; g.fillStyle = `rgb(${v},${v - 3},${v - 9})`; g.fillRect(x + 1, j * bh + 1, bw - 2, bh - 2); g.fillStyle = "rgba(255,255,255,.22)"; g.fillRect(x + 1, j * bh + 1, bw - 2, 3); g.fillStyle = "rgba(60,40,20,.2)"; g.fillRect(x + 1, j * bh + bh - 5, bw - 2, 4); x += bw; } }
  speck(g, w, h, 9000, .13, 6, 3);
}));
export const noiseTex = () => tex(canvas(512, 512, (g, w, h) => { g.fillStyle = "#dcdcdc"; g.fillRect(0, 0, w, h); const r = rng(9); for (let i = 0; i < 260; i++) { const x = r() * w, y = r() * h, R = 12 + r() * 50, v = r() > .5 ? 255 : 120; for (const dx of [-w, 0, w]) for (const dy of [-h, 0, h]) { const q = g.createRadialGradient(x + dx, y + dy, 0, x + dx, y + dy, R); q.addColorStop(0, `rgba(${v},${v},${v},.1)`); q.addColorStop(1, `rgba(${v},${v},${v},0)`); g.fillStyle = q; g.fillRect(x + dx - R, y + dy - R, 2 * R, 2 * R); } } speck(g, w, h, 26000, .16, 3, 2); }));
export const waterNormal = () => { const n = 256, H = new Float32Array(n * n), r = rng(4); for (let k = 0; k < 42; k++) { const a = Math.round((r() - .5) * 18), b = Math.round((r() - .5) * 18), p = r() * 6.28, m = 1 / (2 + Math.hypot(a, b)); for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) H[j * n + i] += m * Math.sin((a * i + b * j) / n * 6.2832 + p); } return tex(canvas(n, n, g => { const d = g.createImageData(n, n); for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { const dx = H[j * n + (i + 1) % n] - H[j * n + (i + n - 1) % n], dy = H[((j + 1) % n) * n + i] - H[((j + n - 1) % n) * n + i], l = Math.hypot(dx, dy, .55), k = (j * n + i) * 4; d.data[k] = 128 - dx / l * 127; d.data[k + 1] = 128 - dy / l * 127; d.data[k + 2] = 128 + .55 / l * 127; d.data[k + 3] = 255; } g.putImageData(d, 0, 0); }), false); };

export function roadTex(kind) { // u: across the road, v: 16 m along it
  return tex(canvas(512, 512, (g, w, h) => {
    const hi = kind === "high"; g.fillStyle = hi ? "#4a4a4c" : "#55534f"; g.fillRect(0, 0, w, h); speck(g, w, h, 24000, .16, hi ? 2 : 8, 2);
    for (const c of hi ? [.14, .22, .34, .42, .58, .66, .78, .86] : [.27, .4, .6, .73]) { const q = g.createLinearGradient((c - .05) * w, 0, (c + .05) * w, 0); q.addColorStop(0, "rgba(0,0,0,0)"); q.addColorStop(.5, "rgba(0,0,0,.16)"); q.addColorStop(1, "rgba(0,0,0,0)"); g.fillStyle = q; g.fillRect((c - .05) * w, 0, .1 * w, h); }
    if (hi) { g.fillStyle = "#b9a884"; g.fillRect(0, 0, w * .035, h); g.fillRect(w * .965, 0, w * .035, h); g.fillStyle = "#e9e6dc"; g.fillRect(w * .06, 0, 6, h); g.fillRect(w * .94 - 6, 0, 6, h); g.fillStyle = "#e5b63c"; g.fillRect(w * .5 - 11, 0, 6, h); g.fillRect(w * .5 + 5, 0, 6, h); g.fillStyle = "#e9e6dc"; for (const c of [.28, .72]) g.fillRect(w * c - 3, h * .2, 6, h * .42); }
    else { g.fillStyle = "#b7ab98"; g.fillRect(0, 0, w * .14, h); g.fillRect(w * .86, 0, w * .14, h); g.strokeStyle = "rgba(70,55,40,.35)"; g.lineWidth = 2; for (let y = 0; y < h; y += 32) { g.beginPath(); g.moveTo(0, y); g.lineTo(w * .14, y); g.moveTo(w * .86, y); g.lineTo(w, y); g.stroke(); } for (let k = 0; k < 8; k++) { g.fillStyle = k % 2 ? "#2b2b2b" : "#f0ede4"; g.fillRect(w * .135, k * h / 8, w * .02, h / 8); g.fillRect(w * .845, k * h / 8, w * .02, h / 8); } g.fillStyle = "#e4e0d4"; g.fillRect(w * .5 - 3, h * .1, 6, h * .3); g.fillRect(w * .5 - 3, h * .6, 6, h * .3); }
  }));
}

// A facade tile is 4 bays by 4 floors (14 m x 12.8 m). Returns colour and night-window maps.
export function facade(style, seed) {
  const r = rng(seed), N = 512, B = 4, F = 4, bw = N / B, fh = N / F;
  const P = { cairo: ["#d9c19a", "#cfb48b", "#6d4b32"], brick: ["#b06a4a", "#a86445", "#54616a"], alex: ["#eadfc8", "#dccdb0", "#4f7f8c"], modern: ["#8fa9b8", "#7f9aab", "#2f4a5c"], resort: ["#f4ead8", "#efdfc4", "#3c8b94"], mud: ["#c99a63", "#bf8f58", "#5b7f86"] }[style];
  const lit = canvas(N, N, g => { g.fillStyle = "#000"; g.fillRect(0, 0, N, N); }), L = lit.getContext("2d");
  const col = canvas(N, N, g => {
    g.fillStyle = P[0]; g.fillRect(0, 0, N, N);
    if (style === "brick") { for (let y = 0; y < N; y += 8) for (let x = (y / 8 % 2) * -8; x < N; x += 16) { g.fillStyle = `rgba(${r() > .5 ? "255,190,150" : "60,20,10"},${r() * .2})`; g.fillRect(x + 1, y + 1, 14, 6); } g.fillStyle = "#a9a298"; for (let f = 0; f < F; f++) g.fillRect(0, f * fh, N, 15); for (let b = 0; b < B; b++) g.fillRect(b * bw - 6, 0, 12, N); }
    if (style === "modern") {
      for (let f = 0; f < F; f++) for (let b = 0; b < B * 2; b++) { const q = g.createLinearGradient(0, f * fh, 0, (f + 1) * fh), a = r() * 26; q.addColorStop(0, `rgb(${92 + a},${128 + a},${150 + a})`); q.addColorStop(1, `rgb(${52 + a},${84 + a},${106 + a})`); g.fillStyle = q; g.fillRect(b * bw / 2 + 3, f * fh + 14, bw / 2 - 6, fh - 16); if (r() < .42) { L.fillStyle = r() < .6 ? "#ffd9a0" : "#dcecff"; L.fillRect(b * bw / 2 + 3, f * fh + 14, bw / 2 - 6, fh - 16); } } g.fillStyle = "#e8e6df"; for (let f = 0; f < F; f++) g.fillRect(0, f * fh, N, 12); return;
    }
    for (let f = 0; f < F; f++) for (let b = 0; b < B; b++) {
      const x = b * bw, y = f * fh, wood = P[2], ww = bw * .42, wh = fh * .56, wx = x + bw * .29, wy = y + fh * .24, t = r(), arch = style === "resort" || style === "mud" && b % 2;
      g.fillStyle = "rgba(0,0,0,.2)"; g.fillRect(wx - 7, wy - 5, ww + 18, wh + 16); g.fillStyle = style === "brick" ? "#c9c1b4" : "#f6efdf"; g.fillRect(wx - 9, wy - 9, ww + 18, wh + 18);
      g.fillStyle = "#1e2b33"; g.beginPath(); arch ? (g.moveTo(wx, wy + wh), g.lineTo(wx, wy + ww / 2), g.arc(wx + ww / 2, wy + ww / 2, ww / 2, Math.PI, 0), g.lineTo(wx + ww, wy + wh)) : g.rect(wx, wy, ww, wh); g.fill();
      const q = g.createLinearGradient(wx, wy, wx + ww, wy + wh); q.addColorStop(0, "rgba(190,220,235,.5)"); q.addColorStop(.5, "rgba(120,160,180,.12)"); g.fillStyle = q; g.fillRect(wx, wy + (arch ? ww / 2 : 0), ww, wh - (arch ? ww / 2 : 0));
      if (r() < .46) { L.fillStyle = ["#ffcf87", "#ffe2b0", "#ffc06a", "#e6f0ff"][r() * 4 | 0]; L.fillRect(wx, wy + (arch ? 12 : 0), ww, wh - (arch ? 12 : 0)); L.fillStyle = "#000"; L.fillRect(wx + ww / 2 - 2, wy, 4, wh); if (r() < .5) { L.fillStyle = "rgba(0,0,0,.5)"; L.fillRect(wx, wy, ww * .36, wh); } }
      if (t < .5) { const s = ww * .5; g.fillStyle = wood; for (const sx of t < .25 ? [wx - s + 4, wx + ww - 4] : [wx, wx + ww / 2]) { g.fillRect(sx, wy, s, wh); g.fillStyle = "rgba(0,0,0,.28)"; for (let k = 4; k < wh; k += 6) g.fillRect(sx + 3, wy + k, s - 6, 2); g.fillStyle = wood; } if (t >= .25) { L.fillStyle = "#000"; L.fillRect(wx, wy, ww, wh); } }
      else { g.fillStyle = wood; g.fillRect(wx + ww / 2 - 2, wy, 4, wh); g.fillRect(wx, wy + wh * .36, ww, 4); if (r() < .5) { g.fillStyle = ["#b7423a55", "#e7dcc088", "#3c6f8a66"][r() * 3 | 0]; g.fillRect(wx + 2, wy + 2, ww * .4, wh - 4); } }
      if (r() < .24 && style !== "mud") { g.fillStyle = "rgba(0,0,0,.25)"; g.fillRect(x + bw * .76, y + fh * .62, 26, 22); g.fillStyle = "#e9e9e4"; g.fillRect(x + bw * .75, y + fh * .58, 26, 20); g.strokeStyle = "#888"; g.lineWidth = 2; g.beginPath(); g.arc(x + bw * .75 + 11, y + fh * .58 + 10, 7, 0, 7); g.stroke(); }
      if (r() < .3) { const q = g.createLinearGradient(0, wy + wh, 0, y + fh + 20); q.addColorStop(0, "rgba(70,50,30,.28)"); q.addColorStop(1, "rgba(70,50,30,0)"); g.fillStyle = q; g.fillRect(wx + r() * ww, wy + wh + 8, 9, fh * .3); }
    }
    g.fillStyle = "rgba(255,255,255,.25)"; if (style !== "brick") for (let f = 0; f < F; f++) { g.fillRect(0, f * fh, N, 4); g.fillStyle = "rgba(60,40,20,.2)"; g.fillRect(0, f * fh + 4, N, 3); g.fillStyle = "rgba(255,255,255,.25)"; }
    speck(g, N, N, 9000, .1, seed, 3);
  });
  return { map: tex(col), lit: tex(lit) };
}
const SHOPS = [["مخبز الهنا", "#a8331f"], ["قهوة المعلم", "#1f4a3c"], ["كشري أبو حلة", "#c2571a"], ["صيدلية الشفا", "#1c7a48"], ["فول وطعمية", "#8a5a12"], ["عصير قصب", "#5b8a1f"], ["سوبر ماركت", "#1f4f8a"], ["موبايلات", "#6b2b7a"], ["حلواني", "#b02e58"], ["مكتبة", "#27445c"], ["فكهاني", "#b3701a"], ["حلاق", "#30363c"], ["كبدة إسكندراني", "#9c2419"], ["ترزي", "#4b3a66"], ["بقالة السعادة", "#14665f"], ["جزارة", "#7c1717"]];
export function shopTex() { // 4 columns by 4 rows of shops, each 7 m x 3.5 m
  const W = 1024, lit = canvas(W, W / 2, g => { g.fillStyle = "#000"; g.fillRect(0, 0, W, W); }), L = lit.getContext("2d"), cw = W / 4, ch = W / 8;
  const col = canvas(W, W / 2, g => SHOPS.forEach(([n, c], i) => {
    const x = i % 4 * cw, y = (i / 4 | 0) * ch, r = rng(i + 3); g.fillStyle = "#cbb594"; g.fillRect(x, y, cw, ch); g.fillStyle = c; g.fillRect(x + 6, y + 6, cw - 12, 38); g.font = "700 27px Cairo,Tahoma,sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.direction = "rtl"; g.fillStyle = "#fff6dc"; g.fillText(n, x + cw / 2, y + 27); L.fillStyle = c; L.fillRect(x + 6, y + 6, cw - 12, 38); L.font = g.font; L.textAlign = "center"; L.textBaseline = "middle"; L.fillStyle = "#fff3cf"; L.fillText(n, x + cw / 2, y + 27);
    g.fillStyle = "#26221e"; g.fillRect(x + 14, y + 50, cw - 28, ch - 50); const q = g.createLinearGradient(0, y + 50, 0, y + ch); q.addColorStop(0, "#ffdf9f"); q.addColorStop(1, "#8a5a30"); g.fillStyle = q; g.fillRect(x + 20, y + 54, cw - 90, ch - 62); L.fillStyle = "#e8b568"; L.fillRect(x + 20, y + 54, cw - 90, ch - 62);
    for (let k = 0; k < 26; k++) { const a = x + 24 + r() * (cw - 106), b = y + 62 + (r() * 3 | 0) * 20, cc = ["#c33", "#e9b13a", "#3a8a4a", "#2c6aa0", "#eee", "#8a4a22"][r() * 6 | 0]; g.fillStyle = cc; g.fillRect(a, b, 9, 13); L.fillStyle = "rgba(0,0,0,.45)"; L.fillRect(a, b, 9, 13); }
    g.fillStyle = "#4b5a60"; g.fillRect(x + cw - 62, y + 54, 40, ch - 54);
  })); return { map: tex(col), lit: tex(lit) };
}

// ---------- materials ----------
// flood: landmarks glow softly from below at night, in their own colour
export const flood = (m, k = 1) => { m.onBeforeCompile = s => { s.uniforms.uNight = U.night; s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nattribute float up; varying float vUp;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvUp=up;"); s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nuniform float uNight; varying float vUp;").replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>\ntotalEmissiveRadiance+=diffuseColor.rgb*vec3(1.,.68,.36)*uNight*${k.toFixed(2)}*(.16+.75*exp(-vUp*.045));`); }; return m; };
export let M = {};
export function makeMaterials() {
  const st = stoneTex(), nz = noiseTex(), S = o => new THREE.MeshStandardMaterial(o);
  M = {
    noise: nz, block: flood(S({ map: st, vertexColors: true, roughness: .95, bumpMap: st, bumpScale: 1.2 }), .9), plain: flood(S({ map: nz, vertexColors: true, roughness: .85 }), .8), gloss: flood(S({ vertexColors: true, roughness: .22, metalness: .35 }), .25), gold: flood(S({ vertexColors: true, roughness: .28, metalness: .9 }), .7),
    dull: S({ map: nz, vertexColors: true, roughness: .92 }), glow: S({ vertexColors: true, emissive: 0xffffff, emissiveIntensity: 0, roughness: .5 }),
  };
  M.glow.onBeforeCompile = s => { s.uniforms.uNight = U.night; s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nuniform float uNight;").replace("#include <emissivemap_fragment>", "totalEmissiveRadiance=diffuseColor.rgb*(.05+2.6*uNight);"); };
  return M;
}

// ---------- builder ----------
const _c = new THREE.Color(), _v = new THREE.Vector3(), _n = new THREE.Vector3();
export class Build {
  constructor() { this.parts = {}; this.cols = []; }
  add(key, geo, color, m, uv = .125) { // uv: texture repeats per metre, projected along the face
    if (m) geo.applyMatrix4(m); if (geo.index) geo = geo.toNonIndexed(); const p = geo.attributes.position, n = geo.attributes.normal, N = p.count, c = new Float32Array(N * 3), t = new Float32Array(N * 2), u = new Float32Array(N); _c.set(color);
    for (let i = 0; i < N; i++) { const k = i - i % 3; c[i * 3] = _c.r; c[i * 3 + 1] = _c.g; c[i * 3 + 2] = _c.b; u[i] = p.getY(i); _n.set(n.getX(k) + n.getX(k + 1) + n.getX(k + 2), n.getY(k) + n.getY(k + 1) + n.getY(k + 2), n.getZ(k) + n.getZ(k + 1) + n.getZ(k + 2)); const ax = Math.abs(_n.x), ay = Math.abs(_n.y), az = Math.abs(_n.z); if (ay > ax * 1.5 && ay > az * 1.5) { t[i * 2] = p.getX(i) * uv; t[i * 2 + 1] = p.getZ(i) * uv; } else { t[i * 2] = (ax > az ? p.getZ(i) : p.getX(i)) * uv; t[i * 2 + 1] = p.getY(i) * uv; } }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", p); g.setAttribute("normal", n); g.setAttribute("uv", new THREE.BufferAttribute(t, 2)); g.setAttribute("color", new THREE.BufferAttribute(c, 3)); g.setAttribute("up", new THREE.BufferAttribute(u, 1)); (this.parts[key] ||= []).push(g); return this;
  }
  at(x, y, z, ry = 0, rx = 0, rz = 0, s) { const m = new THREE.Matrix4().compose(_v.set(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz, "YXZ")), s ? new THREE.Vector3(...s) : new THREE.Vector3(1, 1, 1)); return this.base ? m.premultiply(this.base) : m; }
  // y is the bottom of each shape
  box(w, h, d, x, y, z, c, key = "plain", ry = 0, rx = 0) { return this.add(key, new THREE.BoxGeometry(w, h, d), c, this.at(x, y + h / 2, z, ry, rx)); }
  cyl(r0, r1, h, x, y, z, c, key = "plain", n = 16, ry = 0) { return this.add(key, new THREE.CylinderGeometry(r1, r0, h, n), c, this.at(x, y + h / 2, z, ry)); }
  ball(r, x, y, z, c, key = "plain", s, n = 16) { return this.add(key, new THREE.SphereGeometry(r, n, n * .7 | 0), c, this.at(x, y, z, 0, 0, 0, s)); }
  dome(r, x, y, z, c, key = "plain", sy = 1, n = 24) { return this.add(key, new THREE.SphereGeometry(r, n, 12, 0, Math.PI * 2, 0, Math.PI / 2), c, this.at(x, y, z, 0, 0, 0, [1, sy, 1])); }
  ring(r, t, x, y, z, c, key = "plain", flat = true, n = 24) { return this.add(key, new THREE.TorusGeometry(r, t, 6, n), c, this.at(x, y, z, 0, flat ? Math.PI / 2 : 0)); }
  lathe(pts, x, y, z, c, key = "plain", n = 20) { return this.add(key, new THREE.LatheGeometry(pts.map(p => new THREE.Vector2(...p)), n), c, this.at(x, y, z)); }
  taper(w0, d0, w1, d1, h, x, y, z, c, key = "plain", ry = 0) { const g = new THREE.BoxGeometry(1, h, 1), p = g.attributes.position; for (let i = 0; i < 24; i++) { const t = p.getY(i) > 0; p.setX(i, p.getX(i) * (t ? w1 : w0)); p.setZ(i, p.getZ(i) * (t ? d1 : d0)); } g.computeVertexNormals(); return this.add(key, g, c, this.at(x, y + h / 2, z, ry)); }
  beam(ax, ay, az, bx, by, bz, r, c, key = "plain", n = 6) { const a = new THREE.Vector3(ax, ay, az), b = new THREE.Vector3(bx, by, bz), d = b.clone().sub(a), l = d.length(); const m = new THREE.Matrix4().compose(a.add(b).multiplyScalar(.5), new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize()), new THREE.Vector3(1, 1, 1)); if (this.base) m.premultiply(this.base); return this.add(key, new THREE.CylinderGeometry(r, r, l, n), c, m); }
  shape(pts, depth, x, y, z, c, key = "plain", ry = 0, holes = []) { const s = new THREE.Shape(pts.map(p => new THREE.Vector2(...p))); for (const h of holes) s.holes.push(h); return this.add(key, new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: false }), c, this.at(x, y, z, ry)); }
  hit(x, z, hw, hd = hw, ry = 0) { this.cols.push({ x, z, hw, hd, ry }); return this; } // something solid
  meshes(mats = M, shadow = true) { const g = new THREE.Group(); for (const k in this.parts) { const q = mergeGeometries(this.parts[k]); this.parts[k] = []; const m = new THREE.Mesh(q, mats[k]); m.castShadow = shadow && k !== "glow"; m.receiveShadow = true; g.add(m); } this.parts = {}; return g; }
  geometry(key) { return mergeGeometries(this.parts[key]); }
}
export const archHole = (w, h, x = 0, y = 0) => { const p = new THREE.Path(); p.moveTo(x - w / 2, y); p.lineTo(x - w / 2, y + h - w / 2); p.absarc(x, y + h - w / 2, w / 2, Math.PI, 0, true); p.lineTo(x + w / 2, y); return p; };
