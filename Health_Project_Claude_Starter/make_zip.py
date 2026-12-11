"""Package the final deliverables into Health_Prediction_Project.zip (no venv, caches or node_modules)."""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "Health_Prediction_Project.zip"
INCLUDE = ["README.md", "requirements.txt", "Untitled34.ipynb", "fetch_data.py", "preprocessing.py",
           "train_models.py", "make_figures.py", "health_model.py", "app.py", "metrics.json",
           "Report.pdf", "Report.docx", "Presentation.pptx", "Presentation.pdf", ".streamlit/config.toml",
           "docs_build/build_docs.py", "docs_build/build_report.js", "docs_build/build_presentation.js",
           "docs_build/package.json", "docs_build/package-lock.json"]
FOLDERS = ["datasets", "models", "figures", "screenshots", "tests"]
SKIP = {"__pycache__", ".pytest_cache"}

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for name in INCLUDE:
        z.write(ROOT / name, f"Health_Prediction_Project/{name}")
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and not SKIP & set(path.parts):
                z.write(path, f"Health_Prediction_Project/{path.relative_to(ROOT)}")
print(f"wrote {OUT.name}: {OUT.stat().st_size / 1e6:.1f} MB")
