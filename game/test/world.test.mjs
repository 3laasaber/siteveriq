// The map must hold together: every landmark and city reachable by road, no road under water.
import assert from "node:assert";
import { World, MARKS, CITIES } from "../src/world.js";
const t = Date.now(), w = new World(); console.log("world built in", Date.now() - t, "ms, roads", w.roads.length, "nodes", w.nodes.length);
const bad = [];
const from = [-420, -1130];
for (const m of [...MARKS, ...CITIES]) {
  const r = w.route(...from, m.x, m.z); if (!r) { bad.push(m.id + ": no route"); continue; }
  const e = r.pts.at(-1), d = Math.hypot(e.x - m.x, e.z - m.z); const lim = m.see || 120;
  if (d > lim) bad.push(`${m.id}: road stops ${d | 0} m away, limit ${lim}`);
}
for (const p of w.nodes) if (!p.bridge && p.y < 0.3) { bad.push(`road under water at ${p.x | 0},${p.z | 0} (${w.roads[p.road].name})`); }
let steep = 0, where; for (const r of w.roads) for (let i = 1; i < r.P.length; i++) { const a = r.P[i - 1], b = r.P[i], g = Math.abs(b.y - a.y) / Math.hypot(b.x - a.x, b.z - a.z); if (g > steep) { steep = g; where = `${r.name} ${a.x | 0},${a.z | 0}`; } }
console.log("steepest road", steep.toFixed(2), where); if (steep > .5) bad.push("road too steep: " + where);
const seen = new Set([0]), q = [0]; while (q.length) for (const [v] of w.nodes[q.pop()].e) if (!seen.has(v)) { seen.add(v); q.push(v); }
console.log("connected nodes", seen.size, "/", w.nodes.length); if (seen.size < w.nodes.length * .97) bad.push("road network is split");
assert.deepEqual([...new Set(bad)], []); console.log("world ok");
