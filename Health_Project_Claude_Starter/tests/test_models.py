"""Checks for data loading, saved models, metrics consistency and prediction paths."""
import json
import math

import numpy as np
import pytest

import health_model as hm
import preprocessing as pp


@pytest.fixture(scope="module")
def metrics():
    return json.loads(hm.METRICS_FILE.read_text())


def test_datasets_match_notebook_shapes():
    Xd, yd, sd = pp.load_diabetes()
    Xk, yk, sk = pp.load_kidney()
    assert sd["raw_rows"] == 520 and sd["duplicate_rows"] == 269 and len(Xd) == 251
    assert list(Xd.columns) == pp.DIABETES_FEATURES
    assert yd.value_counts().to_dict() == {1: 173, 0: 78}
    assert sk["raw_rows"] == 400 and sk["missing_values"] == 1012 and len(Xk) == 400
    assert list(Xk.columns) == pp.KIDNEY_FEATURES
    assert yk.value_counts().to_dict() == {1: 250, 0: 150}   # 'ckd\t' cleaned


def test_saved_models_are_full_pipelines():
    for disease, algo in [("diabetes", "LogisticRegression"), ("kidney", "DecisionTreeClassifier")]:
        model = hm.load_model(disease)
        assert list(model.named_steps) == ["preprocessor", "model"]
        assert type(model.named_steps["model"]).__name__ == algo


def test_metrics_reproduce_notebook(metrics):
    for disease in ["diabetes", "kidney"]:
        new, saved = metrics[disease]["metrics"], metrics[disease]["notebook_saved"]
        for k in ["accuracy", "precision", "recall", "f1", "roc_auc"]:
            assert new[k] == pytest.approx(saved[k], abs=1e-9), (disease, k)
        assert new["n_test"] == saved["n_test"]


def test_metrics_consistent_with_confusion_matrix(metrics):
    for disease in ["diabetes", "kidney"]:
        m = metrics[disease]["metrics"]
        cm = m["confusion_matrix"]
        total = sum(cm.values())
        assert total == m["n_test"]
        assert m["accuracy"] == pytest.approx((cm["tp"] + cm["tn"]) / total)
        assert m["recall"] == pytest.approx(cm["tp"] / (cm["tp"] + cm["fn"]))
        assert m["precision"] == pytest.approx(cm["tp"] / (cm["tp"] + cm["fp"]))


def test_saved_model_reproduces_test_metrics(metrics):
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import accuracy_score
    for disease, loader in [("diabetes", pp.load_diabetes), ("kidney", pp.load_kidney)]:
        X, y, _ = loader()
        _, X_test, _, y_test = train_test_split(X, y, test_size=pp.TEST_SIZE,
                                                random_state=pp.RANDOM_STATE, stratify=y)
        acc = accuracy_score(y_test, hm.load_model(disease).predict(X_test))
        assert acc == pytest.approx(metrics[disease]["metrics"]["accuracy"])


@pytest.mark.parametrize("disease", ["diabetes", "kidney"])
@pytest.mark.parametrize("which,expected", [("positive", 1), ("negative", 0)])
def test_both_prediction_paths(metrics, disease, which, expected):
    values = metrics[disease]["examples"][which]["input"]
    result = hm.predict(disease, values)
    assert result.label == expected
    assert 0.0 <= result.probability <= 1.0
    labels = metrics[disease]["model"]
    assert result.label_text == (labels["positive_label"] if expected else labels["negative_label"])


def test_kidney_accepts_missing_values(metrics):
    values = dict(metrics["kidney"]["examples"]["positive"]["input"])
    for name in ["rbc", "wbcc", "rbcc", "pot", "sod"]:
        values[name] = None
    result = hm.predict("kidney", values)
    assert result.label in (0, 1)
    assert any("left blank" in w for w in result.warnings)


def test_kidney_all_blank_still_predicts():
    result = hm.predict("kidney", {name: None for name in pp.KIDNEY_FEATURES})
    assert result.label in (0, 1)


@pytest.mark.parametrize("change,message", [
    ({"age": None}, "required"),
    ({"age": "forty"}, "must be a number"),
    ({"age": 200}, "between"),
    ({"age": float("inf")}, "finite"),
    ({"gender": "Other"}, "must be one of"),
    ({"polyuria": "maybe"}, "must be one of"),
    ({"unexpected": 1}, "Unexpected"),
])
def test_diabetes_invalid_inputs(metrics, change, message):
    values = dict(metrics["diabetes"]["examples"]["positive"]["input"])
    values.update(change)
    with pytest.raises(ValueError, match=message):
        hm.predict("diabetes", values)


def test_kidney_invalid_inputs(metrics):
    values = dict(metrics["kidney"]["examples"]["negative"]["input"])
    values["hemo"] = -3
    with pytest.raises(ValueError, match="between"):
        hm.predict("kidney", values)
    values["hemo"] = 15.0
    values["htn"] = "sometimes"
    with pytest.raises(ValueError, match="must be one of"):
        hm.predict("kidney", values)


def test_out_of_training_range_warns(metrics):
    values = dict(metrics["diabetes"]["examples"]["negative"]["input"])
    values["age"] = 105
    result = hm.predict("diabetes", values)
    assert any("outside the training range" in w for w in result.warnings)


def test_unknown_disease_rejected():
    with pytest.raises(ValueError):
        hm.load_model("asthma")


def test_missing_artifact_gives_clear_error(tmp_path, monkeypatch):
    monkeypatch.setitem(hm.MODEL_FILES, "diabetes", tmp_path / "nope.joblib")
    hm.load_model.cache_clear()
    with pytest.raises(hm.ArtifactMissingError, match="train_models.py"):
        hm.load_model("diabetes")
    hm.load_model.cache_clear()
