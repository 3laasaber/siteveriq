"""Check that the report and slides exist, open, and quote the numbers in metrics.json."""
import json
import re
import zipfile
from pathlib import Path

import pytest
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
METRICS = json.loads((ROOT / "metrics.json").read_text())


def xml_text(path: Path, prefix: str) -> str:
    with zipfile.ZipFile(path) as z:
        parts = [z.read(n).decode("utf8") for n in z.namelist() if n.startswith(prefix) and n.endswith(".xml")]
    return re.sub(r"<[^>]+>", "", " ".join(parts))


@pytest.fixture(scope="module")
def texts():
    return {
        "pdf": " ".join(p.extract_text() for p in PdfReader(str(ROOT / "Report.pdf")).pages),
        "docx": xml_text(ROOT / "Report.docx", "word/"),
        "pptx": xml_text(ROOT / "Presentation.pptx", "ppt/"),
    }


def expected_numbers():
    d, k = METRICS["diabetes"]["metrics"], METRICS["kidney"]["metrics"]
    return [f"{d['accuracy']:.3f}", f"{d['recall']:.3f}", f"{d['roc_auc']:.3f}",
            f"{k['accuracy']:.3f}", f"{k['precision']:.3f}", f"{k['roc_auc']:.3f}"]


def test_files_present():
    for name in ["Report.pdf", "Report.docx", "Presentation.pptx", "Presentation.pdf", "metrics.json",
                 "models/diabetes_model.joblib", "models/kidney_model.joblib",
                 "datasets/diabetes_raw.csv", "datasets/kidney_raw.csv"]:
        assert (ROOT / name).exists(), name


def test_presentation_has_eight_slides():
    with zipfile.ZipFile(ROOT / "Presentation.pptx") as z:
        slides = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        notes = [n for n in z.namelist() if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n)]
    assert len(slides) == 8
    assert len(notes) == 8
    assert len(PdfReader(str(ROOT / "Presentation.pdf")).pages) == 8


def test_presentation_lists_team():
    text = xml_text(ROOT / "Presentation.pptx", "ppt/slides/slide1.xml")
    for student_id in ["8241188", "8241136", "8241152", "8241514", "8241186"]:
        assert student_id in text
    assert "[" not in text   # no unfilled placeholders left on the title slide


@pytest.mark.parametrize("kind", ["pdf", "docx", "pptx"])
def test_metrics_quoted(texts, kind):
    for number in expected_numbers():
        assert number in texts[kind], (kind, number)


@pytest.mark.parametrize("kind", ["pdf", "docx", "pptx"])
def test_no_prohibited_text(texts, kind):
    lowered = texts[kind].lower()
    for word in ["buildx", "lorem", "ipsum", "todo"]:
        assert word not in lowered, (kind, word)


def test_report_page_count():
    assert 8 <= len(PdfReader(str(ROOT / "Report.pdf")).pages) <= 13
