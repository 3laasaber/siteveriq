---
name: academic-health-project
description: Rebuild and verify a university machine learning health prediction project with Streamlit, an editable academic PowerPoint, and a polished PDF report, using the original notebook as evidence.
---
# Academic Health Project

## Evidence and reproducibility
- Read the entire Untitled34.ipynb, including saved outputs, data sources, feature names, labels, preprocessing, split parameters, and evaluation results. Preserve the original notebook unchanged.
- Use Logistic Regression for diabetes and Decision Tree for kidney disease as assigned. Use the exact original datasets and verify their source and feature schema. Do not substitute a different diabetes dataset. Do not fabricate results, screenshots, team names, references, or training claims.
- Train and save full preprocessing-plus-classifier pipelines using joblib. Fit all imputation, encoding and scaling on training data only. Retain original split settings where appropriate. Explain any methodological changes and their effects. Distinguish saved notebook results from newly reproduced results; derive charts and report metrics from a shared generated metrics file, including accuracy, precision, recall, F1, ROC AUC, confusion matrix and test sample count where supported. Evaluate each disease on its own test set; avoid claims of algorithm superiority across different datasets.
- Save data locally when licensing permits and implement a reproducible fetch path. Record dependencies and random seed. Fail clearly if datasets cannot be obtained; never silently train on synthetic data for final results.

## Streamlit app
- Build a real, attractive, responsive app with a restrained medical visual identity, clear typography, navy/teal accents, generous whitespace, and accessible labels. No BuildX branding.
- Include disease selector, correctly typed and labeled fields based on actual training features, Predict button, separate results, model evaluation page and bar charts. Offer clearly labeled example input presets, not patient records. Display positive/negative model output rather than invented clinical risk scores. If showing model probability, label it as model-estimated probability, not a validated clinical risk.
- Keep a short, ordinary note near prediction output: 'For educational use; not a medical diagnosis.' Do not remove essential limitations. No real patient data, accounts, external data submission or unnecessary storage.
- Test both model prediction paths, invalid input handling, missing artifacts, and Streamlit startup. Capture actual screenshots after running the app, preferably using Playwright or a local browser. Fix failures before delivery.

## Editable PowerPoint
- Use the installed official pptx skill and available design tools. Create 8 editable slides, 16:9. Use a cohesive white/navy/teal editorial layout with a strong title hierarchy, varied compositions, readable fonts and native editable shapes/charts. Avoid repeated grids, gradients, excessive icons, decorative filler, tiny text, fake UI and overly dense paragraphs.
- Slide order: 1 Project title & team; 2 Problem definition; 3 Objectives; 4 Datasets; 5 Data preprocessing; 6 Machine learning algorithms; 7 Results & comparison; 8 Conclusion & future work. Include real interface screenshots where they fit and actual metrics visualizations. Add speaker notes for a short oral explanation if supported. Use editable blank fields for unknown team names; don't invent affiliations.
- Render every slide to images using the pptx skill tools or LibreOffice. Inspect the montage and individual slides for overlaps, clipping, readability, consistent alignment, visual hierarchy and charts. Iterate until visually sound. Deliver PPTX, not just an outline or a flat image deck.

## PDF report
- Use the official docx and pdf skills. Produce a well-typeset A4 report, with an editable DOCX source as an extra, around 7–10 pages if the evidence warrants it. Do not pad to hit a target. Cover page, contents, Introduction, Problem Definition, Dataset Description, Data Preprocessing, Model Building, Model Evaluation, Results, Conclusion, References. Use accurate captions, actual figures and screenshots, page numbers, consistent headers and restrained accent color. Keep table rows readable and avoid awkward page breaks.
- Natural, concise academic English appropriate for an undergraduate who can explain the work. Avoid empty boilerplate, generic promotional adjectives, canned assistant messages, process narration, and tool branding. Do not add claims of human authorship or hide required disclosures; follow course rules. Keep scientific limitations clear and concise.
- Export PDF, render all pages and inspect them for text overflow, pagination, chart readability and consistent formatting. Correct flaws and export again.

## Delivery and verification
- Deliver datasets/, models/, preprocessing.py, train_models.py, app.py, requirements.txt, README.md, Report.pdf, Report.docx, Presentation.pptx, metrics.json, screenshots/ and tests/ as appropriate. Keep all source scripts needed to reproduce deliverables. No secrets, venv, caches or unnecessary files in final ZIP.
- Run real training, automated smoke tests and browser validation. Verify final files exist, open correctly, and contain consistent metrics and no prohibited branding. Do not claim success for steps not performed. Record real blockers in README or handoff, not distracting boilerplate in the slides. If unknown names are required, leave them editable and flag them in handoff.
