"""Model loading, input validation and prediction, kept separate from the UI so it can be tested."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

import preprocessing as pp

MODEL_FILES = {
    "diabetes": pp.MODEL_DIR / "diabetes_model.joblib",
    "kidney": pp.MODEL_DIR / "kidney_model.joblib",
}
METRICS_FILE = pp.ROOT / "metrics.json"

# Hard limits: values outside these are rejected as entry errors.
# They are deliberately wider than the training ranges.
HARD_LIMITS = {
    "age": (1, 120),
    "bp": (30, 250), "sg": (1.000, 1.040), "al": (0, 5), "su": (0, 5),
    "bgr": (10, 800), "bu": (1, 500), "sc": (0.1, 80), "sod": (1, 200),
    "pot": (1, 50), "hemo": (1, 25), "pcv": (5, 70), "wbcc": (1000, 30000),
    "rbcc": (1, 10),
}


class ArtifactMissingError(RuntimeError):
    """Raised when a saved model or metrics.json is not available."""


@dataclass
class Prediction:
    label: int                 # 1 = positive class, 0 = negative class
    label_text: str
    probability: float         # model-estimated probability of the positive class
    warnings: list[str]


def _require(path: Path) -> Path:
    if not path.exists():
        raise ArtifactMissingError(
            f"Missing file: {path.name}. Run `python train_models.py` to create it."
        )
    return path


@lru_cache(maxsize=None)
def load_model(disease: str):
    if disease not in MODEL_FILES:
        raise ValueError(f"Unknown disease '{disease}'. Use 'diabetes' or 'kidney'.")
    return joblib.load(_require(MODEL_FILES[disease]))


@lru_cache(maxsize=1)
def load_metrics() -> dict:
    return json.loads(_require(METRICS_FILE).read_text())


def feature_order(disease: str) -> list[str]:
    return pp.DIABETES_FEATURES if disease == "diabetes" else pp.KIDNEY_FEATURES


def validate(disease: str, values: dict) -> tuple[pd.DataFrame, list[str]]:
    """Check one set of inputs and return a single-row DataFrame plus soft warnings.

    Raises ValueError for anything the model cannot accept.
    Kidney inputs may be None (not measured); the pipeline imputes them.
    Diabetes inputs are all required, as in the training data.
    """
    metrics = load_metrics()[disease]
    schema = metrics["schema"]
    numeric = schema["numeric"]
    categorical = schema["categorical"]
    allow_missing = disease == "kidney"
    errors, warnings, row = [], [], {}

    unknown = set(values) - set(feature_order(disease))
    if unknown:
        errors.append(f"Unexpected field(s): {', '.join(sorted(unknown))}.")

    for name in feature_order(disease):
        label = pp.FEATURE_LABELS.get(name, name)
        value = values.get(name)
        missing = value is None or (isinstance(value, float) and math.isnan(value)) or value == ""
        if missing:
            if allow_missing:
                row[name] = np.nan
                continue
            errors.append(f"{label} is required.")
            continue

        if name in numeric:
            try:
                number = float(value)
            except (TypeError, ValueError):
                errors.append(f"{label} must be a number.")
                continue
            if not math.isfinite(number):
                errors.append(f"{label} must be a finite number.")
                continue
            lo, hi = HARD_LIMITS[name]
            if not lo <= number <= hi:
                errors.append(f"{label} must be between {lo:g} and {hi:g}.")
                continue
            rng = numeric[name]
            if not rng["min"] <= number <= rng["max"]:
                warnings.append(
                    f"{label} = {number:g} is outside the training range "
                    f"({rng['min']:g}–{rng['max']:g}); treat the output with extra caution."
                )
            row[name] = number
        else:
            text = str(value).strip()
            if text not in categorical[name]:
                errors.append(f"{label} must be one of: {', '.join(categorical[name])}.")
                continue
            row[name] = text

    if errors:
        raise ValueError(" ".join(errors))

    if allow_missing:
        n_missing = sum(1 for v in row.values() if isinstance(v, float) and math.isnan(v))
        if n_missing:
            warnings.append(
                f"{n_missing} field(s) left blank were filled with the training median or most common value."
            )

    frame = pd.DataFrame([row], columns=feature_order(disease))
    for name in categorical:
        frame[name] = frame[name].astype(object)
    return frame, warnings


def predict(disease: str, values: dict) -> Prediction:
    frame, warnings = validate(disease, values)
    model = load_model(disease)
    label = int(model.predict(frame)[0])
    probability = float(model.predict_proba(frame)[0, 1])
    info = load_metrics()[disease]["model"]
    text = info["positive_label"] if label == 1 else info["negative_label"]
    return Prediction(label=label, label_text=text, probability=probability, warnings=warnings)
