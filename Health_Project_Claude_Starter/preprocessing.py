"""Shared data cleaning, feature schema and preprocessing pipelines.

The cleaning rules and pipeline structure follow the original notebook
(Untitled34.ipynb). Every imputer, encoder and scaler sits inside a
scikit-learn Pipeline, so it is fitted on the training split only.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "datasets"
MODEL_DIR = ROOT / "models"

RANDOM_STATE = 11   # split seed used in the notebook
TEST_SIZE = 0.2     # 80 / 20 split used in the notebook
MISSING_MARKERS = ["?", "NA", "N/A", "NULL", "NONE", ""]

# --------------------------------------------------------------------------
# Feature schema (taken from the UCI metadata and the notebook's tables)
# --------------------------------------------------------------------------
DIABETES_NUMERIC = ["age"]
DIABETES_CATEGORICAL = [
    "gender", "polyuria", "polydipsia", "sudden_weight_loss", "weakness",
    "polyphagia", "genital_thrush", "visual_blurring", "itching",
    "irritability", "delayed_healing", "partial_paresis", "muscle_stiffness",
    "alopecia", "obesity",
]
DIABETES_FEATURES = DIABETES_NUMERIC + DIABETES_CATEGORICAL

KIDNEY_NUMERIC = ["age", "bp", "sg", "al", "su", "bgr", "bu", "sc", "sod",
                  "pot", "hemo", "pcv", "wbcc", "rbcc"]
KIDNEY_CATEGORICAL = ["rbc", "pc", "pcc", "ba", "htn", "dm", "cad", "appet",
                      "pe", "ane"]
# Original column order in the UCI file
KIDNEY_FEATURES = ["age", "bp", "sg", "al", "su", "rbc", "pc", "pcc", "ba",
                   "bgr", "bu", "sc", "sod", "pot", "hemo", "pcv", "wbcc",
                   "rbcc", "htn", "dm", "cad", "appet", "pe", "ane"]

FEATURE_LABELS = {
    # diabetes
    "age": "Age (years)",
    "gender": "Gender",
    "polyuria": "Polyuria (frequent urination)",
    "polydipsia": "Polydipsia (excessive thirst)",
    "sudden_weight_loss": "Sudden weight loss",
    "weakness": "Weakness",
    "polyphagia": "Polyphagia (excessive hunger)",
    "genital_thrush": "Genital thrush",
    "visual_blurring": "Visual blurring",
    "itching": "Itching",
    "irritability": "Irritability",
    "delayed_healing": "Delayed healing",
    "partial_paresis": "Partial paresis",
    "muscle_stiffness": "Muscle stiffness",
    "alopecia": "Alopecia (hair loss)",
    "obesity": "Obesity",
    # kidney
    "bp": "Blood pressure (mm Hg)",
    "sg": "Urine specific gravity",
    "al": "Albumin (urine, 0-5)",
    "su": "Sugar (urine, 0-5)",
    "rbc": "Red blood cells (urine)",
    "pc": "Pus cells",
    "pcc": "Pus cell clumps",
    "ba": "Bacteria",
    "bgr": "Blood glucose random (mg/dL)",
    "bu": "Blood urea (mg/dL)",
    "sc": "Serum creatinine (mg/dL)",
    "sod": "Sodium (mEq/L)",
    "pot": "Potassium (mEq/L)",
    "hemo": "Haemoglobin (g/dL)",
    "pcv": "Packed cell volume (%)",
    "wbcc": "White blood cell count (cells/cumm)",
    "rbcc": "Red blood cell count (millions/cmm)",
    "htn": "Hypertension",
    "dm": "Diabetes mellitus",
    "cad": "Coronary artery disease",
    "appet": "Appetite",
    "pe": "Pedal oedema",
    "ane": "Anaemia",
}

# Discrete numeric codes in the kidney data (UCI documents these as nominal levels)
KIDNEY_DISCRETE_LEVELS = {
    "sg": [1.005, 1.010, 1.015, 1.020, 1.025],
    "al": [0, 1, 2, 3, 4, 5],
    "su": [0, 1, 2, 3, 4, 5],
}


# --------------------------------------------------------------------------
# Cleaning
# --------------------------------------------------------------------------
def clean_missing_values(df: pd.DataFrame) -> pd.DataFrame:
    """Strip whitespace from text and turn missing-value markers into NaN.

    Same rule as the notebook's ``clean_missing_values``. It fixes labels such
    as ``'ckd\\t'`` and ``'\\tno'`` in the kidney file.
    """
    df = df.copy()
    for column in df.columns:
        if not pd.api.types.is_numeric_dtype(df[column]):
            df[column] = df[column].map(lambda v: v.strip() if isinstance(v, str) else v)
    df = df.replace(MISSING_MARKERS, np.nan)
    for column in df.columns:
        if not pd.api.types.is_numeric_dtype(df[column]):
            df[column] = df[column].astype(object)
    return df


def load_raw(name: str) -> pd.DataFrame:
    path = DATA_DIR / f"{name}_raw.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Run `python fetch_data.py` to download the UCI data."
        )
    return pd.read_csv(path)


def load_diabetes() -> tuple[pd.DataFrame, pd.Series, dict]:
    """Return de-duplicated features, binary target (Positive = 1) and cleaning stats."""
    raw = clean_missing_values(load_raw("diabetes"))
    stats = {
        "raw_rows": int(len(raw)),
        "duplicate_rows": int(raw.duplicated().sum()),
        "missing_values": int(raw.isna().sum().sum()),
        "class_counts_raw": raw["class"].value_counts().to_dict(),
    }
    cleaned = raw.drop_duplicates().reset_index(drop=True)
    stats["rows_after_dedup"] = int(len(cleaned))
    stats["class_counts_clean"] = cleaned["class"].value_counts().to_dict()
    X = cleaned[DIABETES_FEATURES]
    y = cleaned["class"].map({"Positive": 1, "Negative": 0}).astype(int)
    return X, y, stats


def load_kidney() -> tuple[pd.DataFrame, pd.Series, dict]:
    """Return cleaned features (missing values kept), binary target (ckd = 1) and stats."""
    raw = clean_missing_values(load_raw("kidney"))
    missing = raw.drop(columns="class").isna().sum()
    stats = {
        "raw_rows": int(len(raw)),
        "duplicate_rows": int(raw.duplicated().sum()),
        "missing_values": int(missing.sum()),
        "missing_by_feature": {k: int(v) for k, v in missing.items()},
        "class_counts_raw": raw["class"].value_counts().to_dict(),
    }
    cleaned = raw.drop_duplicates().reset_index(drop=True)
    stats["rows_after_dedup"] = int(len(cleaned))
    X = cleaned[KIDNEY_FEATURES]
    y = cleaned["class"].map({"ckd": 1, "notckd": 0}).astype(int)
    return X, y, stats


# --------------------------------------------------------------------------
# Preprocessing pipelines (same structure as the notebook)
# --------------------------------------------------------------------------
def diabetes_preprocessor() -> ColumnTransformer:
    numeric = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    categorical = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(drop="if_binary")),
    ])
    return ColumnTransformer([
        ("numeric", numeric, DIABETES_NUMERIC),
        ("categorical", categorical, DIABETES_CATEGORICAL),
    ])


def kidney_preprocessor() -> ColumnTransformer:
    numeric = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
    ])
    categorical = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(drop="if_binary", handle_unknown="ignore")),
    ])
    return ColumnTransformer([
        ("numeric", numeric, KIDNEY_NUMERIC),
        ("categorical", categorical, KIDNEY_CATEGORICAL),
    ])


def category_options(X: pd.DataFrame, columns: list[str]) -> dict[str, list[str]]:
    return {c: sorted(X[c].dropna().astype(str).unique().tolist()) for c in columns}


def numeric_ranges(X: pd.DataFrame, columns: list[str]) -> dict[str, dict]:
    out = {}
    for c in columns:
        s = X[c].dropna()
        out[c] = {"min": float(s.min()), "max": float(s.max()), "median": float(s.median())}
    return out
