"""Streamlit interface for the diabetes and chronic kidney disease models.

Run with:  streamlit run app.py
"""
from __future__ import annotations

import html
from decimal import ROUND_HALF_UP, Decimal

import altair as alt
import pandas as pd
import streamlit as st

import health_model as hm
import preprocessing as pp

st.set_page_config(page_title="Disease Prediction · Diabetes and CKD", page_icon="🩺",
                   layout="wide", initial_sidebar_state="auto")

NAVY = "#14263F"
MUTED = "#5B6B80"
BLUE = "#2E5C9A"
TEAL = "#159A9C"
GRID = "#E3E8EF"
COLORS = {"diabetes": BLUE, "kidney": TEAL}
DISEASE_NAMES = {"diabetes": "Diabetes", "kidney": "Chronic kidney disease"}
EDU_NOTE = "For educational use; not a medical diagnosis."


def pct(value: float, digits: int = 1) -> str:
    """Percentage rounded half up from the decimal value (0.9625 -> 96.3%), matching the slides and report."""
    scaled = Decimal(repr(value)) * 100
    return f"{scaled.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)}%"

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,500;8..60,600&display=swap');
html, body, [class*="st-"]:not([data-testid="stIconMaterial"]):not(.material-symbols-rounded), button, input, select, textarea {
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
}
h1, h2, h3, h1 span, h2 span, h3 span, .serif { font-family: 'Source Serif 4', Georgia, 'Times New Roman', serif !important;
  color: #14263F; letter-spacing: -0.01em; }
h1 { font-weight: 600 !important; font-size: 2.15rem !important; line-height: 1.15 !important; }
h2 { font-weight: 600 !important; font-size: 1.45rem !important; }
h3 { font-weight: 600 !important; font-size: 1.12rem !important; }
.block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1180px; }
section[data-testid="stSidebar"] { background: #F3F6F9; border-right: 1px solid #DCE3EB; }
section[data-testid="stSidebar"] .brand { font-family: 'Source Serif 4', Georgia, serif;
  font-size: 1.3rem; font-weight: 600; color: #14263F; line-height: 1.2; margin: 0.2rem 0 0.15rem; }
section[data-testid="stSidebar"] .brand-sub { color: #5B6B80; font-size: 0.86rem; margin-bottom: 1.2rem; }
.lede { color: #3B4C63; font-size: 1.02rem; max-width: 70ch; margin: -0.35rem 0 1.2rem; line-height: 1.55; }
.small { color: #5B6B80; font-size: 0.85rem; line-height: 1.5; }
.group-title { font-weight: 600; color: #14263F; font-size: 0.95rem; margin: 0.6rem 0 0.1rem; }
.group-hint { color: #5B6B80; font-size: 0.82rem; margin-bottom: 0.5rem; }
.result { border-radius: 14px; padding: 1.3rem 1.4rem 1.2rem; border: 1px solid #DCE3EB; background: #FFFFFF; }
.result.pos { background: #FDF3F1; border-color: #F0C9C1; }
.result.neg { background: #EEF8F6; border-color: #BFE3DD; }
.result.idle { background: #F7F9FB; border-style: dashed; }
.result .kicker { font-size: 0.84rem; color: #5B6B80; margin-bottom: 0.25rem; }
.result .outcome { font-family: 'Source Serif 4', Georgia, serif; font-size: 2.1rem; font-weight: 600;
  line-height: 1.1; margin-bottom: 0.35rem; }
.result.pos .outcome { color: #A2402E; }
.result.neg .outcome { color: #0B6B5E; }
.result .prob { font-size: 0.95rem; color: #14263F; margin: 0.4rem 0 0.2rem; }
.result .bar { height: 8px; background: #E6EBF1; border-radius: 99px; overflow: hidden; margin: 0.35rem 0 0.6rem; }
.result .bar > span { display: block; height: 100%; background: #14263F; border-radius: 99px; }
.result .note { font-size: 0.82rem; color: #5B6B80; border-top: 1px solid rgba(20,38,63,0.1);
  padding-top: 0.6rem; margin-top: 0.6rem; }
.tile { border: 1px solid #DCE3EB; border-radius: 12px; padding: 0.7rem 0.85rem; background: #FFFFFF; }
.tile .v { font-size: 1.45rem; font-weight: 600; color: #14263F; font-variant-numeric: tabular-nums; }
.tile .k { font-size: 0.8rem; color: #5B6B80; }
.swatch { display: inline-block; width: 0.75rem; height: 0.75rem; border-radius: 3px; margin-right: 0.4rem;
  vertical-align: -0.05rem; }
div[data-testid="stForm"] { border: 1px solid #DCE3EB; border-radius: 14px; padding: 1.1rem 1.3rem 1.3rem; }
div[data-testid="stFormSubmitButton"] button { min-width: 10rem; font-weight: 600; }
:focus-visible { outline: 2px solid #0E7C7E !important; outline-offset: 2px; }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
</style>
""",
    unsafe_allow_html=True,
)


# --------------------------------------------------------------------------
# Data and artifacts
# --------------------------------------------------------------------------
def artifacts_or_stop() -> dict:
    try:
        metrics = hm.load_metrics()
        hm.load_model("diabetes")
        hm.load_model("kidney")
        return metrics
    except hm.ArtifactMissingError as exc:
        st.error(f"The app cannot start: {exc}")
        st.code("python fetch_data.py\npython train_models.py", language="bash")
        st.stop()


METRICS = artifacts_or_stop()

# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
with st.sidebar:
    st.markdown('<div class="brand">Disease prediction</div>'
                '<div class="brand-sub">Diabetes and chronic kidney disease, UCI data</div>',
                unsafe_allow_html=True)
    page = st.radio("Page", ["Predict", "Model evaluation", "Data and method"], key="page")
    disease = st.radio("Disease", ["diabetes", "kidney"], format_func=DISEASE_NAMES.get,
                       key="disease", disabled=page != "Predict",
                       help="Each disease has its own model, trained on its own dataset.")
    st.markdown("---")
    st.markdown(
        '<div class="small">University machine learning project. Models: Logistic Regression '
        '(diabetes) and Decision Tree (kidney disease). For educational use; not a medical diagnosis.</div>',
        unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Input widgets
# --------------------------------------------------------------------------
SYMPTOMS = [c for c in pp.DIABETES_CATEGORICAL if c != "gender"]
KIDNEY_NUM_FORMAT = {
    "age": (1.0, "%.0f"), "bp": (10.0, "%.0f"), "bgr": (1.0, "%.0f"), "bu": (1.0, "%.0f"),
    "sc": (0.1, "%.1f"), "sod": (1.0, "%.0f"), "pot": (0.1, "%.1f"), "hemo": (0.1, "%.1f"),
    "pcv": (1.0, "%.0f"), "wbcc": (100.0, "%.0f"), "rbcc": (0.1, "%.1f"),
}
OPTION_TEXT = {"notpresent": "Not present", "present": "Present", "normal": "Normal",
               "abnormal": "Abnormal", "yes": "Yes", "no": "No", "good": "Good", "poor": "Poor"}
NOT_RECORDED = "Not recorded"
# Short on-screen labels for the kidney form; the full name is shown in the help tooltip.
KIDNEY_SHORT = {
    "age": "Age (years)", "bp": "Blood pressure (mm Hg)", "sg": "Specific gravity", "al": "Albumin (0–5)",
    "su": "Sugar (0–5)", "rbc": "Red blood cells", "pc": "Pus cells", "pcc": "Pus cell clumps",
    "ba": "Bacteria", "bgr": "Glucose (mg/dL)", "bu": "Urea (mg/dL)", "sc": "Creatinine (mg/dL)",
    "sod": "Sodium (mEq/L)", "pot": "Potassium (mEq/L)", "hemo": "Haemoglobin (g/dL)",
    "pcv": "Packed cell volume (%)", "wbcc": "WBC (cells/cumm)", "rbcc": "RBC (millions/cmm)",
}


def key(disease_: str, name: str) -> str:
    return f"{disease_}__{name}"


def apply_example(disease_: str, which: str | None) -> None:
    """Fill (or clear) the form from a stored example profile."""
    if disease_ == "diabetes":
        ex = METRICS["diabetes"]["examples"][which]["input"] if which else None
        st.session_state[key("diabetes", "age")] = int(round(ex["age"])) if ex else None
        st.session_state[key("diabetes", "gender")] = ex["gender"] if ex else None
        for s in SYMPTOMS:
            st.session_state[key("diabetes", s)] = (ex[s] == "Yes") if ex else False
    else:
        ex = METRICS["kidney"]["examples"][which]["input"] if which else None
        for name in pp.KIDNEY_NUMERIC:
            val = ex[name] if ex else None
            if name in pp.KIDNEY_DISCRETE_LEVELS:
                st.session_state[key("kidney", name)] = val if val is not None else NOT_RECORDED
            else:
                st.session_state[key("kidney", name)] = val
        for name in pp.KIDNEY_CATEGORICAL:
            st.session_state[key("kidney", name)] = ex[name] if ex else NOT_RECORDED
    st.session_state.pop(f"result_{disease_}", None)


def example_buttons(disease_: str) -> None:
    labels = METRICS[disease_]["model"]
    c1, c2, c3, _ = st.columns([1.35, 1.35, 0.7, 1.6])
    c1.button(f"Example: typical {labels['positive_label']} profile", on_click=apply_example,
              args=(disease_, "positive"), width="stretch", key=f"ex_pos_{disease_}")
    c2.button(f"Example: typical {labels['negative_label']} profile", on_click=apply_example,
              args=(disease_, "negative"), width="stretch", key=f"ex_neg_{disease_}")
    c3.button("Clear", on_click=apply_example, args=(disease_, None), width="stretch",
              key=f"clear_{disease_}")
    st.markdown('<div class="small" style="margin:-0.3rem 0 0.9rem">Examples are the median or most common '
                'value of each class in the training split. They are not records of real patients.</div>',
                unsafe_allow_html=True)


def diabetes_form() -> dict | None:
    rng = METRICS["diabetes"]["schema"]["numeric"]["age"]
    with st.form("diabetes_form", border=True):
        st.markdown('<div class="group-title">About the person</div>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        age = c1.number_input("Age (years)", min_value=1, max_value=120, step=1, value=None,
                              key=key("diabetes", "age"), placeholder="e.g. 45",
                              help=f"Training data covers ages {rng['min']:.0f}–{rng['max']:.0f}.")
        gender = c2.selectbox("Gender", ["Male", "Female"], index=None, key=key("diabetes", "gender"),
                              placeholder="Select")
        st.markdown('<div class="group-title">Symptoms</div>'
                    '<div class="group-hint">Switch on each symptom that is present.</div>',
                    unsafe_allow_html=True)
        cols = st.columns(2)
        flags = {}
        for i, s in enumerate(SYMPTOMS):
            flags[s] = cols[i % 2].toggle(pp.FEATURE_LABELS[s], key=key("diabetes", s))
        submitted = st.form_submit_button("Predict", type="primary")
    if not submitted:
        return None
    values = {"age": age, "gender": gender}
    values.update({s: "Yes" if v else "No" for s, v in flags.items()})
    return values


def kidney_form() -> dict | None:
    schema = METRICS["kidney"]["schema"]
    num = schema["numeric"]
    cat = schema["categorical"]
    values: dict = {}

    def number(col, name):
        step, fmt = KIDNEY_NUM_FORMAT[name]
        r = num[name]
        values[name] = col.number_input(
            KIDNEY_SHORT[name], value=None, step=step, format=fmt, key=key("kidney", name),
            placeholder=f"median {r['median']:g}",
            help=f"{pp.FEATURE_LABELS[name]}. Training range {r['min']:g}–{r['max']:g}. "
                 "Leave blank if not measured.")

    def level(col, name):
        opts = [NOT_RECORDED] + [float(v) for v in pp.KIDNEY_DISCRETE_LEVELS[name]]
        choice = col.selectbox(KIDNEY_SHORT[name], opts, key=key("kidney", name), help=pp.FEATURE_LABELS[name],
                               format_func=lambda v: v if isinstance(v, str) else (f"{v:.3f}" if name == "sg" else f"{v:g}"))
        values[name] = None if choice == NOT_RECORDED else float(choice)

    def category(col, name):
        opts = [NOT_RECORDED] + cat[name]
        label = KIDNEY_SHORT.get(name, pp.FEATURE_LABELS[name])
        choice = col.selectbox(label, opts, key=key("kidney", name),
                               format_func=lambda v: OPTION_TEXT.get(v, v))
        values[name] = None if choice == NOT_RECORDED else choice

    with st.form("kidney_form", border=True):
        st.markdown('<div class="group-hint">Any field can be left blank or set to “Not recorded”. '
                    'About one value in ten is missing in the original data; the model fills gaps '
                    'with the training median or most common value.</div>', unsafe_allow_html=True)
        st.markdown('<div class="group-title">Patient and blood pressure</div>', unsafe_allow_html=True)
        c = st.columns(3)
        number(c[0], "age")
        number(c[1], "bp")
        st.markdown('<div class="group-title">Urine tests</div>', unsafe_allow_html=True)
        c = st.columns(4)
        level(c[0], "sg"); level(c[1], "al"); level(c[2], "su"); category(c[3], "rbc")
        c = st.columns(4)
        category(c[0], "pc"); category(c[1], "pcc"); category(c[2], "ba")
        st.markdown('<div class="group-title">Blood tests</div>', unsafe_allow_html=True)
        c = st.columns(3)
        for i, name in enumerate(["bgr", "bu", "sc", "sod", "pot", "hemo", "pcv", "wbcc", "rbcc"]):
            number(c[i % 3], name)
        st.markdown('<div class="group-title">Medical history and examination</div>', unsafe_allow_html=True)
        c = st.columns(3)
        for i, name in enumerate(["htn", "dm", "cad", "appet", "pe", "ane"]):
            category(c[i % 3], name)
        submitted = st.form_submit_button("Predict", type="primary")
    return values if submitted else None


def result_panel(disease_: str) -> None:
    res = st.session_state.get(f"result_{disease_}")
    if res is None:
        st.markdown(
            '<div class="result idle"><div class="kicker">Model output</div>'
            '<div class="serif" style="font-size:1.25rem;font-weight:600;color:#14263F">No prediction yet</div>'
            '<p class="small" style="margin:0.5rem 0 0">Fill in the form or load an example, then select '
            '<b>Predict</b>. The result appears here.</p>'
            f'<div class="note">{EDU_NOTE}</div></div>', unsafe_allow_html=True)
        return
    if "error" in res:
        st.error(res["error"])
        return
    p: hm.Prediction = res["prediction"]
    cls = "pos" if p.label == 1 else "neg"
    model = METRICS[disease_]["model"]["algorithm"]
    if disease_ == "kidney":
        prob_label = "Model-estimated probability of CKD (share of CKD training cases in the matching tree leaf)"
    else:
        prob_label = "Model-estimated probability of the Positive class"
    st.markdown(
        f'<div class="result {cls}" role="status" aria-live="polite">'
        f'<div class="kicker">{html.escape(model)} prediction</div>'
        f'<div class="outcome">{html.escape(p.label_text)}</div>'
        f'<div class="prob">{prob_label}: <b>{p.probability:.0%}</b></div>'
        f'<div class="bar" aria-hidden="true"><span style="width:{p.probability * 100:.1f}%"></span></div>'
        f'<div class="small">The model predicts <b>{html.escape(p.label_text)}</b> when this value is 50% or higher. '
        f'It is not a validated clinical risk score.</div>'
        f'<div class="note">{EDU_NOTE}</div></div>', unsafe_allow_html=True)
    for w in p.warnings:
        st.warning(w, icon=":material/info:")


def page_predict(disease_: str) -> None:
    info = METRICS[disease_]
    m = info["metrics"]
    if disease_ == "diabetes":
        st.title("Diabetes prediction")
        lede = (f"Logistic Regression trained on the UCI Early Stage Diabetes Risk Prediction data "
                f"({info['dataset']['rows_after_dedup']} unique records, 16 inputs). "
                f"Test accuracy {pct(m['accuracy'])}, recall {pct(m['recall'])} on {m['n_test']} held-out records.")
    else:
        st.title("Chronic kidney disease prediction")
        lede = (f"Decision Tree (maximum depth 5) trained on the UCI Chronic Kidney Disease data "
                f"({info['dataset']['raw_rows']} records, 24 inputs). "
                f"Test accuracy {pct(m['accuracy'])}, recall {pct(m['recall'])} on {m['n_test']} held-out records.")
    st.markdown(f'<p class="lede">{lede}</p>', unsafe_allow_html=True)
    example_buttons(disease_)

    left, right = st.columns([2.15, 1], gap="large")
    with left:
        values = diabetes_form() if disease_ == "diabetes" else kidney_form()
    if values is not None:
        try:
            st.session_state[f"result_{disease_}"] = {"prediction": hm.predict(disease_, values)}
        except ValueError as exc:
            st.session_state[f"result_{disease_}"] = {"error": f"Please check the form. {exc}"}
    with right:
        result_panel(disease_)


# --------------------------------------------------------------------------
# Evaluation page
# --------------------------------------------------------------------------
METRIC_NAMES = [("accuracy", "Accuracy"), ("precision", "Precision"), ("recall", "Recall"),
                ("f1", "F1-score"), ("roc_auc", "ROC AUC")]


def tiles(disease_: str) -> None:
    m = METRICS[disease_]["metrics"]
    cols = st.columns(5)
    for col, (k, label) in zip(cols, METRIC_NAMES):
        col.markdown(f'<div class="tile"><div class="v">{m[k]:.3f}</div><div class="k">{label}</div></div>',
                     unsafe_allow_html=True)


def styled(chart):
    return (chart.configure(font="Inter")
            .configure_axis(labelFontSize=12, titleFontSize=12, labelColor=MUTED, titleColor=MUTED,
                            titleFontWeight=500, domainColor="#C9D3DF", tickColor="#C9D3DF")
            .configure_legend(labelColor=NAVY)
            .configure_view(stroke=None))


def confusion_chart(disease_: str) -> alt.Chart:
    cm = METRICS[disease_]["metrics"]["confusion_matrix"]
    neg, pos = METRICS[disease_]["model"]["negative_label"], METRICS[disease_]["model"]["positive_label"]
    df = pd.DataFrame([
        {"Actual": neg, "Predicted": neg, "Count": cm["tn"], "Cell": "True negative"},
        {"Actual": neg, "Predicted": pos, "Count": cm["fp"], "Cell": "False positive"},
        {"Actual": pos, "Predicted": neg, "Count": cm["fn"], "Cell": "False negative"},
        {"Actual": pos, "Predicted": pos, "Count": cm["tp"], "Cell": "True positive"},
    ])
    order = [neg, pos]
    base = alt.Chart(df).encode(
        x=alt.X("Predicted:N", sort=order, axis=alt.Axis(labelAngle=0, orient="bottom")),
        y=alt.Y("Actual:N", sort=order),
        tooltip=["Cell", "Actual", "Predicted", "Count"])
    rect = base.mark_rect(cornerRadius=6, stroke="white", strokeWidth=3).encode(
        color=alt.Color("Count:Q", scale=alt.Scale(range=["#F1F5F9", COLORS[disease_]]), legend=None))
    text = base.mark_text(fontSize=20, fontWeight=600).encode(
        text="Count:Q",
        color=alt.condition(alt.datum.Count > max(cm.values()) * 0.55, alt.value("white"), alt.value(NAVY)))
    return styled((rect + text).properties(height=210))


def comparison_chart() -> alt.Chart:
    rows = []
    for d, name in [("diabetes", "Diabetes · Logistic Regression"), ("kidney", "Kidney · Decision Tree")]:
        for k, label in METRIC_NAMES:
            rows.append({"Metric": label, "Model": name, "Score": round(METRICS[d]["metrics"][k], 4)})
    df = pd.DataFrame(rows)
    order = [label for _, label in METRIC_NAMES]
    base = alt.Chart(df).encode(
        x=alt.X("Metric:N", sort=order, axis=alt.Axis(labelAngle=0, title=None, labelFontSize=12)),
        xOffset=alt.XOffset("Model:N"),
        y=alt.Y("Score:Q", scale=alt.Scale(domain=[0.8, 1.02], clamp=True),
                axis=alt.Axis(title="Score on held-out test set", format=".2f", gridColor=GRID)),
        color=alt.Color("Model:N", scale=alt.Scale(range=[BLUE, TEAL]),
                        legend=alt.Legend(orient="top", title=None, labelFontSize=12, labelLimit=0)),
        tooltip=["Model", "Metric", alt.Tooltip("Score:Q", format=".3f")])
    bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, stroke="white", strokeWidth=2)
    labels = base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text("Score:Q", format=".3f"), color=alt.value(NAVY))
    return styled((bars + labels).properties(height=340))


def roc_chart(disease_: str) -> alt.Chart:
    r = METRICS[disease_]["metrics"]["roc_curve"]
    df = pd.DataFrame({"False positive rate": r["fpr"], "True positive rate": r["tpr"]})
    diag = alt.Chart(pd.DataFrame({"False positive rate": [0, 1], "True positive rate": [0, 1]})).mark_line(
        strokeDash=[4, 4], color="#B8C4D2").encode(x="False positive rate:Q", y="True positive rate:Q")
    line = alt.Chart(df).mark_line(color=COLORS[disease_], strokeWidth=2.5, point=alt.OverlayMarkDef(size=40)).encode(
        x=alt.X("False positive rate:Q", scale=alt.Scale(domain=[0, 1])),
        y=alt.Y("True positive rate:Q", scale=alt.Scale(domain=[0, 1])),
        tooltip=[alt.Tooltip("False positive rate:Q", format=".3f"), alt.Tooltip("True positive rate:Q", format=".3f")])
    return styled((diag + line).properties(height=250))


def interpretation() -> str:
    d, k = METRICS["diabetes"]["metrics"], METRICS["kidney"]["metrics"]
    dc, kc = d["confusion_matrix"], k["confusion_matrix"]
    return f"""
**Diabetes (Logistic Regression).** On {d['n_test']} test records the model was correct
{dc['tp'] + dc['tn']} times (accuracy {d['accuracy']:.3f}). It found {dc['tp']} of the
{dc['tp'] + dc['fn']} positive cases (recall {d['recall']:.3f}) and raised {dc['fp']} false alarms among
{dc['tn'] + dc['fp']} negative cases. Its ROC AUC of {d['roc_auc']:.3f} shows that the predicted
probabilities rank positive cases above negative ones well across thresholds.

**Kidney disease (Decision Tree).** On {k['n_test']} test records the tree was correct
{kc['tp'] + kc['tn']} times (accuracy {k['accuracy']:.3f}). It missed no CKD case
(recall {k['recall']:.3f}) but labelled {kc['fp']} of {kc['tn'] + kc['fp']} healthy cases as CKD
(precision {k['precision']:.3f}). The tree uses only a few splits, so its probabilities take few values
and its ROC AUC ({k['roc_auc']:.3f}) is lower than its accuracy might suggest.

**Reading the comparison.** The bars sit side by side for convenience, but the two models were trained
and tested on different datasets with different features and class balance. Higher scores for one bar
do not mean one algorithm is better than the other. The test sets are also small: one record changes
diabetes accuracy by about {1 / d['n_test']:.1%} and kidney accuracy by {1 / k['n_test']:.2%}.
"""


def page_evaluation() -> None:
    st.title("Model evaluation")
    st.markdown('<p class="lede">Each model is scored on its own held-out 20% test split '
                '(stratified, random_state = 11). All figures below are read from metrics.json, '
                'which train_models.py writes.</p>', unsafe_allow_html=True)

    for d, title in [("diabetes", "Diabetes · Logistic Regression"), ("kidney", "Kidney disease · Decision Tree")]:
        m = METRICS[d]["metrics"]
        st.markdown(f'<h2><span class="swatch" style="background:{COLORS[d]}"></span>{title}</h2>',
                    unsafe_allow_html=True)
        st.markdown(f'<p class="small">{m["n_train"]} training records, {m["n_test"]} test records '
                    f'({m["test_class_counts"]["positive"]} positive, {m["test_class_counts"]["negative"]} negative). '
                    f'Training accuracy {m["train_accuracy"]:.3f}; 5-fold cross-validation on the training split '
                    f'{m["cv_mean"]:.3f} ± {m["cv_std"]:.3f}.</p>', unsafe_allow_html=True)
        tiles(d)
        st.write("")
        c1, c2 = st.columns(2, gap="large")
        with c1:
            st.markdown("**Confusion matrix (test set)**")
            st.altair_chart(confusion_chart(d), width="stretch")
        with c2:
            st.markdown("**ROC curve (test set)**")
            st.altair_chart(roc_chart(d), width="stretch")

    st.markdown("<h2>Side-by-side comparison</h2>", unsafe_allow_html=True)
    st.altair_chart(comparison_chart(), width="stretch")
    st.markdown('<p class="small" style="margin-top:-0.5rem">The y-axis starts at 0.80 so the differences are '
                'visible.</p>', unsafe_allow_html=True)
    st.markdown(interpretation())

    with st.expander("Table view of all metrics"):
        table = pd.DataFrame({
            label: [METRICS["diabetes"]["metrics"][k], METRICS["kidney"]["metrics"][k]]
            for k, label in METRIC_NAMES + [("specificity", "Specificity"), ("train_accuracy", "Train accuracy"),
                                            ("cv_mean", "CV mean (5-fold)")]
        }, index=["Diabetes · Logistic Regression", "Kidney · Decision Tree"]).round(4)
        table["Test records"] = [METRICS["diabetes"]["metrics"]["n_test"], METRICS["kidney"]["metrics"]["n_test"]]
        st.dataframe(table.T, width="stretch")

    nb = METRICS["kidney"]["notebook_protocol"]
    st.markdown(
        f'<p class="small">Reproducibility check: the diabetes metrics match the saved notebook output exactly. '
        f'For kidney disease, imputation is now fitted on the training split only; repeating the notebook’s '
        f'original approach (imputing on all rows before the split) gives accuracy {nb["accuracy"]:.4f} and '
        f'ROC AUC {nb["roc_auc"]:.3f}, the same as the corrected pipeline on this split.</p>',
        unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Data and method page
# --------------------------------------------------------------------------
def page_data() -> None:
    d, k = METRICS["diabetes"]["dataset"], METRICS["kidney"]["dataset"]
    st.title("Data and method")
    st.markdown('<p class="lede">Both datasets come from the UCI Machine Learning Repository and are '
                'used here as published. Nothing typed into this app is stored or sent anywhere.</p>',
                unsafe_allow_html=True)
    st.dataframe(pd.DataFrame({
        "Dataset": [d["name"], k["name"]],
        "UCI id": [d["uci_id"], k["uci_id"]],
        "Records": [d["raw_rows"], k["raw_rows"]],
        "Inputs": [d["n_features"], k["n_features"]],
        "Duplicates removed": [d["duplicate_rows"], k["duplicate_rows"]],
        "Missing values": [d["missing_values"], k["missing_values"]],
        "Records used": [d["rows_after_dedup"], k["rows_after_dedup"]],
        "Model": ["Logistic Regression", "Decision Tree (max depth 5)"],
    }), hide_index=True, width="stretch")

    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown("### Preprocessing")
        st.markdown(
            "- Text values are trimmed and markers such as `?` become missing values; this fixes labels like "
            "`ckd\\t` in the kidney file.\n"
            f"- Diabetes: {d['duplicate_rows']} repeated rows are removed so the same record cannot appear in "
            "both training and test data.\n"
            "- 80/20 stratified split with `random_state = 11`, as in the original notebook.\n"
            "- Inside a scikit-learn Pipeline fitted on training data only: median imputation for numbers, "
            "most-frequent imputation and one-hot encoding for categories, and standard scaling of age for "
            "Logistic Regression.")
    with c2:
        st.markdown("### Limitations")
        st.markdown(
            "- The datasets are small (251 and 400 records) and come from single sources, so results may not "
            "carry over to other populations.\n"
            "- Test sets of 51 and 80 records give wide uncertainty around each metric.\n"
            "- The diabetes data records symptoms only; it has no blood glucose or HbA1c values.\n"
            "- The two models use different data, so their scores cannot rank the algorithms.\n"
            "- The output is a model prediction for learning purposes, not a diagnosis.")


if page == "Predict":
    page_predict(disease)
elif page == "Model evaluation":
    page_evaluation()
else:
    page_data()
