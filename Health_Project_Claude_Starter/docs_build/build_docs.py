"""Build Report.docx, Report.pdf, Presentation.pptx and Presentation.pdf from metrics.json and figures/.

Run from the project root after train_models.py and make_figures.py:
    python docs_build/build_docs.py
Needs Node.js (with `npm install` run in docs_build/) and LibreOffice.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ENV = dict(os.environ, NODE_PATH=str(HERE / "node_modules"))
SECTIONS = ["Summary", "1 Introduction", "2 Problem Definition", "3 Dataset Description", "4 Data Preprocessing",
            "5 Model Building", "6 Model Evaluation", "7 Results", "8 Conclusion", "References"]


def soffice_cmd() -> list[str]:
    """Prefer the sandbox-safe LibreOffice wrapper when it exists; otherwise plain soffice."""
    wrappers = glob.glob("/root/.claude/skills/synced/*/docx/scripts/office/soffice.py")
    if wrappers:
        return ["/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable, wrappers[0]]
    return [shutil.which("soffice") or shutil.which("libreoffice") or "soffice"]


def to_pdf(doc: Path, outdir: Path) -> Path:
    subprocess.run(soffice_cmd() + ["--headless", "--convert-to", "pdf", "--outdir", str(outdir), str(doc)],
                   check=True, capture_output=True)
    pdf = outdir / (doc.stem + ".pdf")
    if not pdf.exists():
        sys.exit(f"PDF conversion failed for {doc}")
    return pdf


def heading_pages(pdf: Path) -> dict[str, int]:
    pages = [p.extract_text() or "" for p in PdfReader(str(pdf)).pages]
    found: dict[str, int] = {}
    for name in SECTIONS:
        start = 1 if name == "Summary" else 2   # skip the cover (and the contents page for numbered sections)
        pattern = re.compile(rf"^\s*{re.escape(name)}\s*$", re.MULTILINE)
        for i in range(start, len(pages)):
            if pattern.search(pages[i]):
                found[name] = i + 1
                break
    missing = [s for s in SECTIONS if s not in found]
    if missing:
        sys.exit(f"Could not locate headings in PDF: {missing}")
    return found


def build_report() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        subprocess.run(["node", str(HERE / "build_report.js")], check=True, env=ENV)
        pages = heading_pages(to_pdf(ROOT / "Report.docx", tmp))
        (tmp / "pages.json").write_text(json.dumps(pages))
        subprocess.run(["node", str(HERE / "build_report.js"), str(tmp / "pages.json")], check=True, env=ENV)
        pdf = to_pdf(ROOT / "Report.docx", tmp)
        final = heading_pages(pdf)
        if final != pages:
            sys.exit(f"Page numbers moved between passes: {pages} -> {final}")
        shutil.copy(pdf, ROOT / "Report.pdf")
        print("Report.pdf:", len(PdfReader(str(pdf)).pages), "pages; contents:", final)


def build_presentation() -> None:
    subprocess.run(["node", str(HERE / "make_deck_art.js")], check=True, env=ENV)
    subprocess.run(["node", str(HERE / "build_presentation.js")], check=True, env=ENV)
    with tempfile.TemporaryDirectory() as tmp:
        pdf = to_pdf(ROOT / "Presentation.pptx", Path(tmp))
        shutil.copy(pdf, ROOT / "Presentation.pdf")
        print("Presentation.pdf:", len(PdfReader(str(pdf)).pages), "slides")


if __name__ == "__main__":
    build_report()
    build_presentation()
