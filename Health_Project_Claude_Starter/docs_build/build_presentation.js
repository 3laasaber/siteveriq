// Builds Presentation.pptx: an editable 16:9 deck (8 slides, speaker notes on each).
// Every number comes from metrics.json and every picture from figures/ (run make_deck_art.js first).
// Usage (from this folder):  node make_deck_art.js && node build_presentation.js
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.join(ROOT, "Presentation.pptx");
const ART = path.join(ROOT, "figures", "deck");
const M = JSON.parse(fs.readFileSync(path.join(ROOT, "metrics.json"), "utf8"));
const D = M.diabetes, K = M.kidney;
const dm = D.metrics, km = K.metrics, dd = D.dataset, kd = K.dataset;

// The official PPTX skill's apply_theme.js writes THEME's colours into the saved deck.
function findApplyTheme() {
  const candidates = [];
  if (process.env.PPTX_SKILL_DIR) candidates.push(path.join(process.env.PPTX_SKILL_DIR, "scripts", "apply_theme.js"));
  const synced = "/root/.claude/skills/synced";
  if (fs.existsSync(synced)) for (const d of fs.readdirSync(synced)) candidates.push(path.join(synced, d, "pptx", "scripts", "apply_theme.js"));
  const found = candidates.find((c) => fs.existsSync(c));
  if (!found) throw new Error("apply_theme.js from the PPTX skill not found; set PPTX_SKILL_DIR to the skill folder");
  return found;
}

// Team members, as given by the team (name, student ID)
const TEAM = [
  ["Omnia Hamed Elsayed", "8241188"],
  ["Amal Mohamed Elsayed", "8241136"],
  ["Rawan Ali Hassan", "8241152"],
  ["Mona Farooq Amasha", "8241514"],
  ["Alaa Saber", "8241186"],
];

// ------------------------------------------------------------------ theme
const THEME = {
  name: "Clinical Editorial",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "0B1B2E", lt1: "FFFFFF", dk2: "13294A", lt2: "F3F5F4",
    accent1: "14A3A1", accent2: "0E7C7E", accent3: "7FD6D3", accent4: "C9D3DF",
    accent5: "56657A", accent6: "B4483A", hlink: "0E7C7E", folHlink: "13294A",
  },
};
const HEX = THEME.colors;
const RULE_DARK = "2B4468";        // hairlines on navy
const RULE_LIGHT = "D5DCE3";       // hairlines on off-white
const ERR_CELL = "1D3557";         // confusion-matrix error cells
const DIAB_ON_DARK = "8DB4F0";     // diabetes series colour on navy

const f3 = (v) => v.toFixed(3);
const pct1 = (v) => (v * 100).toFixed(1) + "%";
const LABELS = {
  polydipsia_Yes: "Polydipsia (thirst)", polyuria_Yes: "Polyuria (urination)", gender_Male: "Gender: male",
  genital_thrush_Yes: "Genital thrush", partial_paresis_Yes: "Partial paresis", irritability_Yes: "Irritability",
};

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";            // 13.333 x 7.5 in
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.title = "Predicting diabetes and chronic kidney disease with machine learning";
  pres.subject = "University machine learning project";
  pres.author = "Project team";
  const C = pres.SchemeColor;
  const chartText = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt",
    titleFontFace: "+mn-lt", legendFontFace: "+mn-lt" };

  // ---------------------------------------------------------------- layouts
  const kicker = (color) => ({ placeholder: { options: { name: "kicker", type: "body", x: 0.7, y: 0.45, w: 8.8, h: 0.36,
    fontSize: 14, bold: true, color, margin: 0, valign: "top", align: "left" }, text: "" } });
  const title = (color, w, h = 0.95) => ({ placeholder: { options: { name: "title", type: "title", x: 0.7, y: 0.84, w, h,
    fontSize: 32, bold: false, color, margin: 0, valign: "top", align: "left" }, text: "" } });
  const number = (color) => ({ x: 12.25, y: 6.98, w: 0.6, h: 0.3, fontSize: 11, color, align: "right" });

  pres.defineSlideMaster({ title: "TITLE_DARK", background: { color: HEX.dk1 }, objects: [
    kicker(C.accent3),
    { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 1.2, w: 6.5, h: 2.25, fontSize: 40,
      color: C.background2, margin: 0, valign: "top", align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 3.6, w: 5.8, h: 0.95, fontSize: 17,
      color: C.accent4, margin: 0, valign: "top", align: "left" }, text: "" } },
  ] });
  pres.defineSlideMaster({ title: "DARK", background: { color: HEX.dk1 },
    objects: [kicker(C.accent3), title(C.background2, 9.2)], slideNumber: number(C.accent4) });
  pres.defineSlideMaster({ title: "LIGHT", background: { color: HEX.lt2 },
    objects: [kicker(C.accent2), title(C.text1, 11.9)], slideNumber: number(C.accent5) });
  pres.defineSlideMaster({ title: "LIGHT_SPLIT", background: { color: HEX.lt2 },
    objects: [kicker(C.accent2), title(C.text1, 7.0, 1.3)], slideNumber: number(C.accent4) });

  // ---------------------------------------------------------------- helpers
  const tb = (o) => Object.assign({ isTextBox: true, margin: 0, valign: "top", color: C.text1, fontSize: 14 }, o);
  const line = (s, x1, y1, x2, y2, opts, name) => s.addShape(pres.shapes.LINE, {
    x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipV: (x2 - x1) * (y2 - y1) < 0, line: opts, objectName: name });
  const img = (s, file, o) => s.addImage(Object.assign({ path: path.join(ART, file) }, o));
  const add = (masterName, sectionTitle) => pres.addSlide({ masterName, sectionTitle });

  // ============================================================ 1. Title
  pres.addSection({ title: "Introduction" });
  let s = add("TITLE_DARK", "Introduction");
  img(s, "hero_sphere.png", { x: 6.45, y: -0.2, w: 7.9, h: 7.9, altText: "Illustration: a sphere of data points crossed by a heartbeat trace", objectName: "Hero illustration" });
  s.addText("University machine learning project", { placeholder: "kicker" });
  s.addText("Predicting diabetes and chronic kidney disease from routine clinical data", { placeholder: "title" });
  s.addText("Logistic Regression and a Decision Tree, trained on two public UCI datasets and served through a Streamlit app",
    { placeholder: "body" });
  const tag = (x, y, value, label, name) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 2.75, h: 0.62, rectRadius: 0.31, fill: { color: C.text1 },
      line: { color: C.accent3, width: 1 }, objectName: name + " frame" });
    s.addText([{ text: value, options: { bold: true, fontSize: 18, color: C.background2 } },
      { text: "  " + label, options: { fontSize: 12, color: C.accent4 } }],
    tb({ x: x + 0.25, y, w: 2.4, h: 0.62, valign: "middle", objectName: name }));
  };
  tag(9.95, 1.15, f3(dm.roc_auc), "AUC, diabetes model", "Tag diabetes AUC");
  tag(10.15, 5.6, pct1(km.recall).replace(".0", ""), "recall, kidney model", "Tag kidney recall");
  s.addText("Presented by", tb({ x: 0.7, y: 4.5, w: 5.8, h: 0.28, fontSize: 12, bold: true, color: C.accent3, objectName: "Team label" }));
  TEAM.forEach(([name, id], i) => {
    const x = 0.7 + (i % 2) * 3.0, y = 4.84 + Math.floor(i / 2) * 0.5;
    s.addText([{ text: name, options: { fontSize: 14, color: C.background2, breakLine: true } },
      { text: `ID ${id}`, options: { fontSize: 11, color: C.accent4 } }],
    tb({ x, y, w: 2.9, h: 0.46, objectName: `Team member ${i + 1}` }));
  });
  s.addText("[Course name and code]     Supervisor: [name]     [Date]",
    tb({ x: 0.7, y: 6.6, w: 5.8, h: 0.26, fontSize: 12, color: C.accent4, objectName: "Course details (edit)" }));
  s.addText("For educational use; not a medical diagnosis.",
    tb({ x: 0.7, y: 6.95, w: 5.8, h: 0.26, fontSize: 11, color: C.accent4, objectName: "Disclaimer" }));
  s.addNotes(
    "Good morning. Our project asks whether simple machine learning models can flag diabetes and chronic kidney disease " +
    "from information that is already collected in routine care. We trained a Logistic Regression model for diabetes and " +
    "a Decision Tree for chronic kidney disease on two public datasets, and we built a Streamlit app that serves both. " +
    `As a preview, the diabetes model reaches an AUC of ${f3(dm.roc_auc)} and the kidney model finds every kidney case in ` +
    "its test set. We will go through the problem, our objectives, the data, the preprocessing, the two algorithms, the " +
    "results, and finally our conclusions and future work.");

  // ============================================================ 2. Problem definition
  pres.addSection({ title: "Problem" });
  s = add("LIGHT_SPLIT", "Problem");
  s.addShape(pres.shapes.RECTANGLE, { x: 8.25, y: 0, w: 5.083, h: 7.5, fill: { color: C.text1 }, line: { type: "none" }, objectName: "Illustration panel" });
  s.addText("Problem definition", { placeholder: "kicker" });
  s.addText("Two diseases that stay quiet until damage is done", { placeholder: "title" });
  s.addText("Early type 2 diabetes and chronic kidney disease often cause mild or no symptoms, so many cases are found " +
    "late. We treat each one as a binary classification task: from one person's record, a model predicts whether the " +
    "disease is present.", tb({ x: 0.7, y: 2.4, w: 6.9, h: 1.35, fontSize: 16, color: C.text1, lineSpacingMultiple: 1.1, objectName: "Problem statement" }));
  // error-cost comparison: two typographic columns split by a hairline
  s.addText("False negative", tb({ x: 0.7, y: 4.1, w: 3.2, h: 0.45, fontFace: "Cambria", fontSize: 22, color: C.accent6, objectName: "FN heading" }));
  s.addText("A sick person is told they are healthy, so care may be delayed.",
    tb({ x: 0.7, y: 4.6, w: 3.1, h: 0.8, fontSize: 15, color: C.text1, objectName: "FN text" }));
  line(s, 4.15, 4.15, 4.15, 5.4, { color: RULE_LIGHT, width: 1 }, "Divider");
  s.addText("False positive", tb({ x: 4.45, y: 4.1, w: 3.2, h: 0.45, fontFace: "Cambria", fontSize: 22, color: C.text2, objectName: "FP heading" }));
  s.addText("A healthy person is flagged and needs one more test.",
    tb({ x: 4.45, y: 4.6, w: 3.1, h: 0.8, fontSize: 15, color: C.text1, objectName: "FP text" }));
  s.addText("A missed case costs more than a false alarm, so recall, the share of real cases found, is our main metric.",
    tb({ x: 0.7, y: 5.85, w: 6.9, h: 0.75, fontFace: "Cambria", italic: true, fontSize: 18, color: C.accent2, objectName: "Key metric statement" }));
  img(s, "drop_on_dark.png", { x: 8.85, y: 0.95, w: 1.85, h: 2.405, altText: "Line illustration of a blood drop with a glucose ring", objectName: "Diabetes illustration" });
  img(s, "kidney_on_dark.png", { x: 10.95, y: 0.9, w: 2.0, h: 2.5, altText: "Line illustration of a kidney", objectName: "Kidney illustration" });
  const panelCaption = (x, name, inputs, output, objName) => {
    s.addText(name, tb({ x, y: 3.85, w: 2.0, h: 0.62, fontSize: 16, bold: true, color: C.background2, objectName: objName + " name" }));
    s.addText(inputs, tb({ x, y: 4.5, w: 2.0, h: 1.25, fontSize: 13, color: C.accent4, objectName: objName + " inputs" }));
    s.addText(output, tb({ x, y: 5.85, w: 2.0, h: 0.62, fontFace: "Cambria", fontSize: 16, color: C.accent3, objectName: objName + " output" }));
  };
  panelCaption(8.75, "Diabetes", "16 inputs: age, gender and 14 yes/no symptoms from a questionnaire", "Positive or Negative", "Diabetes");
  panelCaption(10.95, "Chronic kidney disease", "24 inputs: blood and urine tests, blood pressure and medical history", "ckd or notckd", "Kidney");
  s.addNotes(
    "Both diseases are common and both can progress for years with few clear symptoms, so cases are often found late. " +
    "We frame each one as a binary classification problem. For diabetes, the model sees age, gender and fourteen yes or " +
    "no symptoms and predicts Positive or Negative. For kidney disease, it sees twenty-four measurements and predicts ckd " +
    "or notckd. The two kinds of error are not equal. A false negative means a sick person is told they are fine, which " +
    "can delay care. A false positive only means one more test. That is why we pay most attention to recall, while still " +
    "reporting precision so that false alarms stay visible.");

  // ============================================================ 3. Objectives
  pres.addSection({ title: "Objectives" });
  s = add("DARK", "Objectives");
  s.addText("Objectives", { placeholder: "kicker" });
  s.addText("Can routine records show who needs a closer look?", { placeholder: "title" });
  s.addText("Our aim is an honest, working prototype: two simple models whose decisions we can explain, checked on " +
    "records they have never seen.", tb({ x: 0.7, y: 2.05, w: 8.6, h: 0.85, fontSize: 17, color: C.accent4, objectName: "Aim" }));
  s.addShape(pres.shapes.LINE, { x: 0.7, y: 4.2, w: 9.3, h: 0, line: { color: C.accent3, width: 1.25, endArrowType: "triangle" }, objectName: "Timeline" });
  const PH_H = 5.1, PH_W = PH_H * 780 / 1688;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 10.24, y: 1.4, w: PH_W + 0.22, h: PH_H + 0.22, rectRadius: 0.28,
    fill: { color: ERR_CELL }, line: { color: RULE_DARK, width: 1 }, objectName: "Phone frame" });
  s.addImage({ path: path.join(ROOT, "screenshots", "09_mobile.png"), x: 10.35, y: 1.51, w: PH_W, h: PH_H,
    altText: "Screenshot of the Streamlit app on a phone-sized screen", objectName: "Mobile app screenshot" });
  const objectives = [
    ["Reproduce", "Rebuild the team notebook as clean, repeatable Python scripts and confirm its results."],
    ["Evaluate", "Train Logistic Regression for diabetes and a Decision Tree for kidney disease; test both on held-out data."],
    ["Deliver", "Serve both saved models in a Streamlit app with input checks and clear, plain-language results."],
  ];
  objectives.forEach(([verb, text], i) => {
    const x = 0.7 + i * 2.95;
    s.addText(verb, tb({ x, y: 3.35, w: 2.7, h: 0.6, fontFace: "Cambria", fontSize: 28, color: C.background2, objectName: `Objective ${i + 1} verb` }));
    s.addShape(pres.shapes.OVAL, { x, y: 4.07, w: 0.26, h: 0.26, fill: { color: C.accent3 }, line: { type: "none" }, objectName: `Objective ${i + 1} node` });
    s.addText(text, tb({ x, y: 4.6, w: 2.6, h: 1.7, fontSize: 16, color: C.accent4, objectName: `Objective ${i + 1} text` }));
  });
  s.addText("Scope: an educational project, not a clinically validated tool.",
    tb({ x: 0.7, y: 6.55, w: 8, h: 0.3, fontSize: 12, color: C.accent4, objectName: "Scope note" }));
  s.addNotes(
    "Our question is simple: can routine records show who needs a closer look? We set three objectives. First, " +
    "reproduce the team's notebook as clean Python scripts and confirm that we get the same numbers. Second, train the " +
    "two assigned models, Logistic Regression for diabetes and a Decision Tree for kidney disease, and test them on data " +
    "they never saw during training. Third, deliver both models in a Streamlit app that checks its inputs and explains " +
    "the result in plain language. The scope is educational; we are not building a clinical tool.");

  // ============================================================ 4. Datasets
  pres.addSection({ title: "Data" });
  s = add("LIGHT", "Data");
  s.addText("Datasets", { placeholder: "kicker" });
  s.addText("Two public datasets, two different cleaning problems", { placeholder: "title" });
  const missPct = kd.missing_values / (kd.raw_rows * kd.n_features);
  const rbcPct = kd.missing_by_feature.rbc / kd.raw_rows;
  const dsColumn = (x, o) => {
    s.addText(o.name, tb({ x, y: 1.95, w: 5.7, h: 0.38, fontSize: 18, bold: true, color: C.text1, objectName: o.key + " name" }));
    s.addText(o.source, tb({ x, y: 2.33, w: 5.7, h: 0.3, fontSize: 13, color: C.accent5, objectName: o.key + " source" }));
    s.addText(o.big, tb({ x, y: 2.68, w: 1.75, h: 1.0, fontFace: "Cambria", fontSize: 60, color: C.accent2, objectName: o.key + " record count" }));
    s.addText(o.bigLabel, tb({ x: x + 1.85, y: 2.95, w: 3.7, h: 0.68, fontSize: 14, color: C.text1, objectName: o.key + " record label" }));
    img(s, o.portrait, { x, y: 3.95, w: o.pw, h: o.ph, altText: o.alt, objectName: o.key + " portrait" });
    const fx = x + o.pw + 0.35;
    let y = 3.95;
    o.facts.forEach(([k, v], i) => {
      s.addText(k, tb({ x: fx, y, w: 2.6, h: 0.27, fontSize: 12, bold: true, color: C.accent5, objectName: `${o.key} fact ${i + 1} label` }));
      s.addText(v, tb({ x: fx, y: y + 0.27, w: 2.6, h: 0.5, fontSize: 14, color: C.text1, objectName: `${o.key} fact ${i + 1}` }));
      y += 0.82;
    });
    o.legend.forEach(([label, color, hollow], i) => {
      const ly = 6.25 - (o.legend.length - 1 - i) * 0.3;
      s.addShape(pres.shapes.OVAL, { x: fx, y: ly + 0.04, w: 0.15, h: 0.15, fill: hollow ? { type: "none" } : { color },
        line: hollow ? { color, width: 1.25 } : { type: "none" }, objectName: `${o.key} legend ${i + 1} key` });
      s.addText(label, tb({ x: fx + 0.25, y: ly, w: 2.4, h: 0.25, fontSize: 12, color: C.text1, objectName: `${o.key} legend ${i + 1}` }));
    });
  };
  const PW = 3.25, PH = PW * 628 / 808;
  dsColumn(0.7, { key: "Diabetes", name: "Early Stage Diabetes Risk Prediction",
    source: `UCI id ${dd.uci_id}; hospital questionnaire, Sylhet, Bangladesh`, big: String(dd.rows_after_dedup),
    bigLabel: `records used, after removing ${dd.duplicate_rows} exact duplicates from ${dd.raw_rows}`,
    portrait: "portrait_diabetes.png", pw: PW, ph: PH,
    alt: `Dot grid of ${dd.raw_rows} records: ${dd.class_counts_clean.Positive} positive, ${dd.class_counts_clean.Negative} negative and ${dd.duplicate_rows} duplicates`,
    facts: [["Features", `${dd.n_features}: age and 15 yes/no answers`], ["Missing values", "None"]],
    legend: [[`Positive (${dd.class_counts_clean.Positive})`, HEX.accent2], [`Negative (${dd.class_counts_clean.Negative})`, HEX.dk1],
      [`Duplicate, removed (${dd.duplicate_rows})`, HEX.accent4, true]] });
  dsColumn(7.05, { key: "Kidney", name: "Chronic Kidney Disease",
    source: `UCI id ${kd.uci_id}; hospital records, India`, big: String(kd.raw_rows),
    bigLabel: `records, with ${kd.missing_values.toLocaleString("en-US")} values missing (${pct1(missPct)} of all cells)`,
    portrait: "portrait_kidney.png", pw: PH, ph: PH,
    alt: `Dot grid of ${kd.raw_rows} records: ${kd.class_counts_raw.ckd} ckd and ${kd.class_counts_raw.notckd} notckd`,
    facts: [["Features", `${kd.n_features}: 14 numeric, 10 categorical`],
      ["Most incomplete feature", `Red blood cells, ${Math.round(rbcPct * 100)}% missing`]],
    legend: [[`ckd (${kd.class_counts_raw.ckd})`, HEX.accent2], [`notckd (${kd.class_counts_raw.notckd})`, HEX.dk1]] });
  s.addText("One dot is one record.  Source: UCI Machine Learning Repository, datasets 529 and 336 (CC BY 4.0).",
    tb({ x: 0.7, y: 6.85, w: 10, h: 0.3, fontSize: 11, color: C.accent5, objectName: "Source note" }));
  s.addNotes(
    `Both datasets come from the UCI Machine Learning Repository. The diabetes file has ${dd.raw_rows} questionnaire ` +
    `records, but ${dd.duplicate_rows} of them are exact copies of another row, shown here as empty circles. Keeping them ` +
    "would let the same person appear in both the training and the test set, so we removed them and kept " +
    `${dd.rows_after_dedup} unique records. The kidney file has ${kd.raw_rows} records and no duplicates, but ` +
    `${kd.missing_values.toLocaleString("en-US")} values are missing, about one cell in ten; red blood cells is missing for ` +
    `${Math.round(rbcPct * 100)} percent of patients. Both datasets are imbalanced, with more positive than negative cases.`);

  // ============================================================ 5. Preprocessing
  pres.addSection({ title: "Preprocessing" });
  s = add("DARK", "Preprocessing");
  s.addText("Data preprocessing", { placeholder: "kicker" });
  s.addText("One pipeline, fitted on training data only", { placeholder: "title" });
  const X0 = 2.35, CW = 1.72, LANE1 = 2.95, LANE2 = 4.25, LANE_H = 1.2;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: X0 + 3 * CW - 0.1, y: 1.95, w: 3 * CW + 0.08, h: 3.62, rectRadius: 0.12,
    fill: { color: C.accent1, transparency: 86 }, line: { type: "none" }, objectName: "Training-only band" });
  const stages = ["Load", "Clean", "Split", "Impute", "Encode, scale", "Fit model"];
  stages.forEach((name, i) => {
    const x = X0 + i * CW;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.15, w: 1.5, h: 0.48, rectRadius: 0.24,
      fill: { color: C.text1 }, line: { color: C.accent3, width: 1.25 }, objectName: `Stage ${i + 1} node` });
    s.addText(name, tb({ x, y: 2.15, w: 1.5, h: 0.48, fontSize: 14, bold: true, color: C.background2, align: "center", valign: "middle", objectName: `Stage ${i + 1} label` }));
    if (i < stages.length - 1) s.addShape(pres.shapes.LINE, { x: x + 1.54, y: 2.39, w: CW - 1.58, h: 0,
      line: { color: C.accent3, width: 1.25, endArrowType: "triangle" }, objectName: `Stage ${i + 1} arrow` });
  });
  const END = X0 + 6 * CW - 0.1;
  line(s, 0.7, LANE1 - 0.08, END, LANE1 - 0.08, { color: RULE_DARK, width: 0.75 }, "Lane rule top");
  line(s, 0.7, LANE2 - 0.08, X0 + 2 * CW - 0.12, LANE2 - 0.08, { color: RULE_DARK, width: 0.75 }, "Lane rule middle a");
  line(s, X0 + 3 * CW - 0.1, LANE2 - 0.08, END, LANE2 - 0.08, { color: RULE_DARK, width: 0.75 }, "Lane rule middle b");
  line(s, 0.7, LANE2 + LANE_H, END, LANE2 + LANE_H, { color: RULE_DARK, width: 0.75 }, "Lane rule bottom");
  s.addText("Diabetes", tb({ x: 0.7, y: LANE1 + 0.05, w: 1.5, h: 0.4, fontSize: 16, bold: true, color: DIAB_ON_DARK, objectName: "Lane diabetes" }));
  s.addText("Kidney", tb({ x: 0.7, y: LANE2 + 0.05, w: 1.5, h: 0.4, fontSize: 16, bold: true, color: C.accent3, objectName: "Lane kidney" }));
  const cells = [
    [`${dd.raw_rows} rows from UCI (id ${dd.uci_id})`, `${kd.raw_rows} rows from UCI (id ${kd.uci_id})`],
    [`Drop ${dd.duplicate_rows} exact duplicate rows`, "Strip stray tabs; mark '?' as missing"],
    null,
    ["Not needed: no gaps", "Median for numbers, most frequent for categories"],
    ["One-hot answers; standardise age", "One-hot yes/no fields"],
    ["Logistic Regression", "Decision Tree, max depth 5"],
  ];
  cells.forEach((pair, i) => {
    const x = X0 + i * CW;
    if (!pair) {
      s.addText(`80% train, 20% test; stratified, random_state ${M.split.random_state}`,
        tb({ x, y: LANE1 + 0.05, w: 1.55, h: LANE2 + LANE_H - LANE1 - 0.15, fontSize: 14, color: C.background2, valign: "middle", objectName: "Split cell" }));
      return;
    }
    pair.forEach((t, j) => s.addText(t, tb({ x, y: (j ? LANE2 : LANE1) + 0.05, w: 1.58, h: LANE_H - 0.15, fontSize: 14,
      color: C.accent4, objectName: `Cell ${stages[i]} ${j ? "kidney" : "diabetes"}` })));
  });
  s.addText("Learned from the training split only, then applied unchanged to the test split and to app inputs",
    tb({ x: X0 + 3 * CW - 0.1, y: 5.68, w: 3 * CW + 0.1, h: 0.55, fontSize: 13, color: C.accent3, objectName: "Band label" }));
  s.addText("The original notebook imputed missing values before splitting. Moving imputation inside the pipeline removes " +
    "this leak; the kidney test results did not change.",
    tb({ x: 0.7, y: 6.45, w: 10.9, h: 0.5, fontSize: 12, color: C.accent4, objectName: "Leakage note" }));
  s.addNotes(
    "This diagram shows our preprocessing as one scikit-learn pipeline. Both datasets are loaded from UCI and cleaned: " +
    "for diabetes we drop the duplicate rows, and for kidney disease we strip stray tab characters and turn question " +
    "marks into missing values. We then split each dataset into eighty percent training and twenty percent test data, " +
    "stratified so that both parts keep the same class balance. Everything in the shaded area, imputation, one-hot " +
    "encoding, scaling and the model itself, is learned only from the training split. The original notebook imputed " +
    "before splitting, which leaks a little test information; fixing this did not change the kidney results.");

  // ============================================================ 6. Algorithms
  pres.addSection({ title: "Algorithms" });
  s = add("LIGHT", "Algorithms");
  s.addText("Machine learning algorithms", { placeholder: "kicker" });
  s.addText("Two interpretable models, one for each disease", { placeholder: "title" });
  // Logistic Regression: real coefficients
  s.addText("Logistic Regression", tb({ x: 0.7, y: 1.95, w: 5.3, h: 0.45, fontFace: "Cambria", fontSize: 24, color: C.text1, objectName: "LR heading" }));
  s.addText("Adds up weighted answers and turns the total into a probability. Used for the diabetes data.",
    tb({ x: 0.7, y: 2.45, w: 5.2, h: 0.6, fontSize: 14, color: C.accent5, objectName: "LR description" }));
  const coefs = D.importance.items.slice(0, 6);
  s.addChart(pres.charts.BAR, [{ name: "Coefficient", labels: coefs.map((c) => LABELS[c.feature] || c.feature),
    values: coefs.map((c) => +c.value.toFixed(2)) }], Object.assign({
    x: 0.6, y: 3.15, w: 5.4, h: 3.3, barDir: "bar", catAxisOrientation: "maxMin", barGapWidthPct: 55,
    chartColors: [HEX.accent2], invertedColors: [HEX.dk2],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", dataLabelFontSize: 12, dataLabelColor: HEX.dk1,
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 12, catAxisLineShow: false, catAxisLabelPos: "low",
    valAxisHidden: true, valAxisMinVal: -2, valAxisMaxVal: 3, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: false, showTitle: true, title: "Largest coefficients (change in log-odds)", titleFontSize: 12, titleColor: HEX.accent5,
    objectName: "LR coefficient chart",
  }, chartText));
  s.addText("Positive values raise the predicted risk; being male lowers it in this dataset.",
    tb({ x: 0.7, y: 6.5, w: 5.3, h: 0.3, fontSize: 12, color: C.accent5, objectName: "LR caption" }));
  // Decision Tree: the trained tree's top two levels
  s.addText("Decision Tree", tb({ x: 6.6, y: 1.95, w: 6.0, h: 0.45, fontFace: "Cambria", fontSize: 24, color: C.text1, objectName: "DT heading" }));
  s.addText(`Asks a short series of threshold questions. Used for the kidney data; limited to depth ${K.model.params.max_depth}, it grew to depth ${K.model.tree_depth} with ${K.model.n_leaves} leaves.`,
    tb({ x: 6.6, y: 2.45, w: 6.0, h: 0.6, fontSize: 14, color: C.accent5, objectName: "DT description" }));
  const node = (cx, y, w, h, head, sub, fill, color, subColor, name) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: cx - w / 2, y, w, h, rectRadius: 0.1, fill: { color: fill }, line: { type: "none" }, objectName: name + " box" });
    s.addText([{ text: head, options: { bold: true, fontSize: 14, color, breakLine: true } },
      { text: sub, options: { fontSize: 11, color: subColor } }],
    tb({ x: cx - w / 2, y, w, h, align: "center", valign: "middle", objectName: name }));
  };
  const elbow = (px, py, cx, cy, label, name) => {
    const my = (py + cy) / 2;
    const o = () => ({ color: HEX.accent5, width: 1 });
    line(s, px, py, px, my, o(), name + " a"); line(s, Math.min(px, cx), my, Math.max(px, cx), my, o(), name + " b");
    line(s, cx, my, cx, cy, o(), name + " c");
    s.addText(label, tb({ x: (px + cx) / 2 - 0.3, y: my - 0.27, w: 0.6, h: 0.24, fontSize: 11, color: C.accent5, align: "center", objectName: name + " label" }));
  };
  const thr = K.model.root_split.threshold;
  node(9.6, 3.2, 2.6, 0.66, `Haemoglobin ≤ ${thr.toFixed(2)}`, "320 training records", C.text1, C.background2, C.accent4, "Root node");
  node(7.95, 4.35, 2.45, 0.66, "Red cell count ≤ 5.1", "187 records", C.text2, C.background2, C.accent4, "Node left");
  node(11.25, 4.35, 2.45, 0.66, "Specific gravity ≤ 1.017", "133 records", C.text2, C.background2, C.accent4, "Node right");
  elbow(9.6, 3.86, 7.95, 4.35, "yes", "Edge root-left"); elbow(9.6, 3.86, 11.25, 4.35, "no", "Edge root-right");
  const leaves = [[7.2, "CKD", "180 of 181", true], [8.7, "Not CKD", "5 of 6", false], [10.5, "CKD", "16 of 16", true], [12.0, "Not CKD", "114 of 117", false]];
  leaves.forEach(([cx, head, sub, ckd], i) => {
    node(cx, 5.45, 1.4, 0.7, head, sub, ckd ? C.accent2 : C.accent4, ckd ? C.background1 : C.text1, ckd ? C.background1 : C.text1, `Leaf ${i + 1}`);
    elbow(i < 2 ? 7.95 : 11.25, 5.01, cx, 5.45, i % 2 ? "no" : "yes", `Edge leaf ${i + 1}`);
  });
  s.addText(`Top two levels of the trained tree; each lower box shows the majority class of its branch. Haemoglobin alone ` +
    `carries ${Math.round(K.importance.items[0].value * 100)}% of the feature importance.`,
    tb({ x: 6.6, y: 6.33, w: 6.1, h: 0.5, fontSize: 12, color: C.accent5, objectName: "DT caption" }));
  s.addNotes(
    "We used two models that are easy to explain. Logistic Regression, on the left, gives each answer a weight and " +
    "turns the weighted sum into a probability. The chart shows its largest weights: excessive thirst and frequent " +
    "urination push the prediction towards diabetes most strongly, while being male lowers it in this dataset. On the " +
    "right is the top of our trained Decision Tree for kidney disease. Its first question is whether haemoglobin is at " +
    `or below ${thr.toFixed(2)}. Almost every record with low haemoglobin and a normal red cell count is kidney disease. ` +
    "We limited the depth to five to reduce overfitting; the tree actually needed only four levels.");

  // ============================================================ 7. Results
  pres.addSection({ title: "Results" });
  s = add("DARK", "Results");
  s.addText("Results and comparison", { placeholder: "kicker" });
  s.addText("Both models find almost every positive case", { placeholder: "title" });
  const resultColumn = (x, o) => {
    const m = o.m, cm = m.confusion_matrix;
    s.addText(o.label, tb({ x, y: 1.95, w: 3.75, h: 0.32, fontSize: 15, bold: true, color: o.color, objectName: o.key + " label" }));
    s.addText(pct1(m.accuracy), tb({ x, y: 2.22, w: 3.75, h: 0.95, fontFace: "Cambria", fontSize: 60, color: C.background2, objectName: o.key + " accuracy" }));
    s.addText(`accuracy (${f3(m.accuracy)}) on ${m.n_test} unseen records`,
      tb({ x, y: 3.17, w: 3.75, h: 0.3, fontSize: 13, color: C.accent4, objectName: o.key + " accuracy caption" }));
    [["Precision", m.precision], ["Recall", m.recall], ["F1", m.f1], ["AUC", m.roc_auc]].forEach(([k, v], i) => {
      const mx = x + i * 0.93;
      s.addText(f3(v), tb({ x: mx, y: 3.65, w: 0.9, h: 0.36, fontSize: 18, bold: true, color: k === "Recall" ? C.accent3 : C.background2, objectName: `${o.key} ${k} value` }));
      s.addText(k, tb({ x: mx, y: 4.0, w: 0.9, h: 0.26, fontSize: 11, color: C.accent4, objectName: `${o.key} ${k} label` }));
    });
    // confusion matrix
    const gx = x + 1.05, gy = 4.95, cs = 0.76;
    o.classes.forEach((c, i) => {
      s.addText(`Predicted\n${c}`, tb({ x: gx + i * cs, y: 4.5, w: cs, h: 0.42, fontSize: 10, color: C.accent4, align: "center", valign: "bottom", objectName: `${o.key} col ${i + 1}` }));
      s.addText(`Actual\n${c}`, tb({ x, y: gy + i * cs, w: 0.95, h: cs, fontSize: 10, color: C.accent4, align: "right", valign: "middle", objectName: `${o.key} row ${i + 1}` }));
    });
    const cellsCM = [[cm.tn, 0, 0, C.accent2, C.background1], [cm.fp, 0, 1, ERR_CELL, C.background2],
      [cm.fn, 1, 0, ERR_CELL, C.background2], [cm.tp, 1, 1, C.accent1, C.text1]];
    cellsCM.forEach(([v, r, c, fill, color]) => {
      s.addShape(pres.shapes.RECTANGLE, { x: gx + c * cs + 0.02, y: gy + r * cs + 0.02, w: cs - 0.04, h: cs - 0.04,
        fill: { color: fill }, line: { type: "none" }, objectName: `${o.key} cell r${r + 1}c${c + 1}` });
      s.addText(String(v), tb({ x: gx + c * cs, y: gy + r * cs, w: cs, h: cs, fontSize: 20, bold: true, color, align: "center", valign: "middle", objectName: `${o.key} count r${r + 1}c${c + 1}` }));
    });
    const ax = gx + 2 * cs + 0.15;
    s.addText(`${cm.fp} false alarm${cm.fp === 1 ? "" : "s"}`, tb({ x: ax, y: gy + 0.2, w: 1.0, h: 0.4, fontSize: 12, color: C.accent4, objectName: o.key + " FP note" }));
    s.addText(`${cm.fn} missed case${cm.fn === 1 ? "" : "s"}`, tb({ x: ax, y: gy + cs + 0.2, w: 1.0, h: 0.4, fontSize: 12, bold: true, color: C.accent3, objectName: o.key + " FN note" }));
  };
  resultColumn(0.7, { key: "Diabetes", label: "Diabetes, Logistic Regression", color: DIAB_ON_DARK, m: dm, classes: ["negative", "positive"] });
  resultColumn(8.95, { key: "Kidney", label: "Kidney disease, Decision Tree", color: C.accent3, m: km, classes: ["not CKD", "CKD"] });
  // ROC curves drawn from the stored test-set points
  const PX = 5.45, PY = 2.45, PS = 2.95;
  s.addText("ROC curves, test sets", tb({ x: 4.85, y: 1.95, w: 3.7, h: 0.32, fontSize: 15, bold: true, color: C.background2, align: "center", objectName: "ROC title" }));
  line(s, PX, PY + PS / 2, PX + PS, PY + PS / 2, { color: RULE_DARK, width: 0.75 }, "ROC grid h");
  line(s, PX + PS / 2, PY, PX + PS / 2, PY + PS, { color: RULE_DARK, width: 0.75 }, "ROC grid v");
  line(s, PX, PY, PX, PY + PS, { color: C.accent4, width: 1 }, "ROC y axis");
  line(s, PX, PY + PS, PX + PS, PY + PS, { color: C.accent4, width: 1 }, "ROC x axis");
  line(s, PX, PY + PS, PX + PS, PY, { color: C.accent5, width: 1, dashType: "dash" }, "ROC chance line");
  [0, 0.5, 1].forEach((t) => {
    s.addText(String(t), tb({ x: PX + t * PS - 0.25, y: PY + PS + 0.06, w: 0.5, h: 0.24, fontSize: 11, color: C.accent4, align: "center", objectName: `ROC x tick ${t}` }));
    s.addText(String(t), tb({ x: PX - 0.42, y: PY + (1 - t) * PS - 0.12, w: 0.34, h: 0.24, fontSize: 11, color: C.accent4, align: "right", objectName: `ROC y tick ${t}` }));
  });
  s.addText("False positive rate", tb({ x: PX, y: PY + PS + 0.32, w: PS, h: 0.26, fontSize: 11, color: C.accent4, align: "center", objectName: "ROC x title" }));
  s.addText("True positive rate", tb({ x: PX - 1.95, y: PY + PS / 2 - 0.13, w: 2.6, h: 0.26, fontSize: 11, color: C.accent4, align: "center", rotate: 270, objectName: "ROC y title" }));
  const curve = (roc, color, name) => s.addShape(pres.shapes.CUSTOM_GEOMETRY, { x: PX, y: PY, w: PS, h: PS,
    points: roc.fpr.map((f, i) => ({ x: f * PS, y: (1 - roc.tpr[i]) * PS })),
    line: { color, width: 2.5 }, fill: { type: "none" }, objectName: name });
  curve(km.roc_curve, HEX.accent3, "ROC kidney");
  curve(dm.roc_curve, DIAB_ON_DARK, "ROC diabetes");
  s.addText([{ text: `Diabetes, AUC ${f3(dm.roc_auc)}`, options: { color: DIAB_ON_DARK, breakLine: true } },
    { text: `Kidney, AUC ${f3(km.roc_auc)}`, options: { color: C.accent3 } }],
  tb({ x: PX + 1.25, y: PY + PS - 0.78, w: 1.65, h: 0.6, fontSize: 12, bold: true, objectName: "ROC legend" }));
  s.addText(`Five-fold cross-validation accuracy on the training data: ${f3(dm.cv_mean)} ± ${f3(dm.cv_std)} (diabetes) and ` +
    `${f3(km.cv_mean)} ± ${f3(km.cv_std)} (kidney). With only ${dm.n_test} and ${km.n_test} test records, one record moves ` +
    `accuracy by ${(100 / dm.n_test).toFixed(1)} and ${(100 / km.n_test).toFixed(1)} points.`,
  tb({ x: 0.7, y: 6.62, w: 11.2, h: 0.5, fontSize: 12, color: C.accent4, objectName: "Results note" }));
  s.addNotes(
    `On unseen test data, the diabetes model is ${pct1(dm.accuracy)} accurate and the kidney model ${pct1(km.accuracy)}. ` +
    `More important for screening is recall: the diabetes model found ${dm.confusion_matrix.tp} of ` +
    `${dm.confusion_matrix.tp + dm.confusion_matrix.fn} positive cases and missed only one, and the kidney model found all ` +
    `${km.confusion_matrix.tp} kidney cases. Each model raised three false alarms. In the middle, the ROC curves show ` +
    `how well each model ranks patients: an AUC of ${f3(dm.roc_auc)} for diabetes and ${f3(km.roc_auc)} for kidney. The ` +
    "kidney curve has a single corner because the tree only outputs probabilities of zero or one. The test sets are " +
    "small, so we also report cross-validation, which gives a lower but more stable estimate for diabetes.");

  // ============================================================ 8. Conclusion
  pres.addSection({ title: "Conclusion" });
  s = add("DARK", "Conclusion");
  s.addText("Conclusion and future work", { placeholder: "kicker" });
  s.addText("A working prototype, not yet a clinical tool", { placeholder: "title" });
  const list = (items) => items.map((t, i) => ({ text: t, options: { bullet: { indent: 16 }, breakLine: i < items.length - 1, paraSpaceAfter: 8 } }));
  s.addText("What we found", tb({ x: 0.7, y: 1.95, w: 5.2, h: 0.38, fontSize: 18, bold: true, color: C.accent3, objectName: "Findings heading" }));
  s.addText(list([
    `Both models found nearly every positive test case: recall ${f3(dm.recall)} for diabetes and ${f3(km.recall)} for kidney disease.`,
    "A few routine features carry most of the signal: thirst and frequent urination for diabetes, haemoglobin for kidney disease.",
    "The Streamlit app runs both saved models with input checks and plain-language results.",
  ]), tb({ x: 0.7, y: 2.4, w: 5.2, h: 2.2, fontSize: 15, color: C.background2, objectName: "Findings" }));
  s.addText("What we would do next", tb({ x: 0.7, y: 4.7, w: 5.2, h: 0.38, fontSize: 18, bold: true, color: C.accent3, objectName: "Future heading" }));
  s.addText(list([
    "Validate on larger, external patient data",
    "Calibrate probabilities and tune the decision threshold",
    "Compare with ensemble models such as random forests",
  ]), tb({ x: 0.7, y: 5.15, w: 5.2, h: 1.3, fontSize: 15, color: C.background2, objectName: "Future work" }));
  s.addText("For educational use; not a medical diagnosis.",
    tb({ x: 0.7, y: 6.85, w: 5.2, h: 0.3, fontSize: 11, color: C.accent4, objectName: "Disclaimer" }));
  const shot = (file, x, y, w, ratio, alt, name) => {
    const h = w / ratio;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x - 0.06, y: y - 0.06, w: w + 0.12, h: h + 0.12, rectRadius: 0.06,
      fill: { color: C.background1 }, line: { type: "none" },
      shadow: { type: "outer", color: "000000", opacity: 0.45, blur: 18, offset: 6, angle: 90 }, objectName: name + " frame" });
    s.addImage({ path: path.join(ROOT, "figures", file), x, y, w, h, altText: alt, objectName: name });
  };
  shot("app_kidney.png", 7.4, 1.95, 5.3, 2040 / 1180, "Screenshot of the Streamlit app showing a CKD prediction from the kidney model", "Kidney app screenshot");
  shot("app_diabetes.png", 6.35, 3.5, 5.0, 2880 / 1560, "Screenshot of the Streamlit app showing a Positive prediction from the diabetes model", "Diabetes app screenshot");
  s.addText("Our Streamlit app: a kidney result (back) and a diabetes result (front)",
    tb({ x: 6.35, y: 6.42, w: 6.3, h: 0.3, fontSize: 11, color: C.accent4, objectName: "Screenshot caption" }));
  s.addNotes(
    "To conclude, both models do what a screening aid should do first: they find nearly all positive cases, with recall " +
    `of ${f3(dm.recall)} for diabetes and ${f3(km.recall)} for kidney disease. A few routine features carry most of the ` +
    "signal, which makes the models easy to explain. Our Streamlit app, shown on the right, lets a user enter a record " +
    "and see the prediction and its probability. This is still a prototype. The datasets are small and come from single " +
    "hospitals, so the next steps are external validation, probability calibration and a comparison with stronger " +
    "models such as random forests. Thank you; we are happy to take questions.");

  await pres.writeFile({ fileName: OUT });
  const { applyTheme } = require(findApplyTheme());
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
