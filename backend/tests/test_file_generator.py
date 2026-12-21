"""Unit tests for automatic Word, PDF, Excel, and PowerPoint file generation."""

from __future__ import annotations

import io

import docx
import openpyxl
import pypdf
import pytest
from pptx import Presentation

from app.services.documents.generator import (
    OutputFileFormat,
    build_docx_bytes,
    build_pdf_bytes,
    build_pptx_bytes,
    build_xlsx_bytes,
    detect_requested_file_format,
)


@pytest.mark.parametrize(
    ("prompt", "expected"),
    [
        ("Create a Word document about climate change", OutputFileFormat.DOCX),
        ("Please make a docx essay on AI", OutputFileFormat.DOCX),
        ("Generate a PDF study guide for IELTS Task 2", OutputFileFormat.PDF),
        ("បង្កើត pdf សម្រាប់ IELTS Writing", OutputFileFormat.PDF),
        ("Create an excell sheet of Academic Word List", OutputFileFormat.XLSX),
        ("Build an Excel spreadsheet comparing scores", OutputFileFormat.XLSX),
        ("Make a PowerPoint presentation on renewable energy", OutputFileFormat.PPTX),
        ("Create 6 slides about academic hedging", OutputFileFormat.PPTX),
        ("Explain the difference between affect and effect", None),
        ("What does the word 'mitigate' mean?", None),
        ("Check my grammar in this paragraph", None),
    ],
)
def test_detect_requested_file_format(prompt: str, expected: OutputFileFormat | None):
    assert detect_requested_file_format(prompt) == expected


def test_build_docx_bytes_roundtrip():
    spec = {
        "title": "Academic Hedging Guide",
        "subtitle": "IELTS Band 8 Reference",
        "sections": [
            {
                "heading": "Why Hedging Matters",
                "paragraphs": ["Academic claims should be cautious and evidence-based."],
                "bullets": ["Use modal verbs like may or might.", "Avoid absolute statements."],
            }
        ],
        "tables": [
            {
                "title": "Upgrades",
                "headers": ["Informal", "Academic"],
                "rows": [["a lot of", "a substantial proportion of"]],
            }
        ],
    }
    raw = build_docx_bytes(spec)
    parsed = docx.Document(io.BytesIO(raw))
    full_text = "\n".join(p.text for p in parsed.paragraphs)
    assert "Academic Hedging Guide" in full_text
    assert "Why Hedging Matters" in full_text
    assert "Use modal verbs" in full_text
    assert len(parsed.tables) == 1
    assert parsed.tables[0].rows[1].cells[1].text == "a substantial proportion of"


def test_build_pdf_bytes_roundtrip():
    spec = {
        "title": "IELTS Task 2 — Essay Structure",
        "subtitle": "Academic Writing Guide",
        "sections": [
            {
                "heading": "PEEL Paragraph",
                "paragraphs": ["Point, Explanation, Evidence, and Link — keep every paragraph focused."],
                "bullets": ["Thesis → Clear position"],
            }
        ],
        "tables": [
            {
                "title": "Band Criteria",
                "headers": ["Criterion", "Weight"],
                "rows": [["Task Response", "25%"], ["Coherence", "25%"]],
            }
        ],
    }
    raw = build_pdf_bytes(spec)
    assert raw.startswith(b"%PDF")
    reader = pypdf.PdfReader(io.BytesIO(raw))
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "IELTS Task 2" in extracted
    assert "PEEL Paragraph" in extracted
    assert "Task Response" in extracted


def test_build_pdf_bytes_khmer_and_english():
    spec = {
        "title": "គំរូស្គ្រីបណែនាំខ្លួន (Self-Introduction Scripts)",
        "subtitle": "ពេលណែនាំខ្លួននិយាយដូចម្តេច",
        "sections": [
            {
                "heading": "1. Standard Academic Style",
                "paragraphs": [
                    "Good morning, everyone. My name is Dara.",
                    "ប្រែជាខ្មែរ៖ អរុណសួស្តីអ្នកទាំងអស់គ្នា ខ្ញុំឈ្មោះ តារា។",
                ],
                "bullets": ["កុំនិយាយលឿនពេក (Do not speak too fast)"],
            }
        ],
    }
    raw = build_pdf_bytes(spec)
    assert raw.startswith(b"%PDF")
    assert len(raw) > 500


def test_build_xlsx_bytes_roundtrip():
    spec = {
        "title": "Academic Word List",
        "sheets": [
            {
                "name": "AWL Verbs",
                "headers": ["Basic", "Academic", "Example"],
                "rows": [
                    ["show", "demonstrate", "The study demonstrates a clear link."],
                    ["use", "utilize", "Researchers utilized longitudinal data."],
                ],
            }
        ],
    }
    raw = build_xlsx_bytes(spec)
    wb = openpyxl.load_workbook(io.BytesIO(raw))
    assert "AWL Verbs" in wb.sheetnames
    ws = wb["AWL Verbs"]
    assert ws["A1"].value == "Basic"
    assert ws["B2"].value == "demonstrate"
    assert ws["B3"].value == "utilize"


def test_build_pptx_bytes_roundtrip():
    spec = {
        "title": "AI in Higher Education",
        "subtitle": "Academic Seminar",
        "slides": [
            {
                "title": "Introduction",
                "bullets": ["Rapid adoption in universities", "Opportunities and ethical challenges"],
                "notes": "Welcome the audience.",
            },
            {
                "title": "Conclusion",
                "bullets": ["Balanced policy is essential"],
            },
        ],
    }
    raw = build_pptx_bytes(spec)
    prs = Presentation(io.BytesIO(raw))
    # 1 title slide + 2 content slides
    assert len(prs.slides) == 3
    slide_texts = [
        "\n".join(shape.text for shape in slide.shapes if shape.has_text_frame) for slide in prs.slides
    ]
    assert "AI in Higher Education" in slide_texts[0]
    assert "Introduction" in slide_texts[1]
    assert "Rapid adoption in universities" in slide_texts[1]
    assert prs.slides[1].notes_slide.notes_text_frame.text == "Welcome the audience."
