// Builds Report.docx (A4) from metrics.json and the figures folder.
// Usage: node build_report.js [pages.json]   (pages.json holds page numbers for the contents list)
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType, ShadingType,
  AlignmentType, HeadingLevel, BorderStyle, TabStopType, Header, Footer, PageNumber, LevelFormat,
  PageBreak, VerticalAlign, TableLayoutType, LineRuleType,
} = require("docx");

const ROOT = path.resolve(__dirname, "..");
const M = JSON.parse(fs.readFileSync(path.join(ROOT, "metrics.json"), "utf8"));
const D = M.diabetes, K = M.kidney, dm = D.metrics, km = K.metrics;
const PAGES = process.argv[2] && fs.existsSync(process.argv[2]) ? JSON.parse(fs.readFileSync(process.argv[2], "utf8")) : {};

const NAVY = "14263F", TEAL = "0E7C7E", BLUE = "2E5C9A", MUTED = "5B6B80", RULE = "C9D3DF", TINT = "F3F6F9";
const HEAD = "Cambria", BODY = "Calibri";
const CONTENT_W = 9070; // A4 width 11906 minus 2 x 1418 margins (2.5 cm)
const f3 = (v) => v.toFixed(3);
const pc = (v, d = 1) => (v * 100).toFixed(d) + "%";

// ------------------------------------------------------------------ helpers
// "**bold**" and "*italic*" markers inside strings become formatted runs.
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true, ...base }));
    else out.push(new TextRun({ text: t.slice(1, -1), italics: true, ...base }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}
const P = (text, opts = {}) => new Paragraph({ children: runs(text, opts.run || {}), ...opts.para });
const H1 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(text)] });
const H2 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(text)] });
const bullets = (items) => items.map((t) => new Paragraph({ numbering: { reference: "bullets", level: 0 }, children: runs(t),
  spacing: { after: 60 } }));
const pageBreak = () => new Paragraph({ children: [new PageBreak()] });

let figNo = 0, tabNo = 0;
function figure(file, caption, widthPx = 600) {
  const p = path.join(ROOT, "figures", file);
  const buf = fs.readFileSync(p);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20); // PNG header
  figNo += 1;
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 60, line: 240, lineRule: LineRuleType.AUTO },
      children: [new ImageRun({ type: "png", data: buf, transformation: { width: widthPx, height: Math.round(widthPx * h / w) },
        altText: { title: `Figure ${figNo}`, description: caption, name: file } })] }),
    new Paragraph({ style: "Caption", children: runs(`**Figure ${figNo}.** ${caption}`) }),
  ];
}

function cell(text, { header = false, width, shade, align = AlignmentType.LEFT, bold = false, keep = true } = {}) {
  return new TableCell({
    width: { size: width, type: WidthType.DXA },
    shading: header ? { type: ShadingType.CLEAR, color: "auto", fill: NAVY } : shade ? { type: ShadingType.CLEAR, color: "auto", fill: shade } : undefined,
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    verticalAlign: VerticalAlign.CENTER,
    children: [new Paragraph({ alignment: align, keepNext: keep, spacing: { after: 0, line: 252, lineRule: LineRuleType.AUTO },
      children: runs(String(text), { size: 19, color: header ? "FFFFFF" : NAVY, bold: header || bold, font: BODY }) })],
  });
}
function table(caption, headers, rows, widths, { numericFrom = 99 } = {}) {
  tabNo += 1;
  const total = widths.reduce((a, b) => a + b, 0);
  const border = { style: BorderStyle.SINGLE, size: 4, color: RULE };
  const t = new Table({
    width: { size: total, type: WidthType.DXA },
    columnWidths: widths,
    layout: TableLayoutType.FIXED,
    borders: { top: border, bottom: border, left: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" },
      right: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" }, insideHorizontal: border,
      insideVertical: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" } },
    rows: [
      new TableRow({ tableHeader: true, cantSplit: true, children: headers.map((h, i) =>
        cell(h, { header: true, width: widths[i], align: i >= numericFrom ? AlignmentType.RIGHT : AlignmentType.LEFT })) }),
      ...rows.map((r, ri) => new TableRow({ cantSplit: true, children: r.map((c, i) =>
        cell(c, { width: widths[i], keep: ri < rows.length - 1, shade: ri % 2 ? TINT : undefined, align: i >= numericFrom ? AlignmentType.RIGHT : AlignmentType.LEFT })) })),
    ],
  });
  return [
    new Paragraph({ style: "Caption", keepNext: true, spacing: { before: 160, after: 80 }, children: runs(`**Table ${tabNo}.** ${caption}`) }),
    t,
    new Paragraph({ spacing: { after: 60 }, children: [] }),
  ];
}

// ------------------------------------------------------------------ content
const SECTIONS = ["Summary", "1 Introduction", "2 Problem Definition", "3 Dataset Description", "4 Data Preprocessing",
  "5 Model Building", "6 Model Evaluation", "7 Results", "8 Conclusion", "References"];

const dc = dm.confusion_matrix, kc = km.confusion_matrix;
const dd = D.dataset, kd = K.dataset;
const kMissPct = kd.missing_values / (kd.raw_rows * kd.n_features);
const nb = K.notebook_protocol;
const miss = (f) => pc(kd.missing_by_feature[f] / kd.raw_rows, 1);

// --- cover
const cover = [
  new Paragraph({ spacing: { before: 1200, after: 160 }, children: runs("University machine learning project", { color: MUTED, size: 22 }) }),
  new Paragraph({ spacing: { after: 200, line: 300, lineRule: LineRuleType.AUTO }, children: [new TextRun({ text: "Predicting Diabetes and Chronic Kidney Disease with Machine Learning",
    font: HEAD, size: 52, bold: true, color: NAVY })] }),
  new Paragraph({ spacing: { after: 360 }, border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: TEAL, space: 12 } },
    children: runs("Logistic Regression for diabetes, a Decision Tree for chronic kidney disease, and a Streamlit prediction interface",
      { size: 26, color: "3B4C63" }) }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 480, line: 240, lineRule: LineRuleType.AUTO }, children: [new ImageRun({ type: "png",
    data: fs.readFileSync(path.join(ROOT, "figures/app_diabetes.png")), transformation: { width: 600, height: 325 },
    altText: { title: "App screenshot", description: "The Streamlit interface showing a diabetes prediction", name: "cover" } })] }),
  ...[["Prepared by", "[Student name 1], [Student name 2], [Student name 3]"], ["Student IDs", "[ID 1], [ID 2], [ID 3]"],
    ["Course", "[Course name and code]"], ["Supervisor", "[Supervisor name]"], ["Date", "[Submission date]"]].map(([k, v]) =>
    new Paragraph({ spacing: { after: 80 }, tabStops: [{ type: TabStopType.LEFT, position: 1900 }],
      children: [new TextRun({ text: k, bold: true, color: NAVY, size: 22 }), new TextRun({ text: "\t" + v, color: NAVY, size: 22 })] })),
  pageBreak(),
];

// --- contents + summary
const contents = [
  new Paragraph({ style: "Unnumbered", children: [new TextRun("Contents")] }),
  ...SECTIONS.map((s) => new Paragraph({
    tabStops: [{ type: TabStopType.RIGHT, position: CONTENT_W, leader: "dot" }],
    spacing: { after: 90 },
    children: [new TextRun({ text: s, bold: /^\d/.test(s) ? false : false, color: NAVY }), new TextRun({ text: "\t" + (PAGES[s] || "0"), color: NAVY })],
  })),
  new Paragraph({ style: "Unnumbered", spacing: { before: 480, after: 160 }, children: [new TextRun("Summary")] }),
  P(`This project builds two binary classifiers on public data from the UCI Machine Learning Repository. A Logistic ` +
    `Regression model predicts early-stage diabetes from age, gender and 14 symptoms, and a Decision Tree predicts chronic ` +
    `kidney disease (CKD) from 24 clinical measurements. Both models are trained as scikit-learn pipelines on an 80/20 ` +
    `stratified split and saved for a Streamlit interface. On held-out data, the diabetes model reached an accuracy of ` +
    `${f3(dm.accuracy)}, a recall of ${f3(dm.recall)} and a ROC AUC of ${f3(dm.roc_auc)} (${dm.n_test} records). The ` +
    `kidney model reached an accuracy of ${f3(km.accuracy)} and identified all ${kc.tp} CKD cases (${km.n_test} records). ` +
    `The results reproduce the original notebook exactly. Because the datasets are small and come from single sources, the ` +
    `models are suitable for learning purposes only and are not diagnostic tools.`),
  pageBreak(),
];

// --- 1 Introduction
const intro = [
  H1("1 Introduction"),
  P("Diabetes mellitus and chronic kidney disease (CKD) are long-term conditions that often develop with few or vague " +
    "symptoms. People may live with either disease for years before it is diagnosed, and by then damage to blood vessels, " +
    "nerves or the kidneys may already have occurred. Finding cases earlier gives patients more time for lifestyle changes " +
    "and treatment."),
  P("Much of the information needed to flag a possible case is collected in ordinary consultations: reported symptoms, " +
    "blood pressure, and routine blood and urine tests. Machine learning models can learn patterns in such records and " +
    "estimate whether a new record resembles past positive or negative cases (James et al., 2021). Simple, interpretable " +
    "models are a sensible starting point for this kind of task, because their decisions can be inspected and explained."),
  P("This project applies two such models to two public datasets. **Logistic Regression** is used for diabetes and a " +
    "**Decision Tree** for CKD, as assigned in the course brief. The work starts from the team's original Jupyter notebook, " +
    "reproduces its results, corrects one data-leakage issue, and adds a Streamlit web interface in which a user can enter " +
    "values and see each model's prediction."),
  P("The rest of the report is organised as follows. Section 2 defines the problem and Section 3 describes the data. " +
    "Section 4 explains the preprocessing and Section 5 the two models and the interface. Section 6 presents the evaluation, " +
    "Section 7 discusses the results, and Section 8 concludes with limitations and future work."),
];

// --- 2 Problem definition
const problem = [
  H1("2 Problem Definition"),
  P("The project addresses two separate **binary classification** problems. In each, a model receives the values recorded " +
    "for one person and must output one of two classes:"),
  ...bullets([
    "**Diabetes:** given age, gender and 14 yes/no symptoms, predict *Positive* or *Negative* for early-stage diabetes.",
    "**Chronic kidney disease:** given 24 measurements (age, blood pressure, urine and blood tests, medical history), predict *CKD* or *not CKD*.",
  ]),
  P("A model is useful only if it works on people it has not seen. Each model is therefore judged on a held-out test set " +
    "that plays no part in training. The two types of error carry different costs. A **false negative** (a sick person " +
    "predicted healthy) may delay care, whereas a **false positive** leads to unnecessary follow-up tests. For a screening " +
    "aid, recall (the share of true cases found) matters most, but precision is also reported so that false alarms remain visible."),
  P("The scope is educational. The aim is to build, evaluate and present the two models correctly, not to produce a " +
    "clinically validated tool."),
];

// --- 3 Dataset description
const dataset = [
  H1("3 Dataset Description"),
  P(`Both datasets come from the UCI Machine Learning Repository and are downloaded with the *ucimlrepo* package ` +
    `(dataset ids 529 and 336), as in the original notebook. Table 1 summarises them.`),
  ...table("Overview of the two datasets.",
    ["Property", "Diabetes", "Chronic kidney disease"],
    [
      ["UCI dataset", "Early Stage Diabetes Risk Prediction (id 529)", "Chronic Kidney Disease (id 336)"],
      ["Records in file", String(dd.raw_rows), String(kd.raw_rows)],
      ["Input features", `${dd.n_features} (1 numeric, 15 categorical)`, `${kd.n_features} (14 numeric, 10 categorical)`],
      ["Target classes", "Positive / Negative", "ckd / notckd"],
      ["Class counts (file)", `${dd.class_counts_raw.Positive} / ${dd.class_counts_raw.Negative}`, `${kd.class_counts_raw.ckd} / ${kd.class_counts_raw.notckd}`],
      ["Missing values", String(dd.missing_values), `${kd.missing_values.toLocaleString("en-US")} (${pc(kMissPct)} of cells)`],
      ["Exact duplicate rows", `${dd.duplicate_rows} (${pc(dd.duplicate_rows / dd.raw_rows)})`, String(kd.duplicate_rows)],
    ], [2200, 3435, 3435]),
  H2("3.1 Diabetes data"),
  P(`The diabetes data was collected by questionnaire from patients at a hospital in Sylhet, Bangladesh (Islam et al., ` +
    `2020). Apart from age (16–90 years), every feature is a two-level category: gender, and the presence or absence of ` +
    `polyuria, polydipsia, sudden weight loss, weakness, polyphagia, genital thrush, visual blurring, itching, ` +
    `irritability, delayed healing, partial paresis, muscle stiffness, alopecia and obesity. The file has no missing values. ` +
    `However, ${dd.duplicate_rows} of the ${dd.raw_rows} rows are exact copies of another row. With 15 binary features, ` +
    `identical answer patterns are plausible, but repeated rows can fall on both sides of a train/test split, which ` +
    `inflates test scores. Section 4 explains how they are handled.`),
  H2("3.2 Chronic kidney disease data"),
  P(`The CKD data contains ${kd.raw_rows} hospital records described by Rubini et al. (2015). Table 2 groups the ` +
    `features and shows how much of each is missing. Gaps are common in the laboratory values, especially red blood cells ` +
    `in urine (${miss("rbc")}), red blood cell count (${miss("rbcc")}) and white blood cell count (${miss("wbcc")}). ` +
    `Two labels in the original file contain a tab character (“ckd\\t”), which must be cleaned before modelling.`),
  ...table("Kidney features by group, with the share of missing values.",
    ["Group", "Features (missing %)"],
    [
      ["Patient", `age (${miss("age")}), blood pressure bp (${miss("bp")})`],
      ["Urine tests", `specific gravity sg (${miss("sg")}), albumin al (${miss("al")}), sugar su (${miss("su")}), red blood cells rbc (${miss("rbc")}), pus cells pc (${miss("pc")}), pus cell clumps pcc (${miss("pcc")}), bacteria ba (${miss("ba")})`],
      ["Blood tests", `glucose bgr (${miss("bgr")}), urea bu (${miss("bu")}), creatinine sc (${miss("sc")}), sodium sod (${miss("sod")}), potassium pot (${miss("pot")}), haemoglobin hemo (${miss("hemo")}), packed cell volume pcv (${miss("pcv")}), white cell count wbcc (${miss("wbcc")}), red cell count rbcc (${miss("rbcc")})`],
      ["History and examination", `hypertension htn, diabetes dm, coronary artery disease cad (${miss("htn")} each); appetite appet, pedal oedema pe, anaemia ane (${miss("appet")} each)`],
    ], [2200, 6870]),
  P("Figure 1 shows the class balance. Both datasets contain more positive than negative cases, so a model that always " +
    "predicted the positive class would already reach 62–69% accuracy. This is why the split is stratified and why " +
    "precision, recall and ROC AUC are reported alongside accuracy."),
  ...figure("class_balance.png", "Class balance before and after removing duplicate diabetes rows, and for the cleaned kidney data.", 540),
];

// --- 4 Preprocessing
const prep = [
  H1("4 Data Preprocessing"),
  P("All preprocessing is written in *preprocessing.py* and follows the original notebook unless stated otherwise."),
  H2("4.1 Cleaning"),
  P("Leading and trailing spaces and tabs are removed from every text value, and markers such as “?”, " +
    "“NA” or empty strings are converted to proper missing values. This turns the stray labels “ckd\\t” " +
    "and “\\tno” into “ckd” and “no”, leaving exactly two classes in the kidney target. " +
    "The targets are then coded as 1 for the positive class (Positive, ckd) and 0 for the negative class."),
  H2("4.2 Duplicates and outliers"),
  P(`The ${dd.duplicate_rows} duplicate diabetes rows are removed, leaving ${dd.rows_after_dedup} unique records ` +
    `(${dd.class_counts_clean.Positive} positive, ${dd.class_counts_clean.Negative} negative). This makes the dataset ` +
    `smaller and slightly more imbalanced (${pc(dd.class_counts_clean.Positive / dd.rows_after_dedup)} positive), but ` +
    `it ensures that no record is tested on a copy of itself. The kidney data has no duplicates. In the notebook, ` +
    `the interquartile range rule flagged four diabetes records aged 85 or 90 as outliers. These ages are realistic, ` +
    `so they are kept.`),
  H2("4.3 Train/test split"),
  P(`Each dataset is split into 80% training and 20% test data with *train_test_split* (random_state = 11, stratified ` +
    `by class). This gives ${dm.n_train} training and ${dm.n_test} test records for diabetes and ${km.n_train} and ` +
    `${km.n_test} for kidney disease. The fixed seed makes every run produce the same split.`),
  H2("4.4 Preprocessing pipelines"),
  P("Imputation, encoding and scaling are placed inside a scikit-learn *Pipeline* together with the classifier " +
    "(Pedregosa et al., 2011). The pipeline learns medians, most frequent values and scaling parameters from the training " +
    "data only, and the saved model applies the same steps to any new input (Table 3)."),
  ...table("Preprocessing steps inside each pipeline.",
    ["Model", "Numeric features", "Categorical features"],
    [
      ["Diabetes (Logistic Regression)", "age: median imputation, then standard scaling", "15 features: most-frequent imputation, then one-hot encoding (one column per binary feature)"],
      ["Kidney (Decision Tree)", "14 features: median imputation (trees do not need scaling)", "10 features: most-frequent imputation, then one-hot encoding; unknown levels ignored"],
    ], [2400, 3170, 3500]),
  H2("4.5 Correction of a data-leakage issue"),
  P(`In the original notebook, missing kidney values were filled with medians and modes computed on all 400 records ` +
    `*before* the split. The test records therefore influenced the values used in training, a form of data leakage ` +
    `(Kaufman et al., 2012). In this version, imputation happens only inside the pipeline, so it is fitted on the training ` +
    `split. To measure the effect, the notebook's procedure was also re-run. Both procedures give the same test results on ` +
    `this split (accuracy ${nb.accuracy.toFixed(4)}, ROC AUC ${f3(nb.roc_auc)}). The correction does not change the ` +
    `reported numbers, but it makes the evaluation sound.`),
];

// --- 5 Model building
const build = [
  H1("5 Model Building"),
  P("Both models are trained by *train_models.py*, which also writes every metric to *metrics.json*. The report, the " +
    "presentation and the app all read their numbers from that file. Table 4 lists the settings."),
  ...table("Model settings (taken from the original notebook).",
    ["", "Diabetes", "Chronic kidney disease"],
    [
      ["Algorithm", "Logistic Regression", "Decision Tree (CART)"],
      ["Settings", "max_iter = 1000; default L2 penalty with C = 1.0", "criterion = gini; max_depth = 5; random_state = 11"],
      ["Inputs after encoding", "16 columns", `${14 + 10} columns (one per binary feature)`],
      ["Fitted model", "16 coefficients and an intercept", `depth ${K.model.tree_depth}, ${K.model.n_leaves} leaves`],
      ["Saved file", "models/diabetes_model.joblib", "models/kidney_model.joblib"],
    ], [2200, 3435, 3435]),
  H2("5.1 Logistic Regression for diabetes"),
  P("Logistic Regression models the log-odds of the positive class as a weighted sum of the inputs, " +
    "log(p / (1 − p)) = b₀ + b₁x₁ + … + bₖxₖ, and converts it to a probability p with the " +
    "logistic function (Hosmer et al., 2013). A record is predicted Positive when p ≥ 0.5. Each coefficient shows how " +
    "strongly an input pushes the prediction towards or away from diabetes. Age is standardised so that its coefficient is " +
    "on a comparable scale to the yes/no features."),
  H2("5.2 Decision Tree for chronic kidney disease"),
  P(`A Decision Tree splits the data step by step with yes/no questions. The first question in the fitted tree is ` +
    `“Is haemoglobin ≤ ${K.model.root_split.threshold.toFixed(2)} g/dL?”. At each step it chooses the question that most reduces Gini impurity, so the groups become as pure as possible ` +
    `(Breiman et al., 1984). The maximum depth of five limits how complex the tree can become. The fitted tree used only ` +
    `${K.model.tree_depth} levels and ${K.model.n_leaves} leaves, so the learned rules can be followed by hand. Trees ` +
    `handle mixed numeric and categorical inputs and do not need scaling.`),
  H2("5.3 Prediction interface"),
  P("The Streamlit app (*app.py*) loads both saved pipelines. The user chooses a disease, fills in a form whose fields " +
    "match the training features, and selects *Predict*. The app shows the model's positive or negative output and the " +
    "model-estimated probability, followed by the note “For educational use; not a medical diagnosis.” Input is " +
    "checked before prediction: missing diabetes fields and impossible values are rejected with a clear message, and values " +
    "outside the training range trigger a warning. Kidney fields may be left blank because the pipeline imputes them. Two " +
    "example buttons fill the form with the median or most common value of each class in the training split; these " +
    "profiles are summaries, not real patients. A second page shows the evaluation results and charts. Figures 2 and 3 " +
    "are screenshots of the running app."),
  ...figure("app_diabetes.png", "Diabetes page of the Streamlit app after loading the positive example and selecting Predict.", 500),
  ...figure("app_kidney.png", "Kidney page of the app with the CKD example: grouped input fields and the Decision Tree output.", 400),
];

// --- 6 Evaluation
const evalSec = [
  H1("6 Model Evaluation"),
  P("Each model is evaluated on its own test set. The metrics are computed from the confusion matrix, where TP, TN, FP " +
    "and FN are true positives, true negatives, false positives and false negatives:"),
  ...bullets([
    "**Accuracy** = (TP + TN) / total: the share of correct predictions.",
    "**Precision** = TP / (TP + FP): how many predicted positives are real.",
    "**Recall** (sensitivity) = TP / (TP + FN): how many real positives are found.",
    "**F1-score**: the harmonic mean of precision and recall.",
    "**ROC AUC**: the area under the ROC curve. It measures how well the predicted probabilities rank positives above negatives across all thresholds (Fawcett, 2006); 0.5 is chance level and 1.0 is perfect.",
  ]),
  ...table("Test-set results for each model.",
    ["Metric", "Diabetes · Logistic Regression", "Kidney · Decision Tree"],
    [
      ["Test records (positive / negative)", `${dm.n_test} (${dm.test_class_counts.positive} / ${dm.test_class_counts.negative})`, `${km.n_test} (${km.test_class_counts.positive} / ${km.test_class_counts.negative})`],
      ["Accuracy", f3(dm.accuracy), f3(km.accuracy)],
      ["Precision", f3(dm.precision), f3(km.precision)],
      ["Recall", f3(dm.recall), f3(km.recall)],
      ["Specificity", f3(dm.specificity), f3(km.specificity)],
      ["F1-score", f3(dm.f1), f3(km.f1)],
      ["ROC AUC", f3(dm.roc_auc), f3(km.roc_auc)],
      ["TN / FP / FN / TP", `${dc.tn} / ${dc.fp} / ${dc.fn} / ${dc.tp}`, `${kc.tn} / ${kc.fp} / ${kc.fn} / ${kc.tp}`],
    ], [3270, 2900, 2900], { numericFrom: 1 }),
  ...figure("confusion_matrices.png", "Confusion matrices on the test sets. Rows are the actual class and columns the predicted class.", 470),
  P(`The diabetes model misclassified ${dc.fn + dc.fp} of ${dm.n_test} test records: it missed ${dc.fn} positive case ` +
    `and raised ${dc.fp} false alarms. The kidney model misclassified ${kc.fn + kc.fp} of ${km.n_test}: it missed no CKD ` +
    `case but labelled ${kc.fp} of ${kc.tn + kc.fp} healthy records as CKD. Both models therefore err on the side of ` +
    `caution, which suits a screening aid.`),
  ...figure("roc_curves.png", "ROC curves on the test sets. The dashed line shows a classifier that guesses at random.", 480),
  P(`The ROC curves in Figure 5 look different because the models produce different kinds of probability. Logistic ` +
    `Regression gives a smooth range of probabilities, so its curve has many steps. The tree assigns each record the ` +
    `class proportion of its leaf. Every leaf of this tree is pure, so the test probabilities take only the values ` +
    `${K.model.distinct_test_probabilities.join(" and ")}. Its curve therefore has a single ` +
    `corner, at a false positive rate of ${pc(kc.fp / (kc.fp + kc.tn), 0)} and a true positive rate of 100%, and its ` +
    `AUC (${f3(km.roc_auc)}) is lower than its accuracy might suggest.`),
  H2("6.1 Overfitting check"),
  P("Table 6 compares training accuracy, 5-fold cross-validation on the training split, and test accuracy."),
  ...table("Training, cross-validation and test accuracy.",
    ["Model", "Training accuracy", "5-fold CV (mean ± SD)", "Test accuracy"],
    [
      ["Diabetes · Logistic Regression", f3(dm.train_accuracy), `${f3(dm.cv_mean)} ± ${f3(dm.cv_std)}`, f3(dm.accuracy)],
      ["Kidney · Decision Tree", f3(km.train_accuracy), `${f3(km.cv_mean)} ± ${f3(km.cv_std)}`, f3(km.accuracy)],
    ], [3070, 1900, 2200, 1900], { numericFrom: 1 }),
  P(`For diabetes, training accuracy (${f3(dm.train_accuracy)}) is close to test accuracy, so the model is not ` +
    `overfitting. Cross-validation gives a lower and more variable estimate (${f3(dm.cv_mean)}, folds of 40 records), which ` +
    `suggests the test split happened to be slightly easier than average. A realistic expectation for this model is ` +
    `therefore around 0.85–0.92 accuracy rather than the single test value. The tree fits its training data perfectly ` +
    `(${f3(km.train_accuracy)}), but cross-validation (${f3(km.cv_mean)}) and test accuracy (${f3(km.accuracy)}) are close ` +
    `to that, so any overfitting is mild.`),
];

// --- 7 Results
const ex = (dis, w) => M[dis].examples[w];
const results = [
  H1("7 Results"),
  H2("7.1 Side-by-side comparison"),
  P("Figure 6 places the five main metrics of the two models next to each other, as required by the brief."),
  ...figure("comparison_bar.png", "Test-set metrics of both models. The y-axis starts at 0.80 to make differences visible.", 540),
  P(`The kidney Decision Tree scores higher on accuracy, precision, recall and F1-score, while the diabetes Logistic ` +
    `Regression has the higher ROC AUC. This comparison must be read with care. The two models were trained and tested on ` +
    `**different datasets** with different features, sizes and class balance, so the chart describes how well each model ` +
    `solves its own task. It does not show that one algorithm is better than the other; that would require both algorithms ` +
    `to be tested on the same data. The test sets are also small. A single record changes diabetes accuracy by ` +
    `${pc(1 / dm.n_test)} and kidney accuracy by ${pc(1 / km.n_test, 2)}, so differences of a few points are within ` +
    `normal sampling variation.`),
  H2("7.2 What the models learned"),
  ...figure("feature_importance.png", "Left: the ten largest Logistic Regression coefficients. Right: Decision Tree feature importance.", 560),
  P(`For diabetes, polydipsia (excessive thirst) and polyuria (frequent urination) have the largest positive coefficients, ` +
    `which matches the classic symptoms of high blood sugar. Being male has a large negative coefficient, which reflects ` +
    `the composition of this dataset rather than a general medical rule. For CKD, haemoglobin accounts for ` +
    `${pc(K.importance.items[0].value, 0)} of the tree's total importance, followed by urine specific gravity ` +
    `(${pc(K.importance.items[1].value, 0)}). Low haemoglobin (anaemia) and dilute urine are both known signs of reduced ` +
    `kidney function, so the tree relies on clinically plausible features.`),
  H2("7.3 Predictions from the interface"),
  P("Both prediction paths were tested in the running app and in automated tests. Table 7 shows the outputs for the " +
    "example profiles."),
  ...table("Model outputs for the example profiles (class medians and most common values from the training split).",
    ["Model", "Example profile", "Predicted class", "Model-estimated probability"],
    [
      ["Logistic Regression", "Typical positive", "Positive", pc(ex("diabetes", "positive").probability_positive)],
      ["Logistic Regression", "Typical negative", "Negative", pc(ex("diabetes", "negative").probability_positive)],
      ["Decision Tree", "Typical CKD", "CKD", pc(ex("kidney", "positive").probability_positive)],
      ["Decision Tree", "Typical not CKD", "Not CKD", pc(ex("kidney", "negative").probability_positive)],
    ], [2400, 2200, 1900, 2570], { numericFrom: 3 }),
  H2("7.4 Reproducibility"),
  P(`The newly trained models reproduce the results saved in the original notebook exactly: accuracy ` +
    `${f3(D.notebook_saved.accuracy)}, recall ${f3(D.notebook_saved.recall)} and ROC AUC ${f3(D.notebook_saved.roc_auc)} for ` +
    `diabetes, and accuracy ${f3(K.notebook_saved.accuracy)}, recall ${f3(K.notebook_saved.recall)} and ROC AUC ` +
    `${f3(K.notebook_saved.roc_auc)} for kidney disease. Training used Python ${M.environment.python} and scikit-learn ` +
    `${M.environment.scikit_learn}, with all versions listed in requirements.txt.`),
];

// --- 8 Conclusion
const concl = [
  H1("8 Conclusion"),
  P(`This project built and evaluated two interpretable classifiers. Logistic Regression predicted early-stage diabetes ` +
    `with an accuracy of ${f3(dm.accuracy)} and a recall of ${f3(dm.recall)}, and a shallow Decision Tree predicted CKD ` +
    `with an accuracy of ${f3(km.accuracy)} while missing no CKD case in the test set. Both models rely on features that ` +
    `make clinical sense, and both are available through a Streamlit interface that returns each model's positive or ` +
    `negative output. The original notebook's results were reproduced exactly, and a data-leakage issue in the kidney ` +
    `preprocessing was corrected without changing the results.`),
  H2("8.1 Limitations"),
  ...bullets([
    `The datasets are small (${dd.rows_after_dedup} and ${kd.raw_rows} records) and each comes from a single source, so the models may not work as well for other populations.`,
    `The test sets of ${dm.n_test} and ${km.n_test} records give wide uncertainty around every metric, and the results rest on a single split.`,
    "The diabetes data contains self-reported symptoms only, without blood glucose or HbA1c measurements.",
    "The two models were evaluated on different datasets, so their scores cannot be used to rank the algorithms.",
    "The models have not been validated clinically. Their output is a prediction for learning purposes, not a diagnosis.",
  ]),
  H2("8.2 Future work"),
  ...bullets([
    "Evaluate both models on larger, independent datasets.",
    "Use repeated stratified cross-validation and report confidence intervals instead of relying on one split.",
    "Tune hyperparameters (for example the regularisation strength and tree depth) and compare several algorithms on the same dataset.",
    "Add explanations of individual predictions to the interface.",
  ]),
];

// --- References
const refs = [
  "Breiman, L., Friedman, J. H., Olshen, R. A., & Stone, C. J. (1984). *Classification and regression trees*. Wadsworth.",
  "Fawcett, T. (2006). An introduction to ROC analysis. *Pattern Recognition Letters, 27*(8), 861–874.",
  "Hosmer, D. W., Lemeshow, S., & Sturdivant, R. X. (2013). *Applied logistic regression* (3rd ed.). Wiley.",
  "Islam, M. M. F., Ferdousi, R., Rahman, S., & Bushra, H. Y. (2020). Likelihood prediction of diabetes at early stage using data mining techniques. In *Computer Vision and Machine Intelligence in Medical Image Analysis* (pp. 113–125). Springer. https://doi.org/10.1007/978-981-13-8798-2_12",
  "James, G., Witten, D., Hastie, T., & Tibshirani, R. (2021). *An introduction to statistical learning* (2nd ed.). Springer.",
  "Kaufman, S., Rosset, S., Perlich, C., & Stitelman, O. (2012). Leakage in data mining: Formulation, detection, and avoidance. *ACM Transactions on Knowledge Discovery from Data, 6*(4), Article 15.",
  "Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., et al. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research, 12*, 2825–2830.",
  "Rubini, L., Soundarapandian, P., & Eswaran, P. (2015). *Chronic Kidney Disease* [Dataset]. UCI Machine Learning Repository. https://archive.ics.uci.edu/dataset/336/chronic+kidney+disease",
  "*Early Stage Diabetes Risk Prediction* [Dataset]. (2020). UCI Machine Learning Repository. https://archive.ics.uci.edu/dataset/529/early+stage+diabetes+risk+prediction",
  "Streamlit. (2026). *Streamlit documentation*. https://docs.streamlit.io",
];
const references = [
  new Paragraph({ style: "Unnumbered", spacing: { before: 360, after: 200 }, children: [new TextRun("References")] }),
  ...refs.map((r) => new Paragraph({ children: runs(r), indent: { left: 567, hanging: 567 }, spacing: { after: 120 } })),
];

// ------------------------------------------------------------------ document
const headerPara = new Paragraph({
  tabStops: [{ type: TabStopType.RIGHT, position: CONTENT_W }],
  border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: RULE, space: 4 } },
  children: [new TextRun({ text: "Predicting diabetes and chronic kidney disease", size: 17, color: MUTED }),
    new TextRun({ text: "\tMachine learning project report", size: 17, color: MUTED })],
});
const footerPara = new Paragraph({ alignment: AlignmentType.CENTER,
  children: [new TextRun({ children: ["Page ", PageNumber.CURRENT, " of ", PageNumber.TOTAL_PAGES], size: 17, color: MUTED })] });

const doc = new Document({
  creator: "Project team",
  title: "Predicting Diabetes and Chronic Kidney Disease with Machine Learning",
  description: "Machine learning project report",
  styles: {
    default: { document: { run: { font: BODY, size: 22, color: NAVY }, paragraph: { spacing: { after: 140, line: 288, lineRule: LineRuleType.AUTO } } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: HEAD, size: 32, bold: true, color: NAVY },
        paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, keepLines: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: HEAD, size: 25, bold: true, color: TEAL },
        paragraph: { spacing: { before: 240, after: 100 }, keepNext: true, keepLines: true, outlineLevel: 1 } },
      { id: "Unnumbered", name: "Unnumbered Heading", basedOn: "Normal", next: "Normal",
        run: { font: HEAD, size: 32, bold: true, color: NAVY },
        paragraph: { spacing: { before: 0, after: 240 }, keepNext: true, outlineLevel: 0 } },
      { id: "Caption", name: "Caption", basedOn: "Normal", next: "Normal",
        run: { font: BODY, size: 19, color: MUTED },
        paragraph: { alignment: AlignmentType.LEFT, spacing: { before: 40, after: 200, line: 252, lineRule: LineRuleType.AUTO } } },
    ],
  },
  numbering: { config: [{ reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•",
    alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 567, hanging: 283 } } } }] }] },
  sections: [{
    properties: { titlePage: true, page: { size: { width: 11906, height: 16838 },
      margin: { top: 1418, bottom: 1418, left: 1418, right: 1418, header: 708, footer: 708 } } },
    headers: { default: new Header({ children: [headerPara] }), first: new Header({ children: [new Paragraph("")] }) },
    footers: { default: new Footer({ children: [footerPara] }), first: new Footer({ children: [new Paragraph("")] }) },
    children: [...cover, ...contents, ...intro, ...problem, ...dataset, ...prep, ...build, ...evalSec, ...results, ...concl, ...references],
  }],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(path.join(ROOT, "Report.docx"), buf);
  console.log("wrote Report.docx", Object.keys(PAGES).length ? "(with page numbers)" : "(first pass)");
});
module.exports = { SECTIONS };
