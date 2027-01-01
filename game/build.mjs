// Builds one self-contained HTML file: game code, three.js, fonts and the baked map are all inside it.
import * as esbuild from "esbuild"; import fs from "fs"; import zlib from "zlib"; import { World } from "./src/world.js";
fs.mkdirSync("dist", { recursive: true });
const src = fs.readFileSync("src/world.js", "utf8"), stamp = "dist/.map.json"; let map;
if (fs.existsSync(stamp) && (map = JSON.parse(fs.readFileSync(stamp, "utf8"))).src !== src) map = null;
if (!map) {
  const w = Object.create(World.prototype); w.makeBase(); const n = w.H.length, b = Buffer.alloc(n * 4), q = (v, a, z) => Math.max(a, Math.min(z, Math.round(v)));
  for (let k = 0, lh = 0, ld = 0; k < n; k++) { const h = q(w.H[k] * 50, -32000, 32000), d = q(w.D[k] * 2, -127, 127); const e = h - lh & 65535; b[k] = e & 255; b[n + k] = e >> 8; b[2 * n + k] = d - ld & 255; b[3 * n + k] = q(w.G[k] * 31, 0, 31); lh = h; ld = d; }
  map = { src, data: zlib.deflateSync(b, { level: 9 }).toString("base64") }; fs.writeFileSync(stamp, JSON.stringify(map));
}
const r = await esbuild.build({ entryPoints: ["src/main.js"], bundle: true, minify: !process.argv.includes("--dev"), write: false, format: "iife", target: "es2020", charset: "utf8", legalComments: "inline" });
const font = (fam, file, w, range) => `@font-face{font-family:${fam};font-weight:${w};src:url(data:font/woff2;base64,${fs.readFileSync(`node_modules/@fontsource/${file}-normal.woff2`).toString("base64")}) format("woff2");unicode-range:${range}}`;
const AR = "U+0600-06FF,U+200C-200E,U+2010-2011,U+FB50-FDFF,U+FE70-FEFC", LA = "U+0000-00FF,U+2000-200B,U+2013-2022,U+00D7";
const fonts = [["Lalezar", "lalezar/files/lalezar", [400]], ["Cairo", "cairo/files/cairo", [600, 700]]].flatMap(([f, p, ws]) => ws.flatMap(w => [font(f, `${p}-arabic-${w}`, w, AR), font(f, `${p}-latin-${w}`, w, LA)])).join("\n");
const js = r.outputFiles[0].text.replace(/<\/script/g, "<\\/script"), put = { "/*FONTS*/": fonts, "/*CSS*/": fs.readFileSync("src/style.css", "utf8"), "/*JS*/": js, "/*MAP*/": map.data };
const html = fs.readFileSync("src/index.html", "utf8").replace(/\/\*(FONTS|CSS|JS|MAP)\*\//g, m => put[m]);
fs.writeFileSync("dist/laffa-fe-masr.html", html); console.log("dist/laffa-fe-masr.html", (html.length / 1048576).toFixed(2), "MB");
