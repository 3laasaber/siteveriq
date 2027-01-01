import { World, MARKS, X0, Z0, X1, Z1 } from "../src/world.js"; import fs from "fs";
const w = new World(), s = 4, W = (X1 - X0) / s, H = (Z1 - Z0) / s, b = Buffer.alloc(W * H * 3);
for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const x = X0 + i * s, z = Z0 + j * s, d = w.tri(w.D, x, z), h = w.height(x, z); let c = d < 0 ? [40, 110, 150] : w.green(x, z) > .5 ? [110, 150, 70] : [205, 175, 125]; if (d > 0) { const k = .8 + (h - w.height(x + 8, z + 8)) * .06 + h * .003; c = c.map(v => Math.max(0, Math.min(255, v * k))); } b.set(c.map(Math.round), (j * W + i) * 3); }
const dot = (x, z, r, c) => { for (let a = -r; a <= r; a++) for (let e = -r; e <= r; e++) { const i = Math.round((x - X0) / s) + a, j = Math.round((z - Z0) / s) + e; if (i >= 0 && j >= 0 && i < W && j < H) b.set(c, (j * W + i) * 3); } };
for (const p of w.nodes) dot(p.x, p.z, w.roads[p.road].kind === "high" ? 1 : 0, p.bridge ? [255, 60, 60] : [30, 30, 30]); for (const m of MARKS) dot(m.x, m.z, 4, [200, 0, 200]);
fs.writeFileSync(process.argv[2], Buffer.concat([Buffer.from(`P6 ${W} ${H} 255\n`), b]));
