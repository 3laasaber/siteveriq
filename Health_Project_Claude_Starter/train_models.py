"""Train, evaluate and save both models.

* Diabetes  -> Logistic Regression  (UCI id 529)
* Kidney    -> Decision Tree        (UCI id 336)

Settings follow the original notebook: duplicates removed, 80/20 stratified
split with random_state = 11, LogisticRegression(max_iter=1000) and
DecisionTreeClassifier(criterion="gini", max_depth=5, random_state=11).

One change: the notebook filled the kidney data's missing values with
medians and modes computed on all 400 rows *before* the split, so the test
rows shaped the imputed values. Here, imputation happens inside the Pipeline
and is fitted on the training split only. The notebook procedure is also
re-run and stored under ``notebook_protocol`` so the two can be compared.

Writes models/*.joblib and metrics.json. All figures, the app, the report and
the slides read their numbers from metrics.json.
"""
from __future__ import annotations

import json
import platform
from datetime import date

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score,
                             roc_curve)
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

import preprocessing as pp

# Results printed in the saved outputs of Untitled34.ipynb (not re-computed here)
NOTEBOOK_SAVED = {
    "diabetes": {"accuracy": 0.9215686274509803, "precision": 0.918918918918919,
                 "recall": 0.9714285714285714, "f1": 0.9444444444444444,
                 "roc_auc": 0.975, "train_accuracy": 0.9, "cv_mean": 0.845,
                 "cv_std": 0.04847679857416328, "n_test": 51},
    "kidney": {"accuracy": 0.9625, "precision": 0.9433962264150944, "recall": 1.0,
               "f1": 0.970873786407767, "roc_auc": 0.95, "n_test": 80},
}


def evaluate(model: Pipeline, X_train, y_train, X_test, y_test) -> dict:
    y_pred = model.predict(X_test)
    y_prob = model.predict_proba(X_test)[:, 1]
    tn, fp, fn, tp = confusion_matrix(y_test, y_pred, labels=[0, 1]).ravel()
    fpr, tpr, _ = roc_curve(y_test, y_prob)
    cv = cross_val_score(model, X_train, y_train, cv=5, scoring="accuracy")
    return {
        "accuracy": accuracy_score(y_test, y_pred),
        "precision": precision_score(y_test, y_pred, zero_division=0),
        "recall": recall_score(y_test, y_pred, zero_division=0),
        "specificity": tn / (tn + fp) if (tn + fp) else 0.0,
        "f1": f1_score(y_test, y_pred, zero_division=0),
        "roc_auc": roc_auc_score(y_test, y_prob),
        "train_accuracy": accuracy_score(y_train, model.predict(X_train)),
        "cv_scores": cv.round(4).tolist(),
        "cv_mean": float(cv.mean()),
        "cv_std": float(cv.std()),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "n_train": int(len(y_train)),
        "n_test": int(len(y_test)),
        "test_class_counts": {"positive": int(y_test.sum()), "negative": int((1 - y_test).sum())},
        "predicted_counts": {"positive": int(y_pred.sum()), "negative": int(len(y_pred) - y_pred.sum())},
        "roc_curve": {"fpr": np.round(fpr, 4).tolist(), "tpr": np.round(tpr, 4).tolist()},
    }


def class_profiles(X_train: pd.DataFrame, y_train: pd.Series, numeric, categorical) -> dict:
    """Example inputs: median / most common value of each training class.

    These are summaries of many records, not any single patient.
    """
    profiles = {}
    for label, name in [(1, "positive"), (0, "negative")]:
        part = X_train[y_train == label]
        row = {}
        for c in X_train.columns:
            if c in pp.KIDNEY_DISCRETE_LEVELS:   # coded levels: use the most common level
                row[c] = float(part[c].mode().iloc[0])
            elif c == "age":                     # whole years, as in the data
                row[c] = float(round(part[c].median()))
            elif c in numeric:
                row[c] = float(part[c].median())
            else:
                row[c] = str(part[c].mode().iloc[0])
        profiles[name] = row
    return profiles


def predict_profiles(model, profiles, columns) -> dict:
    out = {}
    for name, row in profiles.items():
        df = pd.DataFrame([row], columns=columns)
        out[name] = {
            "input": row,
            "prediction": int(model.predict(df)[0]),
            "probability_positive": float(model.predict_proba(df)[0, 1]),
        }
    return out


def to_builtin(obj):
    if isinstance(obj, dict):
        return {str(k): to_builtin(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_builtin(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    return obj


# --------------------------------------------------------------------------
def train_diabetes() -> tuple[Pipeline, dict]:
    X, y, stats = pp.load_diabetes()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=pp.TEST_SIZE, random_state=pp.RANDOM_STATE, stratify=y)

    model = Pipeline([
        ("preprocessor", pp.diabetes_preprocessor()),
        ("model", LogisticRegression(max_iter=1000)),
    ])
    model.fit(X_train, y_train)
    metrics = evaluate(model, X_train, y_train, X_test, y_test)

    names = model.named_steps["preprocessor"].get_feature_names_out()
    coefs = model.named_steps["model"].coef_[0]
    importance = sorted(
        [{"feature": n.split("__", 1)[1], "value": float(v)} for n, v in zip(names, coefs)],
        key=lambda d: abs(d["value"]), reverse=True)

    profiles = class_profiles(X_train, y_train, pp.DIABETES_NUMERIC, pp.DIABETES_CATEGORICAL)
    result = {
        "dataset": {"name": "Early Stage Diabetes Risk Prediction", "uci_id": 529,
                    "source": "UCI Machine Learning Repository", **stats,
                    "n_features": len(pp.DIABETES_FEATURES)},
        "model": {"algorithm": "Logistic Regression", "params": {"max_iter": 1000},
                  "positive_label": "Positive", "negative_label": "Negative"},
        "metrics": metrics,
        "importance": {"kind": "coefficient", "items": importance},
        "examples": predict_profiles(model, profiles, pp.DIABETES_FEATURES),
        "schema": {
            "numeric": pp.numeric_ranges(X, pp.DIABETES_NUMERIC),
            "categorical": pp.category_options(X, pp.DIABETES_CATEGORICAL),
            "order": pp.DIABETES_FEATURES,
        },
        "notebook_saved": NOTEBOOK_SAVED["diabetes"],
    }
    return model, result


def train_kidney() -> tuple[Pipeline, dict]:
    X, y, stats = pp.load_kidney()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=pp.TEST_SIZE, random_state=pp.RANDOM_STATE, stratify=y)

    def make_tree():
        return Pipeline([
            ("preprocessor", pp.kidney_preprocessor()),
            ("model", DecisionTreeClassifier(criterion="gini", max_depth=5,
                                             random_state=pp.RANDOM_STATE)),
        ])

    model = make_tree()
    model.fit(X_train, y_train)
    metrics = evaluate(model, X_train, y_train, X_test, y_test)

    names = model.named_steps["preprocessor"].get_feature_names_out()
    imps = model.named_steps["model"].feature_importances_
    importance = sorted(
        [{"feature": n.split("__", 1)[1], "value": float(v)} for n, v in zip(names, imps) if v > 0],
        key=lambda d: d["value"], reverse=True)
    tree = model.named_steps["model"]

    # Re-run of the notebook procedure: impute on the full dataset before splitting.
    filled = X.copy()
    for c in pp.KIDNEY_NUMERIC:
        filled[c] = filled[c].fillna(filled[c].median())
    for c in pp.KIDNEY_CATEGORICAL:
        filled[c] = filled[c].fillna(filled[c].mode()[0])
    Xa, Xb, ya, yb = train_test_split(filled, y, test_size=pp.TEST_SIZE,
                                      random_state=pp.RANDOM_STATE, stratify=y)
    nb_model = make_tree().fit(Xa, ya)
    nb_metrics = evaluate(nb_model, Xa, ya, Xb, yb)

    profiles = class_profiles(X_train, y_train, pp.KIDNEY_NUMERIC, pp.KIDNEY_CATEGORICAL)
    result = {
        "dataset": {"name": "Chronic Kidney Disease", "uci_id": 336,
                    "source": "UCI Machine Learning Repository", **stats,
                    "n_features": len(pp.KIDNEY_FEATURES)},
        "model": {"algorithm": "Decision Tree",
                  "params": {"criterion": "gini", "max_depth": 5, "random_state": pp.RANDOM_STATE},
                  "tree_depth": int(tree.get_depth()), "n_leaves": int(tree.get_n_leaves()),
                  "root_split": {"feature": names[tree.tree_.feature[0]].split("__", 1)[1],
                                 "threshold": float(tree.tree_.threshold[0])},
                  "distinct_test_probabilities": sorted({round(float(v), 4) for v in
                                                         model.predict_proba(X_test)[:, 1]}),
                  "positive_label": "CKD", "negative_label": "Not CKD"},
        "metrics": metrics,
        "importance": {"kind": "gini_importance", "items": importance},
        "examples": predict_profiles(model, profiles, pp.KIDNEY_FEATURES),
        "schema": {
            "numeric": pp.numeric_ranges(X, pp.KIDNEY_NUMERIC),
            "categorical": pp.category_options(X, pp.KIDNEY_CATEGORICAL),
            "order": pp.KIDNEY_FEATURES,
        },
        "notebook_saved": NOTEBOOK_SAVED["kidney"],
        "notebook_protocol": {
            "description": "Missing values filled on all rows before the split (as in the notebook).",
            **{k: nb_metrics[k] for k in ["accuracy", "precision", "recall", "specificity",
                                          "f1", "roc_auc", "confusion_matrix", "n_test"]},
        },
    }
    return model, result


def main() -> dict:
    pp.MODEL_DIR.mkdir(exist_ok=True)
    diabetes_model, diabetes = train_diabetes()
    kidney_model, kidney = train_kidney()
    joblib.dump(diabetes_model, pp.MODEL_DIR / "diabetes_model.joblib")
    joblib.dump(kidney_model, pp.MODEL_DIR / "kidney_model.joblib")

    report = to_builtin({
        "generated": date.today().isoformat(),
        "environment": {"python": platform.python_version(), "scikit_learn": sklearn.__version__,
                        "pandas": pd.__version__, "numpy": np.__version__},
        "split": {"test_size": pp.TEST_SIZE, "random_state": pp.RANDOM_STATE, "stratified": True},
        "diabetes": diabetes,
        "kidney": kidney,
    })
    (pp.ROOT / "metrics.json").write_text(json.dumps(report, indent=2))

    for key in ["diabetes", "kidney"]:
        m = report[key]["metrics"]
        print(f"{key:9s} acc={m['accuracy']:.4f} prec={m['precision']:.4f} rec={m['recall']:.4f} "
              f"f1={m['f1']:.4f} auc={m['roc_auc']:.4f} cm={m['confusion_matrix']} "
              f"train={m['train_accuracy']:.4f} cv={m['cv_mean']:.4f}±{m['cv_std']:.4f}")
        for name, ex in report[key]["examples"].items():
            print(f"   example {name}: predicted {ex['prediction']} (p={ex['probability_positive']:.3f})")
    nbp = report["kidney"]["notebook_protocol"]
    print(f"kidney notebook protocol: acc={nbp['accuracy']:.4f} auc={nbp['roc_auc']:.4f} cm={nbp['confusion_matrix']}")
    return report


if __name__ == "__main__":
    main()
