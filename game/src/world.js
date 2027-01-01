// The land: a compressed Egypt. +x is east, +z is south, y is up, units are metres.
// Everything here is plain maths (no three.js), so it can be tested in Node.

export const X0 = -2600, X1 = 2600, Z0 = -3200, Z1 = 3600, CELL = 10;
export const NX = (X1 - X0) / CELL + 1, NZ = (Z1 - Z0) / CELL + 1;
export const LIFT = 0.14;

export const clamp = (v, a, b) => v < a ? a : v > b ? b : v;
export const lerp = (a, b, t) => a + (b - a) * t;
export const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
export function rng(seed) { let s = seed >>> 0; return () => { s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
export const hash = (x, y) => { let h = Math.imul(x | 0, 374761393) + Math.imul(y | 0, 668265263) | 0; h = Math.imul(h ^ h >>> 13, 1274126177); return ((h ^ h >>> 16) >>> 0) / 4294967296; };
export function noise(x, y) { const i = Math.floor(x), j = Math.floor(y); let u = x - i, v = y - j; u = u * u * (3 - 2 * u); v = v * v * (3 - 2 * v); return lerp(lerp(hash(i, j), hash(i + 1, j), u), lerp(hash(i, j + 1), hash(i + 1, j + 1), u), v); }
export const fbm = (x, y, o = 4) => { let a = .5, s = 0, n = 0; for (let k = 0; k < o; k++) { s += a * noise(x, y); n += a; x = x * 2.03 + 17; y = y * 2.03 + 9; a *= .5; } return s / n; };
const table = (pts, v) => { if (v <= pts[0][0]) return pts[0][1]; for (let i = 1; i < pts.length; i++) if (v <= pts[i][0]) return lerp(pts[i - 1][1], pts[i][1], smooth(pts[i - 1][0], pts[i][0], v)); return pts[pts.length - 1][1]; };

export function curve(pts, step = 8) { // Catmull-Rom through the points, sampled evenly
  const P = [], n = pts.length, at = i => pts[clamp(i, 0, n - 1)];
  for (let i = 0; i < n - 1; i++) { const [a, b, c, d] = [at(i - 1), at(i), at(i + 1), at(i + 2)], len = Math.hypot(c[0] - b[0], c[1] - b[1]), k = Math.max(1, Math.round(len / step)); for (let s = 0; s < k; s++) { const t = s / k, t2 = t * t, t3 = t2 * t, f = j => .5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t2 + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t3); P.push([f(0), f(1)]); } }
  P.push([...pts[n - 1]]); return P;
}

// ---------- water ----------
const NILE = [
  { w: [[-3300, 46], [-1700, 46], [-1420, 95], [-1180, 95], [-950, 50], [2350, 55], [2480, 110], [2640, 110], [2720, 70], [2800, 130], [3600, 170]], p: curve([[-120, 3700], [-130, 3250], [120, 2800], [210, 2560], [250, 2330], [380, 1800], [250, 1350], [420, 950], [150, 500], [-50, 0], [60, -500], [40, -950], [50, -1300], [30, -1620]], 40) },
  { w: [[-3300, 46], [-1600, 46]], p: curve([[30, -1620], [-300, -1900], [-720, -2230], [-820, -2900]], 40) },
  { w: [[-3300, 46], [-1600, 46]], p: curve([[30, -1620], [240, -1900], [410, -2230], [540, -2900]], 40) },
];
export const nileDist = (x, z) => { // signed: negative in the river
  let best = 1e9;
  for (const r of NILE) { const p = r.p; for (let i = 1; i < p.length; i++) { const a = p[i - 1], b = p[i], dx = b[0] - a[0], dz = b[1] - a[1], t = clamp(((x - a[0]) * dx + (z - a[1]) * dz) / (dx * dx + dz * dz), 0, 1), d = Math.hypot(x - a[0] - dx * t, z - a[1] - dz * t); if (d < best + 180) { const v = d - table(r.w, z); if (v < best) best = v; } } }
  return best;
};
const coastN = x => table([[-2600, -2380], [-1700, -2500], [-1300, -2500], [-800, -2560], [-200, -2540], [500, -2620], [1200, -2520], [1900, -2440], [2600, -2420]], x) + (fbm(x / 160, 3) - .5) * 26;
const gulfW = z => table([[-1340, 1222], [-1250, 1190], [-800, 1200], [-300, 1260], [200, 1400], [800, 1550], [1600, 1750], [3300, 1950]], z);
const gulfE = z => table([[-1340, 1278], [-1250, 1330], [-900, 1480], [-480, 1850]], z);
const aqaba = z => table([[-2600, 2700], [-1500, 2480], [-480, 2080]], z);
const ISLES = [[50, -1262, 32, 88], [185, 2565, 46, 40], [-1700, -2545, 45, 62], [596, -2665, 20, 60]];
export function landDist(x, z) { // > 0 on land, roughly metres from the water
  const wob = (noise(x / 90, z / 90) - .5) * 14 * smooth(-1300, -1100, z);
  let d = Math.min(z - coastN(x), Math.max(gulfW(z) - x + wob, Math.min(x - gulfE(z), aqaba(z) - x, -480 - z) + wob));
  if (x > -1100 && x < 1000) d = Math.min(d, nileDist(x, z));
  for (const [ix, iz, a, b] of ISLES) { const q = Math.hypot((x - ix) / a, (z - iz) / b); if (q < 1.6) d = Math.max(d, (1 - q) * Math.min(a, b) * .9); }
  return d;
}

// ---------- places ----------
export const CITIES = [
  { id: "cairo", name: "القاهرة", x: 400, z: -1260, nx: 7, nz: 9, p: 72, style: "cairo", f: [5, 13] },
  { id: "giza", name: "الجيزة", x: -210, z: -1260, nx: 4, nz: 7, p: 70, style: "brick", f: [5, 12] },
  { id: "capital", name: "العاصمة الإدارية", x: 820, z: -1270, nx: 4, nz: 4, p: 86, style: "modern", f: [9, 24] },
  { id: "alex", name: "الإسكندرية", x: -1540, z: -2310, nx: 11, nz: 4, p: 70, style: "alex", f: [5, 13] },
  { id: "damietta", name: "دمياط", x: 760, z: -2400, nx: 6, nz: 4, p: 68, style: "cairo", f: [4, 9] },
  { id: "portsaid", name: "بورسعيد", x: 1110, z: -2370, nx: 3, nz: 4, p: 64, style: "alex", f: [3, 7] },
  { id: "suez", name: "السويس", x: 1096, z: -1330, nx: 3, nz: 3, p: 66, style: "brick", f: [4, 8] },
  { id: "sharm", name: "شرم الشيخ", x: 1930, z: -680, nx: 3, nz: 3, p: 72, style: "resort", f: [2, 4] },
  { id: "hurghada", name: "الغردقة", x: 1270, z: 210, nx: 3, nz: 6, p: 72, style: "resort", f: [2, 6] },
  { id: "minya", name: "المنيا", x: 110, z: 60, nx: 3, nz: 4, p: 66, style: "brick", f: [3, 7] },
  { id: "luxor", name: "الأقصر", x: 470, z: 1400, nx: 4, nz: 5, p: 68, style: "cairo", f: [3, 6] },
  { id: "aswan", name: "أسوان", x: 440, z: 2330, nx: 3, nz: 5, p: 68, style: "alex", f: [3, 7] },
  { id: "siwa", name: "سيوة", x: -2090, z: -830, nx: 3, nz: 2, p: 62, style: "mud", f: [1, 3] },
];
// r: cleared ground, see: how close you must get, y: raised plateau
export const MARKS = [
  { id: "pyramids", name: "أهرامات الجيزة", x: -640, z: -1060, r: 210, see: 230, fact: "هرم خوفو فضل أعلى مبنى في العالم حوالي 3,800 سنة." },
  { id: "sphinx", name: "أبو الهول", x: -500, z: -1010, r: 40, see: 75, fact: "منحوت من صخرة واحدة، وطوله حوالي 73 متر." },
  { id: "gem", name: "المتحف المصري الكبير", x: -470, z: -1322, r: 52, see: 110, fact: "جواه كنوز توت عنخ آمون كاملة في مكان واحد." },
  { id: "saqqara", name: "هرم زوسر المدرج", x: -690, z: -730, r: 70, see: 110, fact: "أقدم هرم في مصر، بناه المهندس إيمحتب." },
  { id: "tower", name: "برج القاهرة", x: 50, z: -1305, r: 22, see: 95, fact: "ارتفاعه 187 متر وشكله زي زهرة اللوتس." },
  { id: "tahrir", name: "ميدان التحرير", x: 216, z: -1186, r: 30, see: 60, fact: "في وسطه مسلة رمسيس التاني وحواليها أربع كباش." },
  { id: "museum", name: "المتحف المصري بالتحرير", x: 216, z: -1310, r: 36, see: 60, fact: "افتتح سنة 1902 ولونه الوردي مميز." },
  { id: "azhar", name: "الجامع الأزهر", x: 436, z: -1188, r: 34, see: 60, fact: "اتبنى في عصر الفاطميين سنة 970 تقريبًا." },
  { id: "citadel", name: "قلعة صلاح الدين", x: 590, z: -1030, r: 86, see: 125, y: 17, fact: "جواها مسجد محمد علي بقبابه ومآذنه العالية." },
  { id: "baron", name: "قصر البارون", x: 580, z: -1476, r: 34, see: 65, fact: "تصميمه متأثر بمعابد الهند وكمبوديا." },
  { id: "iconic", name: "البرج الأيقوني", x: 820, z: -1270, r: 42, see: 120, fact: "أطول برج في أفريقيا، وارتفاعه حوالي 394 متر." },
  { id: "qaitbay", name: "قلعة قايتباي", x: -1700, z: -2550, r: 40, see: 90, fact: "اتبنت سنة 1477 مكان فنار الإسكندرية القديم." },
  { id: "library", name: "مكتبة الإسكندرية", x: -1468, z: -2426, r: 44, see: 75, fact: "سقفها قرص مايل زي الشمس وهي طالعة من البحر." },
  { id: "stanley", name: "كوبري ستانلي", x: -1290, z: -2468, r: 34, see: 70, fact: "أشهر مكان للتصوير على كورنيش إسكندرية." },
  { id: "lesan", name: "لسان راس البر", x: 596, z: -2660, r: 16, see: 110, fact: "هنا النيل بيقابل البحر المتوسط." },
  { id: "amr", name: "جامع عمرو بن العاص بدمياط", x: 726, z: -2400, r: 32, see: 60, fact: "من أقدم مساجد دمياط، واتجدد كذا مرة." },
  { id: "canal", name: "هيئة قناة السويس", x: 1186, z: -2440, r: 28, see: 70, fact: "مبنى بقبب خضرا على مدخل القناة في بورسعيد." },
  { id: "salam", name: "كوبري السلام", x: 1250, z: -1800, r: 12, see: 130, fact: "بيعدي فوق القناة ويوصل أفريقيا بآسيا." },
  { id: "catherine", name: "دير سانت كاترين", x: 1985, z: -1190, r: 46, see: 85, y: 34, fact: "من أقدم الأديرة الشغالة في العالم، تحت جبل موسى." },
  { id: "sahaba", name: "مسجد الصحابة بشرم", x: 1966, z: -556, r: 32, see: 65, fact: "بين الجبل والبحر في السوق القديم." },
  { id: "marina", name: "مارينا الغردقة", x: 1378, z: 300, r: 24, see: 70, fact: "من هنا بتطلع مراكب الغطس والجزر." },
  { id: "white", name: "الصحراء البيضا", x: -1230, z: 170, r: 90, see: 130, fact: "الهوا نحت الحجر الجيري على شكل عيش غراب." },
  { id: "shali", name: "قلعة شالي بسيوة", x: -2100, z: -945, r: 48, see: 85, fact: "مبنية بالكرشيف: طين مخلوط بملح البحيرات." },
  { id: "karnak", name: "معابد الكرنك", x: 528, z: 1130, r: 82, see: 105, fact: "بهو الأعمدة فيه 134 عمود." },
  { id: "hatshepsut", name: "معبد حتشبسوت", x: -140, z: 1200, r: 78, see: 120, fact: "تلات أدوار منحوتة قدام جبل الدير البحري." },
  { id: "memnon", name: "تمثالا ممنون", x: 46, z: 1338, r: 26, see: 60, fact: "ارتفاع التمثال حوالي 18 متر، وعمره 3,400 سنة." },
  { id: "philae", name: "معبد فيلة", x: 185, z: 2565, r: 30, see: 190, fact: "اتنقل حجر حجر لجزيرة أعلى لإنقاذه من المية." },
  { id: "dam", name: "السد العالي", x: 330, z: 2790, r: 24, see: 90, fact: "طوله أكتر من 3.8 كيلو، ووراه بحيرة ناصر." },
  { id: "nubia", name: "القرية النوبية", x: 92, z: 2330, r: 50, see: 80, fact: "بيوت ملونة ورسومات على الحيطان وناس كرمهم معروف." },
  { id: "simbel", name: "أبو سمبل", x: -385, z: 3200, r: 56, see: 95, fact: "الشمس بتنور وش رمسيس التاني مرتين في السنة." },
];
export const mark = id => MARKS.find(m => m.id === id);
const BUMPS = [[-255, 1200, 95, 78], [-470, 3200, 62, 44], [2120, -1230, 130, 120], [1880, -1290, 120, 95], [2000, -1330, 110, 130]];

// ---------- roads ----------
export const HIGH = [
  { name: "طريق مصر إسكندرية الصحراوي", p: [[-130, -1150], [-340, -1150], [-372, -1280], [-420, -1410], [-560, -1540], [-900, -1800], [-1380, -2120], [-1540, -2240]] },
  { name: "كوبري قصر النيل", p: [[-130, -1150], [-90, -1225], [50, -1225], [170, -1225], [256, -1225], [400, -1224], [570, -1260], [690, -1270], [770, -1270]] },
  { name: "جزيرة الزمالك", w: 10, p: [[50, -1225], [66, -1270], [70, -1320]] },
  { name: "طريق السويس", p: [[950, -1270], [1040, -1330], [1130, -1400]] },
  { name: "العين السخنة", p: [[690, -1270], [760, -1160], [950, -1120], [1060, -1210], [1110, -1290]] },
  { name: "طريق الهرم", p: [[-340, -1150], [-420, -1130], [-455, -1205], [-540, -1238], [-680, -1242], [-815, -1190], [-865, -1030], [-790, -830], [-600, -860], [-480, -930], [-400, -1060], [-420, -1130]] },
  { name: "طريق الواحات", p: [[-790, -830], [-900, -520], [-1080, -100], [-1130, 250], [-1330, 300], [-1600, -100], [-1900, -560], [-2030, -770], [-2032, -910], [-2050, -1080], [-2060, -1600], [-1830, -2120], [-1750, -2240]] },
  { name: "الطريق الزراعي", p: [[400, -1500], [380, -1640], [520, -1900], [640, -2200], [700, -2300]] },
  { name: "الطريق الدولي الساحلي", p: [[-1180, -2250], [-960, -2330], [-780, -2350], [-400, -2400], [0, -2420], [440, -2380], [590, -2360], [700, -2330], [960, -2330], [1040, -2330]] },
  { name: "كورنيش إسكندرية", w: 15, p: [[-1910, -2240], [-1880, -2400], [-1790, -2460], [-1700, -2462], [-1600, -2466], [-1468, -2474], [-1290, -2468], [-1170, -2430], [-1130, -2330], [-1180, -2250]] },
  { name: "قايتباي", w: 10, p: [[-1700, -2462], [-1702, -2500]] },
  { name: "راس البر", w: 12, p: [[590, -2360], [600, -2460], [610, -2560], [598, -2632]] },
  { name: "طريق القناة", p: [[1110, -2240], [1120, -2000], [1090, -1800], [1120, -1560], [1130, -1400], [1110, -1290]] },
  { name: "كوبري السلام", hi: 24, p: [[1090, -1800], [1250, -1800], [1420, -1800], [1640, -1760]] },
  { name: "طريق سيناء", p: [[1640, -1760], [1840, -1620], [1800, -1420], [1870, -1200], [1985, -1110], [2030, -980], [1950, -860], [1930, -770]] },
  { name: "طريق البحر الأحمر", p: [[1110, -1290], [1120, -1100], [1110, -800], [1160, -300], [1270, 0], [1270, 400], [1400, 700], [1330, 900]] },
  { name: "طريق الصعيد", p: [[400, -1000], [300, -850], [240, -500], [130, -140], [110, 60], [220, 300], [420, 520], [640, 830], [650, 1120], [620, 1260], [620, 1500], [620, 1800], [560, 2100], [440, 2190]] },
  { name: "طريق الصعيد", p: [[440, 2470], [420, 2640], [380, 2745], [240, 2752], [60, 2758], [-90, 2770], [-300, 2900], [-330, 3060], [-322, 3240]] },
  { name: "طريق قنا", p: [[1330, 900], [1000, 850], [780, 1000], [650, 1120]] },
  { name: "كوبري الأقصر", p: [[470, 1536], [380, 1590], [300, 1585], [160, 1560], [70, 1420], [10, 1300], [-60, 1215]] },
  { name: "كوبري أسوان", w: 12, p: [[440, 2190], [330, 2180], [200, 2180], [110, 2230], [60, 2330], [70, 2420]] },
  { name: "غرب النيل", p: [[-210, -1015], [-170, -800], [-120, -400], [-220, 0], [-160, 320], [-30, 560], [160, 760], [180, 1000], [60, 1200], [10, 1300]] },
  { name: "طريق الأهرامات الغربي", w: 12, p: [[-600, -860], [-610, -790], [-600, -700], [-500, -600], [-170, -800]] },
];

// ---------- spatial hash of road samples ----------
const RC = 40, rkey = (x, z) => Math.floor(x / RC) * 4096 + Math.floor(z / RC);

export class World {
  constructor(baked) { // baked: the same arrays makeBase() would compute, prepared at build time
    if (baked) Object.assign(this, baked); else this.makeBase(); this.makeRoads(); this.carve(); this.makeGraph();
  }
  baseHeight(x, z) {
    const d = this.land = landDist(x, z);
    if (d < 0) return Math.max(-9, d * .3) - .2;
    let h = 2.6 * smooth(-4, 26, d);
    const inl = smooth(30, 260, d);
    const nd = x > -1400 && x < 1300 ? nileDist(x, z) : 900, green = this.green(x, z, nd);
    const desert = (1 - green) * smooth(60, 420, nd) * inl;
    h += desert * (fbm(x / 210, z / 210, 3) * 26 + Math.abs(noise(x / 75 + 5, z / 190) - .5) * 9 - 6);
    const ridge = 1 - Math.abs(fbm(x / 260, z / 260, 4) * 2 - 1);
    h += ridge * ridge * 150 * inl * smooth(620, 860, x) * smooth(-980, -700, z) * (1 - smooth(1100, 1250, x - Math.max(0, z) * .25));
    const sd = Math.hypot((x - 1960) / 1.05, (z + 1150) / 1.2);
    if (x > 1290) h += ridge * 190 * smooth(560, 160, sd) * smooth(20, 170, d) * smooth(-850, -1040, z);
    h += smooth(-2380, -2600, x) * 50 * ridge * inl + smooth(3420, 3600, z) * 40 * ridge * inl;
    return h;
  }
  green(x, z, nd = nileDist(x, z)) { // 0 desert .. 1 farmland
    if (z > 2650) return 0;
    const n = fbm(x / 130 + 40, z / 130, 2) * 120 - 60;
    const nar = smooth(1600, 2150, z); let g = smooth(lerp(250, 110, nar), lerp(150, 60, nar), nd + n * .6) * smooth(2650, 2520, z);
    if (z < -1560) { const t = (z + 1560) / -900, l = lerp(-40, -1080, t), r = lerp(110, 880, t); g = Math.max(g, smooth(-60, 60, Math.min(x - l, r - x) + n)); }
    return Math.max(g, smooth(330, 230, Math.hypot(x + 2090, z + 850) + n));
  }
  makeBase() {
    const H = this.H = new Float32Array(NX * NZ), D = this.D = new Float32Array(NX * NZ), G = this.G = new Float32Array(NX * NZ);
    for (let j = 0; j < NZ; j++) for (let i = 0; i < NX; i++) {
      const x = X0 + i * CELL, z = Z0 + j * CELL, k = j * NX + i; let h = this.baseHeight(x, z); D[k] = this.land;
      if (D[k] > 0) {
        for (const c of CITIES) { const q = Math.max(Math.abs(x - c.x) - c.nx * c.p / 2, Math.abs(z - c.z) - c.nz * c.p / 2); if (q < 170) h = lerp(2.6 * smooth(-4, 26, D[k]), h, smooth(25, 170, q)); }
        for (const [bx, bz, r, a] of BUMPS) { const q = Math.hypot(x - bx, z - bz) / r; if (q < 1.3) h = Math.max(h, a * smooth(1.25, .62, q) * (.82 + .3 * noise(x / 22, z / 22))); }
        for (const m of MARKS) { const q = Math.hypot(x - m.x, z - m.z) - m.r; if (q < 90 && m.r > 15) h = lerp((m.y || 0) + 2.6, h, smooth(4, m.y ? 84 : 90, q)); }
      }
      H[k] = h; G[k] = D[k] > 0 ? this.green(x, z) : 0;
    }
  }
  tri(A, x, z) { // same triangles as the terrain mesh
    const fx = clamp((x - X0) / CELL, 0, NX - 1.001), fz = clamp((z - Z0) / CELL, 0, NZ - 1.001), i = fx | 0, j = fz | 0, u = fx - i, v = fz - j, k = j * NX + i, a = A[k], b = A[k + 1], c = A[k + NX], d = A[k + NX + 1];
    return u + v < 1 ? a + (b - a) * u + (c - a) * v : d + (c - d) * (1 - u) + (b - d) * (1 - v);
  }
  height(x, z) { return this.tri(this.H, x, z); }
  water(x, z) { return this.tri(this.D, x, z) < 0; }
  cleared(x, z, pad = 0) { for (const m of MARKS) if (Math.hypot(x - m.x, z - m.z) < m.r + pad) return m; }

  addRoad(name, pts, w, kind, hi = 0) {
    const P = [], n = pts.length;
    for (let i = 0; i < n; i++) { const [x, z] = pts[i], wet = this.tri(this.D, x, z) < 6; P.push({ x, z, base: this.height(x, z), y: wet ? Math.max(4.2, 0) : this.height(x, z), wet, road: this.roads.length, i }); }
    if (hi) P.forEach((p, i) => p.y = Math.max(p.y, lerp(2.6, hi, smooth(0, 130, P[i].x - 1100) * smooth(1420, 1290, P[i].x))));
    const R = kind === "street" ? 0 : hi ? 1 : pts[0][0] > 1290 ? 27 : 20;
    for (let pass = 0; pass < 2 && R; pass++) { const Y = P.map(p => p.y); P.forEach((p, i) => { let s = 0, c = 0; for (let k = -R; k <= R; k++) { const q = Y[i + k]; if (q !== undefined) { s += q; c++; } } p.y = s / c; }); }
    if (kind === "high") for (const e of [0, n - 1]) { const q = this.near(P[e].x, P[e].z, 14); const d = (q ? q.p.y : Math.max(P[e].base, 2)) - P[e].y; P.forEach((p, i) => p.y += d * smooth(58, 0, Math.abs(i - e))); } // meet the road it joins
    P.forEach((p, i) => { const a = P[Math.max(0, i - 1)], b = P[Math.min(n - 1, i + 1)], l = Math.hypot(b.x - a.x, b.z - a.z) || 1; p.tx = (b.x - a.x) / l; p.tz = (b.z - a.z) / l; if (p.wet) p.y = Math.max(p.y, 3.6); p.bridge = p.wet || p.y - p.base > 5 && hi > 0; p.s = i ? P[i - 1].s + Math.hypot(p.x - a.x, p.z - a.z) : 0; });
    const r = { name, w, kind, hi, P }; this.roads.push(r);
    for (const p of P) { const k = rkey(p.x, p.z); (this.rh.get(k) || this.rh.set(k, []).get(k)).push(p); }
    return r;
  }
  makeRoads() {
    this.roads = []; this.rh = new Map(); this.cross = [];
    for (const h of HIGH) this.addRoad(h.name, curve(h.p, 6), h.w || 17, "high", h.hi);
    for (const c of CITIES) {
      const gx = i => c.x + (i - c.nx / 2) * c.p, gz = j => c.z + (j - c.nz / 2) * c.p;
      const par = (x, z, dx, dz) => { const q = this.near(x, z, 17, p => this.roads[p.road].kind !== "high"); return q && Math.abs(q.p.tx * dx + q.p.tz * dz) > .8; };
      const ok = (x, z) => this.tri(this.D, x, z) > 12 && !this.cleared(x, z, -6);
      const run = (ax, az, dx, dz, n, name) => { let seg = []; const end = () => { if (seg.length > 6) this.addRoad(name, seg, 11, "street"); seg = []; }; const st = 9, m = Math.round(n * c.p / st); for (let k = 0; k <= m; k++) { const x = ax + dx * k * n * c.p / m, z = az + dz * k * n * c.p / m; ok(x, z) && !par(x, z, dx, dz) ? seg.push([x, z]) : end(); } end(); };
      for (let j = 0; j <= c.nz; j++) run(gx(0), gz(j), 1, 0, c.nx, c.name);
      for (let i = 0; i <= c.nx; i++) run(gx(i), gz(0), 0, 1, c.nz, c.name);
      for (let i = 0; i <= c.nx; i++) for (let j = 0; j <= c.nz; j++) if (ok(gx(i), gz(j))) this.cross.push({ x: gx(i), z: gz(j) });
    }
  }
  near(x, z, max = 40, skip) { // nearest road sample
    let b = null, bd = max; const n = Math.ceil(max / RC), cx = Math.floor(x / RC), cz = Math.floor(z / RC);
    for (let i = -n; i <= n; i++) for (let j = -n; j <= n; j++) { const l = this.rh.get((cx + i) * 4096 + cz + j); if (l) for (const p of l) { if (skip && skip(p)) continue; const d = Math.hypot(p.x - x, p.z - z); if (d < bd) { bd = d; b = p; } } }
    return b && { p: b, d: bd };
  }
  carve() { // press the ground flat under every road
    const n = NX * NZ, bd = new Float32Array(n).fill(1e9), by = new Float32Array(n);
    for (const r of this.roads) for (const p of r.P) {
      if (p.bridge) continue; const u = r.P[p.i - 1] || p, v = r.P[p.i + 1] || p, slope = (v.y - u.y) / (Math.hypot(v.x - u.x, v.z - u.z) || 1);
      const R = r.w / 2 + 44, q = Math.ceil(R / CELL), ci = Math.round((p.x - X0) / CELL), cj = Math.round((p.z - Z0) / CELL);
      for (let j = Math.max(0, cj - q); j <= Math.min(NZ - 1, cj + q); j++) for (let i = Math.max(0, ci - q); i <= Math.min(NX - 1, ci + q); i++) { const k = j * NX + i, d = Math.hypot(X0 + i * CELL - p.x, Z0 + j * CELL - p.z) - r.w / 2; if (d < bd[k]) { bd[k] = d; by[k] = p.y + slope * clamp((X0 + i * CELL - p.x) * p.tx + (Z0 + j * CELL - p.z) * p.tz, -6, 6); } }
    }
    for (let k = 0; k < n; k++) if (bd[k] < 44 && this.D[k] > -2) this.H[k] = lerp(Math.max(by[k], 1.2), this.H[k], smooth(12, 44, bd[k]));
    for (const r of this.roads) for (const p of r.P) if (!p.bridge) p.y = this.height(p.x, p.z);
  }
  // ground under a wheel: bridge deck when you are on one, otherwise the land
  ground(x, z, y = 1e9) {
    const g = this.height(x, z), q = this.near(x, z, 26, p => !p.bridge || y < p.y - 3);
    if (q) { const P = this.roads[q.p.road].P, r = this.roads[q.p.road], p = q.p, along = (x - p.x) * p.tx + (z - p.z) * p.tz, side = Math.abs((x - p.x) * p.tz - (z - p.z) * p.tx); if (side < r.w / 2 + 1) { const o = P[p.i + (along > 0 ? 1 : -1)]; if (o) { const t = clamp(Math.abs(along) / Math.hypot(o.x - p.x, o.z - p.z), 0, 1); return Math.max(lerp(p.y, o.y, t), g); } return Math.max(p.y, g); } }
    return g;
  }
  makeGraph() {
    this.nodes = []; for (const r of this.roads) for (const p of r.P) { p.id = this.nodes.length; p.e = []; this.nodes.push(p); }
    const link = (a, b) => { const d = Math.hypot(a.x - b.x, a.z - b.z); a.e.push([b.id, d]); b.e.push([a.id, d]); };
    for (const r of this.roads) for (let i = 1; i < r.P.length; i++) link(r.P[i - 1], r.P[i]);
    for (const p of this.nodes) { const cx = Math.floor(p.x / RC), cz = Math.floor(p.z / RC), best = new Map(); for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) for (const q of this.rh.get((cx + i) * 4096 + cz + j) || []) if (q.road !== p.road && Math.abs(q.y - p.y) < 3) { const d = Math.hypot(q.x - p.x, q.z - p.z); if (d < 13 && d < (best.get(q.road)?.[1] ?? 99)) best.set(q.road, [q, d]); } for (const [q] of best.values()) if (q.id > p.id) link(p, q); }
  }
  route(ax, az, bx, bz) { // A* over the road samples
    const s = this.near(ax, az, 500), t = this.near(bx, bz, 500); if (!s || !t) return null;
    const N = this.nodes, goal = t.p, G = new Map([[s.p.id, 0]]), from = new Map(), heap = [[0, s.p.id]], done = new Set(), h = p => Math.hypot(p.x - goal.x, p.z - goal.z);
    const push = v => { heap.push(v); let i = heap.length - 1; while (i) { const q = i - 1 >> 1; if (heap[q][0] <= heap[i][0]) break; [heap[q], heap[i]] = [heap[i], heap[q]]; i = q; } };
    const pop = () => { const r = heap[0], l = heap.pop(); if (heap.length) { heap[0] = l; let i = 0; for (; ;) { let c = 2 * i + 1; if (c >= heap.length) break; if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++; if (heap[i][0] <= heap[c][0]) break; [heap[c], heap[i]] = [heap[i], heap[c]]; i = c; } } return r; };
    while (heap.length) { const [, u] = pop(); if (done.has(u)) continue; done.add(u); if (u === goal.id) { const out = []; for (let k = u; k !== undefined; k = from.get(k)) out.push(N[k]); out.reverse(); return { pts: out, len: G.get(u) }; } for (const [v, w] of N[u].e) { const g = G.get(u) + w; if (g < (G.get(v) ?? 1e9)) { G.set(v, g); from.set(v, u); push([g + h(N[v]), v]); } } }
    return null;
  }
  region(x, z) {
    let b = null, bd = 420; for (const c of CITIES) { const d = Math.max(Math.abs(x - c.x) - c.nx * c.p / 2, Math.abs(z - c.z) - c.nz * c.p / 2); if (d < bd) { bd = d; b = c; } }
    if (b && bd < 60) return b.name; const r = this.near(x, z, 30, p => this.roads[p.road].kind === "street"); if (r) return this.roads[r.p.road].name;
    return x > 1290 && z < -480 ? "سيناء" : z < -1600 && Math.abs(x) < 900 ? "الدلتا" : x < -900 ? "الصحراء الغربية" : x > 700 ? "الصحراء الشرقية" : "وادي النيل";
  }
}
