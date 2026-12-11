// Builds Presentation.pptx (8 editable 16:9 slides) from metrics.json and the figures folder.
// Usage (from this folder):  npm install && node build_presentation.js
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const md = require("react-icons/md");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.join(ROOT, "Presentation.pptx");
const M = JSON.parse(fs.readFileSync(path.join(ROOT, "metrics.json"), "utf8"));
const D = M.diabetes, K = M.kidney;
const dm = D.metrics, km = K.metrics;

const THEME = {
  name: "Clinical Navy",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "14263F", lt1: "FFFFFF", dk2: "1F3A5F", lt2: "F3F6F9",
    accent1: "159A9C", accent2: "2E5C9A", accent3: "0E7C7E", accent4: "A2402E",
    accent5: "C9D3DF", accent6: "5B6B80", hlink: "0E7C7E", folHlink: "2E5C9A",
  },
};
const HEX = THEME.colors;
const LIGHT_TEAL = "7FD6D3";   // readable teal on navy

const f3 = (v) => v.toFixed(3);
const pct = (v, d = 1) => (v * 100).toFixed(d) + "%";
const LABELS = {
  polydipsia_Yes: "Polydipsia", polyuria_Yes: "Polyuria", gender_Male: "Gender: male",
  genital_thrush_Yes: "Genital thrush", partial_paresis_Yes: "Partial paresis",
  irritability_Yes: "Irritability", itching_Yes: "Itching", sudden_weight_loss_Yes: "Sudden weight loss",
  hemo: "Haemoglobin", sg: "Specific gravity", rbcc: "Red blood cell count", htn_yes: "Hypertension",
  bp: "Blood pressure", bgr: "Blood glucose", bu: "Blood urea",
};
const label = (f) => LABELS[f] || f;

async function icon(Comp, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

function findApplyTheme() {
  const candidates = [process.env.PPTX_SKILL_DIR && path.join(process.env.PPTX_SKILL_DIR, "scripts/apply_theme.js")];
  const synced = "/root/.claude/skills/synced";
  if (fs.existsSync(synced)) {
    for (const d of fs.readdirSync(synced)) candidates.push(path.join(synced, d, "pptx/scripts/apply_theme.js"));
  }
  return candidates.find((p) => p && fs.existsSync(p));
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
  pres.title = "Predicting diabetes and chronic kidney disease with machine learning";
  pres.subject = "University machine learning project";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;
  const W = 13.333;

  // ---------------------------------------------------------------- layouts
  pres.defineSlideMaster({
    title: "TITLE_DARK",
    background: { color: HEX.dk1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 1.2, w: 6.4, h: 2.35, fontSize: 38,
        bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "Title" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 3.75, w: 6.2, h: 1.0, fontSize: 17,
        color: C.accent5, valign: "top", align: "left", margin: 0 }, text: "Subtitle" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENT",
    background: { color: HEX.lt1 },
    margin: [0.4, 0.6, 0.6, 0.6],
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.38, w: 12.1, h: 0.85, fontSize: 34,
        bold: true, color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "Title" } },
      { text: { text: "Diabetes and CKD prediction", options: { x: 0.6, y: 6.98, w: 6, h: 0.3, fontSize: 10,
        color: C.accent6, margin: 0 } } },
    ],
    slideNumber: { x: 12.2, y: 6.98, w: 0.5, h: 0.3, fontSize: 10, color: HEX.accent6, align: "right" },
  });
  pres.defineSlideMaster({
    title: "CONTENT_DARK",
    background: { color: HEX.dk1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.38, w: 12.1, h: 0.85, fontSize: 34,
        bold: true, color: C.background1, valign: "middle", align: "left", margin: 0 }, text: "Title" } },
      { text: { text: "Diabetes and CKD prediction", options: { x: 0.6, y: 6.98, w: 6, h: 0.3, fontSize: 10,
        color: C.accent5, margin: 0 } } },
    ],
    slideNumber: { x: 12.2, y: 6.98, w: 0.5, h: 0.3, fontSize: 10, color: HEX.accent5, align: "right" },
  });

  const chartText = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt",
    titleFontFace: "+mn-lt", legendFontFace: "+mn-lt" };
  const tb = (o) => Object.assign({ isTextBox: true, margin: 0, color: C.text1, valign: "top" }, o);

  // ============================================================ 1. Title
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Introduction" });
  s.addText("Predicting diabetes and chronic kidney disease with machine learning", { placeholder: "title" });
  s.addText("Logistic Regression for diabetes, a Decision Tree for chronic kidney disease, and a Streamlit app that serves both models",
    { placeholder: "body" });
  s.addText("Team members", tb({ x: 0.7, y: 5.15, w: 6.2, h: 0.3, fontSize: 13, bold: true, color: LIGHT_TEAL, objectName: "Team label" }));
  s.addText("[Student name 1]     [Student name 2]     [Student name 3]",
    tb({ x: 0.7, y: 5.5, w: 6.2, h: 0.4, fontSize: 16, color: C.background1, objectName: "Team names (edit)" }));
  s.addText("[Course name and code]   ·   Supervisor: [name]   ·   [Date]",
    tb({ x: 0.7, y: 6.0, w: 6.2, h: 0.35, fontSize: 13, color: C.accent5, objectName: "Course details (edit)" }));
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.55, y: 1.55, w: 5.25, h: 3.0, rectRadius: 0.08,
    fill: { color: C.background1 }, line: { type: "none" }, objectName: "Screenshot frame" });
  s.addImage({ path: path.join(ROOT, "figures/app_diabetes.png"), x: 7.65, y: 1.65, w: 5.05, h: 2.736,
    altText: "Screenshot of the Streamlit app showing a Positive prediction from the diabetes model", objectName: "App screenshot" });
  s.addText("The Streamlit app returning a diabetes prediction", tb({ x: 7.55, y: 4.7, w: 5.25, h: 0.3,
    fontSize: 11, color: C.accent5, objectName: "Screenshot caption" }));
  s.addNotes(
    "Good morning. Our project builds two machine learning models for early disease prediction: a Logistic Regression " +
    "model for diabetes and a Decision Tree for chronic kidney disease. Both models are trained on public UCI datasets " +
    "and can be used through a Streamlit web app, shown on the right. We will cover the problem, our data, the " +
    "preprocessing, the two algorithms, the results and what we would do next.");

  // ============================================================ 2. Problem definition
  pres.addSection({ title: "Problem" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem" });
  s.addText("Problem definition", { placeholder: "title" });
  s.addText("Diabetes and chronic kidney disease (CKD) can develop for years with mild or no symptoms. When they are " +
    "found late, treatment is harder and complications are more likely.",
    tb({ x: 0.6, y: 1.6, w: 5.4, h: 1.4, fontSize: 17, objectName: "Context" }));
  s.addText("The task", tb({ x: 0.6, y: 3.25, w: 5.4, h: 0.4, fontSize: 20, bold: true, fontFace: THEME.headFontFace }));
  s.addText([
    { text: "Two separate binary classification problems, one for each disease.", options: { bullet: true, breakLine: true } },
    { text: "Inputs are routine symptoms, examination findings and laboratory values.", options: { bullet: true, breakLine: true } },
    { text: "Each model predicts the positive or negative class for records it has not seen.", options: { bullet: true } },
  ], tb({ x: 0.6, y: 3.75, w: 5.4, h: 2.4, fontSize: 16, paraSpaceAfter: 10, objectName: "Task bullets" }));

  const flow = (y, name, inputText, model, output, color) => {
    s.addText(name, tb({ x: 6.6, y, w: 6.1, h: 0.35, fontSize: 16, bold: true, color }));
    const by = y + 0.45, bh = 1.45;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.6, y: by, w: 2.45, h: bh, rectRadius: 0.1,
      fill: { color: C.background2 }, line: { color: HEX.accent5, width: 0.75 } });
    s.addText(inputText, tb({ x: 6.75, y: by, w: 2.15, h: bh, fontSize: 14, valign: "middle" }));
    s.addShape(pres.shapes.RIGHT_ARROW, { x: 9.12, y: by + bh / 2 - 0.14, w: 0.3, h: 0.28, fill: { color: C.accent6 }, line: { type: "none" } });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 9.5, y: by, w: 1.75, h: bh, rectRadius: 0.1,
      fill: { color: C.text1 }, line: { type: "none" } });
    s.addText(model, tb({ x: 9.6, y: by, w: 1.55, h: bh, fontSize: 15, bold: true, color: C.background1, align: "center", valign: "middle" }));
    s.addShape(pres.shapes.RIGHT_ARROW, { x: 11.32, y: by + bh / 2 - 0.14, w: 0.3, h: 0.28, fill: { color: C.accent6 }, line: { type: "none" } });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 11.7, y: by, w: 1.03, h: bh, rectRadius: 0.1,
      fill: { color: C.background1 }, line: { color, width: 1.5 } });
    s.addText(output, tb({ x: 11.72, y: by, w: 0.99, h: bh, fontSize: 14, bold: true, color, align: "center", valign: "middle" }));
  };
  flow(1.55, "Diabetes", "Age, gender and 14 yes/no symptoms", "Logistic Regression", "Positive or Negative", C.accent2);
  flow(3.75, "Chronic kidney disease", "Age, blood pressure, 7 urine tests, 9 blood tests, 6 history items",
    "Decision Tree", "CKD or Not CKD", C.accent3);
  s.addText("Data: UCI Machine Learning Repository, datasets 529 and 336", tb({ x: 6.6, y: 6.05, w: 6.1, h: 0.3,
    fontSize: 11, color: C.accent6 }));
  s.addNotes(
    "Both diseases are common and often silent in the early stages. We treat each one as a separate binary " +
    "classification problem. For diabetes the inputs are age, gender and fourteen yes or no symptoms, and the output is " +
    "Positive or Negative. For kidney disease the inputs are 24 clinical measurements, and the output is CKD or not CKD. " +
    "What matters is how well each model does on records it did not see during training.");

  // ============================================================ 3. Objectives
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem" });
  s.addText("Objectives", { placeholder: "title" });
  const objectives = [
    [md.MdStorage, "Prepare the data reproducibly", "Clean labels and missing values, remove duplicate records and fix the split seed so every run gives the same result."],
    [md.MdAccountTree, "Train one model per disease", "Logistic Regression for diabetes and a Decision Tree for chronic kidney disease, as assigned."],
    [md.MdInsights, "Evaluate on held-out data", "Report accuracy, precision, recall, F1-score, ROC AUC and the confusion matrix on a 20% test split."],
    [md.MdDashboard, "Build a simple interface", "A Streamlit app where a user enters values and sees each model's positive or negative output."],
  ];
  for (let i = 0; i < 4; i++) {
    const [Ic, head, body] = objectives[i];
    const x = i % 2 === 0 ? 0.6 : 6.85, y = i < 2 ? 1.75 : 4.3;
    s.addShape(pres.shapes.OVAL, { x, y, w: 0.8, h: 0.8, fill: { color: i % 2 === 0 ? C.accent2 : C.accent3 }, line: { type: "none" },
      objectName: `Objective ${i + 1} circle` });
    s.addImage({ data: await icon(Ic, "FFFFFF"), x: x + 0.18, y: y + 0.18, w: 0.44, h: 0.44, objectName: `Objective ${i + 1} icon` });
    s.addText(head, tb({ x: x + 1.05, y: y - 0.02, w: 4.75, h: 0.45, fontSize: 20, bold: true, fontFace: THEME.headFontFace }));
    s.addText(body, tb({ x: x + 1.05, y: y + 0.5, w: 4.75, h: 1.3, fontSize: 16, color: C.text2 }));
  }
  s.addNotes(
    "We set four objectives. First, prepare both datasets in a way that anyone can reproduce. Second, train the " +
    "assigned model for each disease. Third, evaluate each model honestly on a test set it never saw. Fourth, wrap the " +
    "saved models in a small web interface so that a user can try them.");

  // ============================================================ 4. Datasets
  pres.addSection({ title: "Data and method" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Data and method" });
  s.addText("Datasets", { placeholder: "title" });
  const dsCol = (x, name, sub, color, stats) => {
    s.addText(name, tb({ x, y: 1.55, w: 3.8, h: 0.4, fontSize: 20, bold: true, fontFace: THEME.headFontFace, color }));
    s.addText(sub, tb({ x, y: 1.97, w: 3.8, h: 0.3, fontSize: 12, color: C.accent6 }));
    stats.forEach(([num, text], i) => {
      const y = 2.55 + i * 1.3;
      s.addText(num, tb({ x, y, w: 1.45, h: 1.05, fontSize: 34, bold: true, fontFace: THEME.headFontFace, color, valign: "middle" }));
      s.addText(text, tb({ x: x + 1.5, y, w: 2.3, h: 1.05, fontSize: 14, valign: "middle", color: C.text2 }));
    });
  };
  const kMissPct = K.dataset.missing_values / (K.dataset.raw_rows * K.dataset.n_features);
  const rbcPct = K.dataset.missing_by_feature.rbc / K.dataset.raw_rows;
  dsCol(0.6, "Diabetes", "Early Stage Diabetes Risk Prediction (id 529)", C.accent2, [
    [String(D.dataset.rows_after_dedup), `unique records used (${D.dataset.raw_rows} in the file, ${D.dataset.duplicate_rows} exact duplicates)`],
    [String(D.dataset.n_features), "inputs: age, gender and 14 yes/no symptoms"],
    [String(D.dataset.missing_values), "missing values"],
  ]);
  dsCol(4.65, "Chronic kidney disease", "Chronic Kidney Disease (id 336)", C.accent3, [
    [String(K.dataset.rows_after_dedup), "records, no duplicates"],
    [String(K.dataset.n_features), "inputs: 14 numeric and 10 categorical"],
    [K.dataset.missing_values.toLocaleString("en-US"), `missing values (${pct(kMissPct)} of cells; ${pct(rbcPct, 0)} for red blood cells)`],
  ]);
  const dPos = D.dataset.class_counts_clean.Positive, dNeg = D.dataset.class_counts_clean.Negative;
  const kPos = K.dataset.class_counts_raw.ckd, kNeg = K.dataset.class_counts_raw.notckd;
  s.addChart(pres.charts.BAR, [
    { name: "Positive / CKD", labels: ["Diabetes", "Kidney"], values: [dPos, kPos] },
    { name: "Negative / Not CKD", labels: ["Diabetes", "Kidney"], values: [dNeg, kNeg] },
  ], Object.assign({
    x: 8.85, y: 1.5, w: 3.9, h: 4.4, barDir: "col", barGrouping: "stacked", barGapWidthPct: 70,
    chartColors: [HEX.accent2, HEX.accent6], showValue: true, dataLabelPosition: "ctr", dataLabelFontSize: 12,
    dataLabelColor: "FFFFFF", showLegend: true, legendPos: "b", legendFontSize: 12, legendColor: HEX.dk1,
    showTitle: true, title: "Class balance of records used", titleFontSize: 14, titleColor: HEX.dk1,
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 13, valAxisHidden: true,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, objectName: "Class balance chart",
  }, chartText));
  s.addText(`Diabetes ${pct(dPos / (dPos + dNeg), 0)} positive; kidney ${pct(kPos / (kPos + kNeg), 1)} CKD.`,
    tb({ x: 8.85, y: 5.95, w: 3.9, h: 0.3, fontSize: 11, color: C.accent6, align: "center" }));
  s.addText("Source: UCI Machine Learning Repository (CC BY 4.0). Counts computed by train_models.py.",
    tb({ x: 0.6, y: 6.45, w: 8, h: 0.3, fontSize: 11, color: C.accent6 }));
  s.addNotes(
    `The diabetes file has ${D.dataset.raw_rows} rows, but ${D.dataset.duplicate_rows} are exact copies, so only ` +
    `${D.dataset.rows_after_dedup} unique records remain. It has no missing values. The kidney file has 400 records ` +
    `and 24 inputs, but ${K.dataset.missing_values} values are missing, about one cell in ten. Both datasets have more ` +
    "positive than negative cases, which is why we use a stratified split and report recall and precision as well as accuracy.");

  // ============================================================ 5. Preprocessing
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Data and method" });
  s.addText("Data preprocessing", { placeholder: "title" });
  const steps = [
    ["Clean values", "Trim text, turn '?' into missing, fix labels such as 'ckd\\t'."],
    ["Remove duplicates", `${D.dataset.duplicate_rows} repeated diabetes rows dropped; kidney had none.`],
    ["Split 80 / 20", `Stratified, random_state = 11: ${dm.n_train}/${dm.n_test} and ${km.n_train}/${km.n_test} records.`],
    ["Fit the pipeline", "Imputation, one-hot encoding and age scaling, learned from training data only."],
    ["Save and reuse", "The whole pipeline is saved with joblib and loaded by the app."],
  ];
  const stepW = 2.3, gap = 0.15;
  s.addShape(pres.shapes.LINE, { x: 0.6 + 0.3, y: 1.92, w: 4 * (stepW + gap), h: 0, line: { color: HEX.accent5, width: 1.5 },
    objectName: "Process line" });
  steps.forEach(([head, body], i) => {
    const x = 0.6 + i * (stepW + gap);
    s.addShape(pres.shapes.OVAL, { x, y: 1.62, w: 0.6, h: 0.6, fill: { color: i === 3 ? C.accent3 : C.text1 }, line: { color: C.background1, width: 2 } });
    s.addText(String(i + 1), tb({ x, y: 1.62, w: 0.6, h: 0.6, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle" }));
    s.addText(head, tb({ x, y: 2.4, w: stepW, h: 0.4, fontSize: 17, bold: true }));
    s.addText(body, tb({ x, y: 2.85, w: stepW - 0.1, h: 1.45, fontSize: 14, color: C.text2 }));
  });
  // two pipeline summaries
  const pipe = (x, title, color, lines) => {
    s.addText(title, tb({ x, y: 4.45, w: 3.0, h: 0.35, fontSize: 15, bold: true, color }));
    s.addText(lines.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < lines.length - 1 } })),
      tb({ x, y: 4.85, w: 3.0, h: 1.5, fontSize: 14, color: C.text2, paraSpaceAfter: 4 }));
  };
  pipe(0.6, "Diabetes pipeline", C.accent2, ["Age: median imputation, standard scaling", "15 categories: most frequent, one-hot"]);
  pipe(3.75, "Kidney pipeline", C.accent3, ["14 numeric: median imputation", "10 categorical: most frequent, one-hot"]);
  const nb = K.notebook_protocol;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.0, y: 4.4, w: 5.73, h: 2.05, rectRadius: 0.1,
    fill: { color: C.background2 }, line: { type: "none" }, objectName: "Method change box" });
  s.addText("Change from the notebook", tb({ x: 7.25, y: 4.55, w: 5.3, h: 0.35, fontSize: 16, bold: true }));
  s.addText(`The notebook filled missing kidney values using all 400 rows before splitting, so test rows influenced ` +
    `the training data. The pipeline now learns these values from the training split only. On this split the ` +
    `result did not change: accuracy ${nb.accuracy.toFixed(4)} under both procedures.`,
    tb({ x: 7.25, y: 4.95, w: 5.3, h: 1.4, fontSize: 14, color: C.text2 }));
  s.addNotes(
    "Preprocessing follows the original notebook. We trim text and convert markers such as question marks into missing " +
    "values, which also fixes a few kidney labels that had a tab character. We remove duplicate diabetes rows before " +
    "splitting so the same record cannot appear in both sets. All imputation, encoding and scaling sit inside a scikit-learn " +
    "pipeline that is fitted on the training data only. That is the one change from the notebook, and on this split it " +
    "did not change the kidney results.");

  // ============================================================ 6. Algorithms
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Data and method" });
  s.addText("Machine learning algorithms", { placeholder: "title" });
  const algoCol = (x, name, color, colorHex, desc, settings, items, chartTitle, fmt) => {
    s.addText(name, tb({ x, y: 1.5, w: 5.85, h: 0.45, fontSize: 22, bold: true, fontFace: THEME.headFontFace, color }));
    s.addText(desc, tb({ x, y: 2.0, w: 5.85, h: 0.85, fontSize: 15, color: C.text2 }));
    s.addText(settings, tb({ x, y: 2.9, w: 5.85, h: 0.35, fontSize: 13, color: C.accent6 }));
    s.addChart(pres.charts.BAR, [{ name: chartTitle, labels: items.map((d) => label(d.feature)), values: items.map((d) => +d.value.toFixed(3)) }],
      Object.assign({ x, y: 3.35, w: 5.85, h: 3.3, barDir: "bar", chartColors: [colorHex], barGapWidthPct: 45,
        showValue: true, dataLabelFormatCode: fmt, dataLabelFontSize: 11, dataLabelColor: HEX.dk1, dataLabelPosition: "outEnd",
        catAxisOrientation: "maxMin", catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 12, catAxisLabelPos: "low",
        valAxisHidden: true, valGridLine: { style: "none" },
        catGridLine: { style: "none" }, showLegend: false, showTitle: true, title: chartTitle, titleFontSize: 13,
        titleColor: HEX.dk1, objectName: chartTitle }, chartText));
  };
  algoCol(0.6, "Logistic Regression · diabetes", C.accent2, HEX.accent2,
    "Combines the inputs in a weighted sum and converts it to a probability of the Positive class. A probability of 0.5 or more gives Positive.",
    "max_iter = 1000, default L2 penalty (C = 1.0), age standardised",
    D.importance.items.slice(0, 6), "Largest coefficients (log-odds)", "0.00");
  algoCol(6.88, "Decision Tree · kidney disease", C.accent3, HEX.accent1,
    "Asks a sequence of yes/no questions about the inputs. Each split is chosen to make the groups as pure as possible (Gini impurity).",
    `criterion = gini, max_depth = 5 (fitted depth ${K.model.tree_depth}, ${K.model.n_leaves} leaves), random_state = 11`,
    K.importance.items.slice(0, 5), "Feature importance (Gini)", "0.00");
  s.addNotes(
    "Logistic Regression learns one weight per input. Positive weights push towards diabetes. Excessive thirst and " +
    "frequent urination have the largest positive weights, which agrees with the classic symptoms. The Decision Tree " +
    `splits the kidney data with yes or no questions. We limited it to depth five; it used only depth ${K.model.tree_depth} ` +
    "and eight leaves. Haemoglobin carries about seventy percent of the tree's importance, followed by urine specific gravity.");

  // ============================================================ 7. Results
  pres.addSection({ title: "Results" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
  s.addText("Results and comparison", { placeholder: "title" });
  const mk = ["accuracy", "precision", "recall", "f1", "roc_auc"];
  const ml = ["Accuracy", "Precision", "Recall", "F1-score", "ROC AUC"];
  s.addChart(pres.charts.BAR, [
    { name: "Diabetes · Logistic Regression", labels: ml, values: mk.map((k) => +dm[k].toFixed(3)) },
    { name: "Kidney · Decision Tree", labels: ml, values: mk.map((k) => +km[k].toFixed(3)) },
  ], Object.assign({
    x: 0.6, y: 1.45, w: 7.75, h: 4.75, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60, barOverlapPct: -8,
    chartColors: [HEX.accent2, HEX.accent1], showValue: true, dataLabelFormatCode: "0.000", dataLabelFontSize: 10,
    dataLabelColor: HEX.dk1, dataLabelPosition: "outEnd", valAxisMinVal: 0.8, valAxisMaxVal: 1.0, valAxisMajorUnit: 0.05,
    valAxisLabelFormatCode: "0.00", valAxisLabelColor: HEX.accent6, valAxisLabelFontSize: 11, catAxisLabelColor: HEX.dk1,
    catAxisLabelFontSize: 13, valGridLine: { color: "E3E8EF", size: 0.5 }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "t", legendFontSize: 12, legendColor: HEX.dk1, objectName: "Metric comparison chart",
  }, chartText));
  s.addText("Each model is scored on its own 20% test split. The y-axis starts at 0.80.",
    tb({ x: 0.6, y: 6.25, w: 7.75, h: 0.3, fontSize: 11, color: C.accent6 }));
  const cmBlock = (y, name, color, m, posName) => {
    const cm = m.confusion_matrix;
    s.addShape(pres.shapes.RECTANGLE, { x: 8.85, y: y + 0.08, w: 0.2, h: 0.2, fill: { color }, line: { type: "none" } });
    s.addText(name, tb({ x: 9.15, y, w: 3.6, h: 0.35, fontSize: 15, bold: true }));
    s.addText(`${cm.tp + cm.tn} / ${m.n_test}`, tb({ x: 8.85, y: y + 0.42, w: 3.9, h: 0.65, fontSize: 32, bold: true,
      fontFace: THEME.headFontFace, color }));
    s.addText(`correct test predictions. Found ${cm.tp} of ${cm.tp + cm.fn} ${posName}; ${cm.fp} false alarms among ${cm.tn + cm.fp} negatives.`,
      tb({ x: 8.85, y: y + 1.1, w: 3.9, h: 0.75, fontSize: 14, color: C.text2 }));
  };
  cmBlock(1.5, "Diabetes", C.accent2, dm, "positive cases");
  cmBlock(3.4, "Kidney disease", C.accent3, km, "CKD cases");
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.85, y: 5.3, w: 3.88, h: 1.25, rectRadius: 0.1,
    fill: { color: C.background2 }, line: { type: "none" } });
  s.addText("The datasets differ, so these bars describe each model on its own task. They do not show that one algorithm is better.",
    tb({ x: 9.0, y: 5.3, w: 3.6, h: 1.25, fontSize: 13, valign: "middle", color: C.text1 }));
  s.addNotes(
    `On the diabetes test set of ${dm.n_test} records, Logistic Regression scored ${f3(dm.accuracy)} accuracy and ` +
    `${f3(dm.recall)} recall: it missed one positive case and gave three false alarms. Its ROC AUC was ${f3(dm.roc_auc)}. ` +
    `On the kidney test set of ${km.n_test} records, the tree scored ${f3(km.accuracy)} accuracy and found every CKD case, ` +
    `but flagged three healthy people. Its AUC is lower, ${f3(km.roc_auc)}, because a small tree gives only a few distinct ` +
    "probabilities. The bars sit side by side, but the datasets are different, so this is not a contest between algorithms. " +
    "The test sets are small, so one record moves accuracy by one to two points.");

  // ============================================================ 8. Conclusion
  s = pres.addSlide({ masterName: "CONTENT_DARK", sectionTitle: "Results" });
  s.addText("Conclusion and future work", { placeholder: "title" });
  const findings = [
    [f3(dm.accuracy), `Diabetes accuracy with Logistic Regression; recall ${f3(dm.recall)} on ${dm.n_test} test records, matching the notebook.`],
    [f3(km.accuracy), `CKD accuracy with the Decision Tree; all ${km.confusion_matrix.tp} CKD cases found among ${km.n_test} test records.`],
    ["2", "saved pipelines served by one Streamlit app that shows each model's positive or negative output."],
  ];
  findings.forEach(([num, text], i) => {
    const y = 1.6 + i * 1.45;
    s.addText(num, tb({ x: 0.6, y, w: 1.75, h: 1.15, fontSize: 34, bold: true, fontFace: THEME.headFontFace, color: LIGHT_TEAL, valign: "middle" }));
    s.addText(text, tb({ x: 2.45, y, w: 4.0, h: 1.15, fontSize: 15, color: C.background1, valign: "middle" }));
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.0, y: 1.55, w: 5.73, h: 4.55, rectRadius: 0.12,
    fill: { color: C.text2 }, line: { type: "none" }, objectName: "Future work panel" });
  s.addText("Future work", tb({ x: 7.35, y: 1.8, w: 5.1, h: 0.45, fontSize: 20, bold: true, fontFace: THEME.headFontFace, color: C.background1 }));
  s.addText([
    { text: "Test both models on larger, external datasets before any clinical use.", options: { bullet: true, breakLine: true } },
    { text: "Use repeated cross-validation and confidence intervals instead of one split.", options: { bullet: true, breakLine: true } },
    { text: "Tune hyperparameters and compare several algorithms on the same dataset.", options: { bullet: true, breakLine: true } },
    { text: "Show which inputs drove each individual prediction.", options: { bullet: true } },
  ], tb({ x: 7.35, y: 2.4, w: 5.1, h: 3.5, fontSize: 16, color: C.background1, paraSpaceAfter: 12 }));
  s.addText("For educational use; not a medical diagnosis.", tb({ x: 0.6, y: 6.3, w: 6, h: 0.35, fontSize: 13, color: C.accent5 }));
  s.addNotes(
    "To conclude: both models reproduce the notebook results and perform well on their test sets, and the app makes them " +
    "easy to try. The results come from small, single-source datasets, so they show that the method works, not that the " +
    "models are ready for patients. Next we would test on external data, use repeated cross-validation, tune and compare " +
    "models on the same dataset, and add per-prediction explanations. Thank you; we are happy to take questions.");

  await pres.writeFile({ fileName: OUT });
  const applyPath = findApplyTheme();
  if (applyPath) {
    const { applyTheme } = require(applyPath);
    await applyTheme(OUT, THEME);
    console.log("theme applied");
  } else {
    console.warn("apply_theme.js not found: theme colours fall back to the Office palette");
  }
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
