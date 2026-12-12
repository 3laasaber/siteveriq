# Diabetes and Chronic Kidney Disease Prediction

University machine learning project. A **Logistic Regression** model predicts early-stage diabetes and a **Decision
Tree** predicts chronic kidney disease (CKD). Both are trained on public UCI datasets and served through a
Streamlit app. The original notebook, `Untitled34.ipynb`, is kept unchanged and is the starting point for all code.

For educational use; not a medical diagnosis.

## Results (held-out 20% test split, `random_state = 11`)

| Metric | Diabetes · Logistic Regression | Kidney · Decision Tree |
|---|---|---|
| Test records (positive / negative) | 51 (35 / 16) | 80 (50 / 30) |
| Accuracy | 0.922 | 0.963 |
| Precision | 0.919 | 0.943 |
| Recall | 0.971 | 1.000 |
| F1-score | 0.944 | 0.971 |
| ROC AUC | 0.975 | 0.950 |
| TN / FP / FN / TP | 13 / 3 / 1 / 34 | 27 / 3 / 0 / 50 |
| 5-fold CV on training split | 0.845 ± 0.048 | 0.972 ± 0.018 |

These numbers match the outputs saved in the notebook exactly. The two models use different datasets, so the table
does not rank the algorithms. Every figure, the app, the report and the slides read their values from `metrics.json`.

**One change from the notebook.** The notebook filled missing kidney values using all 400 rows before splitting, which
leaks test information into training. Here, imputation is fitted on the training split only, inside the pipeline.
`train_models.py` also re-runs the notebook's procedure (stored as `kidney.notebook_protocol` in `metrics.json`).
Both procedures give the same results on this split.

## Contents

| Path | What it is |
|---|---|
| `fetch_data.py` | Downloads UCI datasets 529 and 336 into `datasets/`. Stops with an error if the download fails; no substitute data is used. |
| `preprocessing.py` | Cleaning rules, feature schema and the preprocessing pipelines |
| `train_models.py` | Trains, evaluates and saves both pipelines to `models/`, and writes `metrics.json` |
| `make_figures.py` | Builds the charts in `figures/` from `metrics.json`, and crops the app screenshots |
| `figures/deck/` | Illustrations drawn in code for the slides (`docs_build/make_deck_art.js`); the dataset dot grids use the real record counts |
| `health_model.py` | Model loading, input validation and prediction, used by the app and the tests |
| `app.py` | Streamlit app: prediction pages, model evaluation and data notes |
| `tests/` | 38 pytest checks: data shapes, notebook reproduction, both prediction paths, invalid input, missing model files, the running app, and consistency of the documents |
| `Report.pdf`, `Report.docx` | 12-page A4 academic report (the DOCX is the editable source) |
| `Presentation.pptx`, `Presentation.pdf` | 8 editable 16:9 slides with speaker notes, built from `metrics.json`: confusion matrices, ROC curves, the trained tree and the real coefficients are drawn as editable shapes and charts. The PDF is a rendered copy. |
| `screenshots/` | Screenshots of the running app, taken with Playwright |
| `docs_build/` | Scripts that generate the report and the slides |

## How to run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python fetch_data.py          # only needed if datasets/ is empty
python train_models.py        # writes models/ and metrics.json
python -m pytest -q           # 38 tests
streamlit run app.py          # open http://localhost:8501
```

Rebuild the figures and documents (needs Node.js 18+ and LibreOffice):

```bash
python make_figures.py
(cd docs_build && npm install)
python docs_build/build_docs.py   # Report.docx/.pdf, Presentation.pptx/.pdf
python make_zip.py
```

## Verification

- Training and evaluation ran end to end and reproduced the notebook's saved metrics exactly.
- Automated tests: 38 passed. They cover both prediction paths, validation errors, blank kidney fields, missing model
  files, Streamlit start-up on all three pages, and the metrics quoted in the PDF, DOCX and PPTX.
- The app was run locally and driven in Chromium with Playwright. Diabetes and kidney predictions, the validation
  message, the evaluation page and the mobile layout were captured and checked; no browser console errors appeared.
- Every slide and report page was rendered with LibreOffice and inspected. The PPTX and DOCX pass Office schema validation.

## Before submission

- Replace the bracketed fields with real details: team names, student IDs, course, supervisor and date. They appear on
  the report cover and on slide 1.
- Add any declaration or AI-use statement your course requires. None has been added, because the rules were not available.
- The documents use Cambria and Calibri, which come with Microsoft Office. The app loads Inter and Source Serif 4 from
  Google Fonts and falls back to system fonts when offline.

## Data and licence

- Early Stage Diabetes Risk Prediction, UCI Machine Learning Repository, id 529 (CC BY 4.0).
- Chronic Kidney Disease, UCI Machine Learning Repository, id 336 (CC BY 4.0).

The app does not store or send anything a user types.
