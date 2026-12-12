"""Streamlit app tests using streamlit.testing (runs the real script headlessly)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def run_app():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def click(at, label_start):
    for b in at.button:
        if b.label.startswith(label_start):
            b.click().run()
            return at
    raise AssertionError(f"button {label_start!r} not found: {[b.label for b in at.button]}")


def html_text(at):
    return " ".join(m.value for m in at.markdown)


def test_app_starts_on_predict_page():
    at = run_app()
    assert at.title[0].value == "Diabetes prediction"
    assert "No prediction yet" in html_text(at)
    assert "For educational use; not a medical diagnosis." in html_text(at)


@pytest.mark.parametrize("disease,example,expected", [
    ("diabetes", "Example: typical Positive", "Positive"),
    ("diabetes", "Example: typical Negative", "Negative"),
    ("kidney", "Example: typical CKD", "CKD"),
    ("kidney", "Example: typical Not CKD", "Not CKD"),
])
def test_prediction_from_examples(disease, example, expected):
    at = run_app()
    at.radio(key="disease").set_value(disease).run()
    click(at, example)
    click(at, "Predict")
    assert not at.exception
    text = html_text(at)
    assert f'<div class="outcome">{expected}</div>' in text
    assert "Model-estimated probability" in text


def test_diabetes_missing_fields_show_error():
    at = run_app()
    click(at, "Predict")
    assert at.error, "expected a validation error"
    assert "Age (years) is required" in at.error[0].value


def test_evaluation_and_data_pages_render():
    at = run_app()
    at.radio(key="page").set_value("Model evaluation").run()
    assert not at.exception
    assert at.title[0].value == "Model evaluation"
    assert "Reading the comparison" in html_text(at)
    at.radio(key="page").set_value("Data and method").run()
    assert not at.exception
    assert at.title[0].value == "Data and method"
