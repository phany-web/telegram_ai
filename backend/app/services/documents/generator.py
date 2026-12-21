"""AI-powered document generator for Word (.docx), PDF (.pdf), Excel (.xlsx), and PowerPoint (.pptx)."""

from __future__ import annotations

import io
import json
import re
from contextlib import suppress
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import docx
import openpyxl
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches as DocxInches
from docx.shared import Pt, RGBColor
from fpdf import FPDF
from fpdf.fonts import FontFace
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.dml.color import RGBColor as PptxRGBColor
from pptx.util import Inches
from pptx.util import Pt as PptxPt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AIModel, User
from app.models.enums import MessageRole, RequestType
from app.repositories.conversations import ConversationRepository
from app.services.ai.router import AIRouter
from app.services.ai.types import ChatMessage


class OutputFileFormat(StrEnum):
    DOCX = "docx"
    PDF = "pdf"
    XLSX = "xlsx"
    PPTX = "pptx"


_MIME_BY_FORMAT: dict[OutputFileFormat, str] = {
    OutputFileFormat.DOCX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    OutputFileFormat.PDF: "application/pdf",
    OutputFileFormat.XLSX: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    OutputFileFormat.PPTX: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}

_LABEL_BY_FORMAT: dict[OutputFileFormat, str] = {
    OutputFileFormat.DOCX: "Word (.docx)",
    OutputFileFormat.PDF: "PDF (.pdf)",
    OutputFileFormat.XLSX: "Excel (.xlsx)",
    OutputFileFormat.PPTX: "PowerPoint (.pptx)",
}

# Action verbs (English + Khmer) that indicate the user wants a file generated.
_CREATE_INTENT_RE = re.compile(
    r"(\b(create|make|generate|export|build|prepare|produce|convert|turn|save|give\s+me|write)\b|បង្កើត|ធ្វើ|សរសេរ|បម្លែង)",
    re.IGNORECASE,
)

# Format keywords ordered from most specific to general.
_FORMAT_PATTERNS: list[tuple[OutputFileFormat, re.Pattern[str]]] = [
    (
        OutputFileFormat.PPTX,
        re.compile(
            r"\b(power\s*point|pptx|ppt|slides?|slide\s*deck|presentation)\b",
            re.IGNORECASE,
        ),
    ),
    (
        OutputFileFormat.XLSX,
        re.compile(
            r"\b(excel|excell|xlsx|xls|spreadsheet|worksheet)\b",
            re.IGNORECASE,
        ),
    ),
    (
        OutputFileFormat.DOCX,
        re.compile(
            r"\b(word\s*(doc|document|file)?|ms\s*word|docx)\b",
            re.IGNORECASE,
        ),
    ),
    (
        OutputFileFormat.PDF,
        re.compile(r"\b(pdf)\b", re.IGNORECASE),
    ),
]


def detect_requested_file_format(text: str) -> OutputFileFormat | None:
    """Return the requested OutputFileFormat if the user asks to create/export a file, else None."""
    cleaned = text.strip()
    if not cleaned:
        return None
    if not _CREATE_INTENT_RE.search(cleaned):
        return None
    for fmt, pattern in _FORMAT_PATTERNS:
        if pattern.search(cleaned):
            return fmt
    return None


def _slugify_filename(title: str, fmt: OutputFileFormat) -> str:
    ascii_title = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_").lower()
    stem = (ascii_title[:48] or "academic_document").strip("_") or "academic_document"
    return f"{stem}.{fmt.value}"


def _extract_json_object(raw: str) -> dict[str, Any]:
    """Parse a JSON object from an LLM reply, tolerating ```json fences or extra prose."""
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {}


_KHMER_RE = re.compile(r"[\u1780-\u17FF]")

_KHMER_FONT_CANDIDATES: tuple[Path, ...] = (
    Path("/usr/share/fonts/truetype/khmeros/KhmerOSbattambang.ttf"),
    Path("/usr/share/fonts/truetype/khmeros/KhmerOSsiemreap.ttf"),
    Path("/usr/share/fonts/truetype/khmeros/KhmerOS.ttf"),
    Path("/usr/share/fonts/truetype/khmeros/KhmerOSsys.ttf"),
    Path("C:/Windows/Fonts/KhmerOSbattambang.ttf"),
    Path("C:/Windows/Fonts/KhmerOSsiemreap.ttf"),
    Path("C:/Windows/Fonts/KhmerOS.ttf"),
    Path("C:/Windows/Fonts/KhmerUI.ttf"),
    Path("C:/Windows/Fonts/LeelawUI.ttf"),
)


def _find_khmer_font() -> Path | None:
    for path in _KHMER_FONT_CANDIDATES:
        if path.is_file():
            return path
    return None


def _spec_has_khmer(spec: dict[str, Any]) -> bool:
    return bool(_KHMER_RE.search(json.dumps(spec, ensure_ascii=False)))


def _safe_pdf_text(text: str) -> str:
    """Replace characters unsupported by Helvetica/Latin-1 so PDF generation never crashes."""
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u2026": "...",
        "\u2192": "->",
        "\u2190": "<-",
        "\u00a0": " ",
    }
    out = text
    for old, new in replacements.items():
        out = out.replace(old, new)
    return out.encode("latin-1", errors="replace").decode("latin-1")


# --- Document builders --------------------------------------------------------


def _set_docx_run_font(
    run: Any,
    font_name: str,
    size_pt: float,
    *,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor | None = None,
) -> None:
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color
    r_pr = run._r.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.append(r_fonts)
    r_fonts.set(qn("w:ascii"), font_name)
    r_fonts.set(qn("w:hAnsi"), font_name)
    r_fonts.set(qn("w:cs"), font_name)


def _shade_docx_cell(cell: Any, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def build_docx_bytes(spec: dict[str, Any]) -> bytes:
    doc = docx.Document()
    has_khmer = _spec_has_khmer(spec)
    font_name = "Khmer OS Siemreap" if has_khmer else "Calibri"
    body_size = 10.5 if has_khmer else 11.0
    navy = RGBColor(0x1B, 0x36, 0x5D)
    slate = RGBColor(0x55, 0x60, 0x70)
    dark = RGBColor(0x22, 0x22, 0x22)
    white = RGBColor(0xFF, 0xFF, 0xFF)

    for section in doc.sections:
        section.top_margin = DocxInches(0.85)
        section.bottom_margin = DocxInches(0.85)
        section.left_margin = DocxInches(0.85)
        section.right_margin = DocxInches(0.85)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(body_size)

    title = str(spec.get("title") or "Academic Document").strip()
    subtitle = str(spec.get("subtitle") or "").strip()

    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_after = Pt(4)
    title_size = 18.0 if len(title) > 55 else 20.0
    _set_docx_run_font(title_p.add_run(title), font_name, title_size, bold=True, color=navy)

    if subtitle:
        sub_p = doc.add_paragraph()
        sub_p.paragraph_format.space_after = Pt(10)
        _set_docx_run_font(sub_p.add_run(subtitle), font_name, 11.0, italic=True, color=slate)

    sections = spec.get("sections") or []
    for sec in sections:
        if not isinstance(sec, dict):
            continue
        heading = str(sec.get("heading") or "").strip()
        if heading:
            h_p = doc.add_paragraph()
            h_p.paragraph_format.space_before = Pt(12)
            h_p.paragraph_format.space_after = Pt(4)
            _set_docx_run_font(h_p.add_run(heading), font_name, 13.5, bold=True, color=navy)
        for para in sec.get("paragraphs") or []:
            p_text = str(para).strip()
            if p_text:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(6)
                p.paragraph_format.line_spacing = 1.25
                _set_docx_run_font(p.add_run(p_text), font_name, body_size, color=dark)
        for bullet in sec.get("bullets") or []:
            b_text = str(bullet).strip()
            if b_text:
                bp = doc.add_paragraph(style="List Bullet")
                bp.paragraph_format.space_after = Pt(3)
                bp.paragraph_format.line_spacing = 1.2
                _set_docx_run_font(bp.add_run(b_text), font_name, body_size, color=dark)

    tables = spec.get("tables") or []
    for tbl_spec in tables:
        if not isinstance(tbl_spec, dict):
            continue
        headers = [str(h) for h in (tbl_spec.get("headers") or [])]
        rows = tbl_spec.get("rows") or []
        if not headers:
            continue
        tbl_title = str(tbl_spec.get("title") or "").strip()
        if tbl_title:
            tp = doc.add_paragraph()
            tp.paragraph_format.space_before = Pt(10)
            tp.paragraph_format.space_after = Pt(4)
            _set_docx_run_font(tp.add_run(tbl_title), font_name, 12.0, bold=True, color=navy)
        table = doc.add_table(rows=1, cols=len(headers))
        table.style = "Table Grid"
        table.autofit = True
        for idx, h in enumerate(headers):
            cell = table.rows[0].cells[idx]
            cell.text = ""
            _shade_docx_cell(cell, "1B365D")
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            _set_docx_run_font(p.add_run(h), font_name, 10.0, bold=True, color=white)
        for r_idx, row in enumerate(rows):
            if not isinstance(row, list):
                continue
            r_cells = table.add_row().cells
            for idx in range(len(headers)):
                cell = r_cells[idx]
                cell.text = ""
                if r_idx % 2 == 1:
                    _shade_docx_cell(cell, "F2F5F9")
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(2)
                val = str(row[idx]) if idx < len(row) else ""
                _set_docx_run_font(p.add_run(val), font_name, 9.5, color=dark)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_pdf_bytes(spec: dict[str, Any]) -> bytes:
    pdf = FPDF()
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    use_khmer_font = False
    if _spec_has_khmer(spec):
        khmer_font = _find_khmer_font()
        if khmer_font is not None:
            pdf.add_font("Khmer", "", str(khmer_font))
            pdf.add_font("Khmer", "B", str(khmer_font))
            pdf.add_font("Khmer", "I", str(khmer_font))
            with suppress(Exception):
                pdf.set_text_shaping(True)
            use_khmer_font = True

    font_family = "Khmer" if use_khmer_font else "Helvetica"
    body_size = 10.5 if use_khmer_font else 11.0
    body_lh = 6.8 if use_khmer_font else 6.0
    heading_size = 12.5 if use_khmer_font else 13.0

    def _clean(value: str) -> str:
        return value if use_khmer_font else _safe_pdf_text(value)

    title = _clean(str(spec.get("title") or "Academic Document").strip())
    subtitle = _clean(str(spec.get("subtitle") or "").strip())

    # Title banner with adaptive font size
    title_size = 14.5 if len(title) > 55 else (16.0 if use_khmer_font else 17.5)
    pdf.set_fill_color(27, 54, 93)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(font_family, "B", title_size)
    pdf.multi_cell(pdf.epw, 10, title, fill=True, new_x="LMARGIN", new_y="NEXT")
    if subtitle:
        pdf.set_fill_color(240, 244, 248)
        pdf.set_text_color(70, 80, 95)
        pdf.set_font(font_family, "I", 10.0 if use_khmer_font else 10.5)
        pdf.multi_cell(pdf.epw, 6.8, subtitle, fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    pdf.set_text_color(30, 30, 30)
    for sec in spec.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        heading = _clean(str(sec.get("heading") or "").strip())
        if heading:
            pdf.set_text_color(27, 54, 93)
            pdf.set_font(font_family, "B", heading_size)
            pdf.multi_cell(pdf.epw, 7.8, heading, new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(30, 30, 30)
        pdf.set_font(font_family, "", body_size)
        for para in sec.get("paragraphs") or []:
            p_text = _clean(str(para).strip())
            if p_text:
                pdf.multi_cell(pdf.epw, body_lh, p_text, new_x="LMARGIN", new_y="NEXT")
                pdf.ln(2)
        for bullet in sec.get("bullets") or []:
            b_text = _clean(str(bullet).strip())
            if b_text:
                pdf.multi_cell(pdf.epw, body_lh, f"  * {b_text}", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    for tbl_spec in spec.get("tables") or []:
        if not isinstance(tbl_spec, dict):
            continue
        headers = [_clean(str(h)) for h in (tbl_spec.get("headers") or [])]
        rows = tbl_spec.get("rows") or []
        if not headers:
            continue
        tbl_title = _clean(str(tbl_spec.get("title") or "").strip())
        if tbl_title:
            pdf.set_text_color(27, 54, 93)
            pdf.set_font(font_family, "B", 11.5)
            pdf.multi_cell(pdf.epw, 7, tbl_title, new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(30, 30, 30)
        table_font_size = 9.0 if len(headers) >= 4 else 9.5
        pdf.set_font(font_family, "", table_font_size)
        header_style = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=(27, 54, 93))
        with pdf.table(
            headings_style=header_style,
            cell_fill_color=(245, 247, 250),
            cell_fill_mode="ROWS",
            line_height=pdf.font_size * 1.6,
            padding=2,
        ) as table:
            hdr_row = table.row()
            for h in headers:
                hdr_row.cell(h)
            for row in rows:
                if not isinstance(row, list):
                    continue
                data_row = table.row()
                for idx in range(len(headers)):
                    val = _clean(str(row[idx])) if idx < len(row) else ""
                    data_row.cell(val)
        pdf.ln(3)

    return bytes(pdf.output())


def build_xlsx_bytes(spec: dict[str, Any]) -> bytes:
    wb = openpyxl.Workbook()
    has_khmer = _spec_has_khmer(spec)
    font_name = "Khmer OS Battambang" if has_khmer else "Calibri"
    sheets = spec.get("sheets") or []
    if not sheets:
        sheets = [
            {
                "name": "Sheet1",
                "headers": ["Topic", "Details"],
                "rows": [[str(spec.get("title") or "Academic Data"), "Generated by Academic AI Tutor"]],
            }
        ]

    header_fill = PatternFill(start_color="1B365D", end_color="1B365D", fill_type="solid")
    zebra_fill = PatternFill(start_color="F2F5F9", end_color="F2F5F9", fill_type="solid")
    header_font = Font(name=font_name, bold=True, color="FFFFFF", size=11)
    body_font = Font(name=font_name, size=10.5)
    thin = Side(border_style="thin", color="D0D7DE")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for s_idx, sheet_spec in enumerate(sheets):
        if not isinstance(sheet_spec, dict):
            continue
        raw_name = str(sheet_spec.get("name") or f"Sheet{s_idx + 1}").strip()
        safe_name = re.sub(r"[:\\/?*\[\]]", "_", raw_name)[:31] or f"Sheet{s_idx + 1}"
        ws = wb.active if s_idx == 0 else wb.create_sheet(title=safe_name)
        ws.title = safe_name

        headers = [str(h) for h in (sheet_spec.get("headers") or [])]
        rows = sheet_spec.get("rows") or []

        if headers:
            ws.append(headers)
            ws.row_dimensions[1].height = 28
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                cell.border = border
            ws.freeze_panes = "A2"

        for r_offset, row in enumerate(rows):
            if not isinstance(row, list):
                continue
            ws.append(row)
            excel_row = (2 if headers else 1) + r_offset
            for col_idx in range(1, max(len(headers), len(row)) + 1):
                cell = ws.cell(row=excel_row, column=col_idx)
                cell.font = body_font
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.border = border
                if r_offset % 2 == 1:
                    cell.fill = zebra_fill

        # Auto-fit column widths first
        col_widths: dict[int, int] = {}
        for col_idx in range(1, ws.max_column + 1):
            max_len = 14
            for row_idx in range(1, ws.max_row + 1):
                val = ws.cell(row=row_idx, column=col_idx).value
                if val is not None:
                    longest_line = max((len(line) for line in str(val).splitlines()), default=0)
                    max_len = max(max_len, min(48, longest_line + 5))
            col_widths[col_idx] = max_len
            ws.column_dimensions[get_column_letter(col_idx)].width = max_len

        # Auto-fit body row heights based on wrapped lines so text is never clipped
        start_row = 2 if headers else 1
        line_pt = 18 if has_khmer else 15.5
        for row_idx in range(start_row, ws.max_row + 1):
            max_lines = 1
            for col_idx in range(1, ws.max_column + 1):
                val = ws.cell(row=row_idx, column=col_idx).value
                if val is None:
                    continue
                width = max(10, col_widths.get(col_idx, 20) - 3)
                lines = sum(max(1, (len(line) + width - 1) // width) for line in str(val).splitlines())
                max_lines = max(max_lines, lines)
            ws.row_dimensions[row_idx].height = max(22, min(180, max_lines * line_pt + 8))

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _best_fit_slide_bullet_size(bullets: list[str], *, has_khmer: bool) -> float:
    total_chars = sum(len(b) for b in bullets)
    count = len(bullets)
    if count <= 4 and total_chars <= 260:
        size = 20.0
    elif count <= 6 and total_chars <= 460:
        size = 17.0
    elif count <= 8 and total_chars <= 680:
        size = 14.5
    else:
        size = 13.0
    return size - 1.0 if has_khmer else size


def build_pptx_bytes(spec: dict[str, Any]) -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    has_khmer = _spec_has_khmer(spec)
    font_name = "Khmer OS Battambang" if has_khmer else "Calibri"

    navy = PptxRGBColor(0x1B, 0x36, 0x5D)
    accent = PptxRGBColor(0x2E, 0x86, 0xAB)
    dark_text = PptxRGBColor(0x22, 0x22, 0x22)
    white = PptxRGBColor(0xFF, 0xFF, 0xFF)
    light_sub = PptxRGBColor(0xD8, 0xE2, 0xEF)

    title = str(spec.get("title") or "Academic Presentation").strip()
    subtitle = str(spec.get("subtitle") or "Prepared with Academic English AI Tutor").strip()

    # Slide 1: Styled Title Slide with adaptive best-fit font size
    blank_layout = prs.slide_layouts[6]
    cover = prs.slides.add_slide(blank_layout)
    bg = cover.shapes.add_shape(1, Inches(0), Inches(0), prs.slide_width, prs.slide_height)
    bg.fill.solid()
    bg.fill.fore_color.rgb = navy
    bg.line.fill.background()

    bar = cover.shapes.add_shape(1, Inches(0.8), Inches(4.5), Inches(2.5), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = accent
    bar.line.fill.background()

    cover_title_size = 26 if len(title) > 80 else (32 if len(title) > 45 else 38)
    t_box = cover.shapes.add_textbox(Inches(0.8), Inches(1.7), Inches(11.7), Inches(2.6))
    tf = t_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.name = font_name
    p.font.size = PptxPt(cover_title_size)
    p.font.bold = True
    p.font.color.rgb = white

    cover_sub_size = 15 if len(subtitle) > 85 else 19
    s_box = cover.shapes.add_textbox(Inches(0.8), Inches(4.8), Inches(11.7), Inches(1.4))
    sf = s_box.text_frame
    sf.word_wrap = True
    sp = sf.paragraphs[0]
    sp.text = subtitle
    sp.font.name = font_name
    sp.font.size = PptxPt(cover_sub_size)
    sp.font.color.rgb = light_sub

    # Content Slides
    slides = spec.get("slides") or []
    for slide_spec in slides:
        if not isinstance(slide_spec, dict):
            continue
        slide = prs.slides.add_slide(blank_layout)

        # Header banner
        hdr = slide.shapes.add_shape(1, Inches(0), Inches(0), prs.slide_width, Inches(1.25))
        hdr.fill.solid()
        hdr.fill.fore_color.rgb = navy
        hdr.line.fill.background()

        slide_title = str(slide_spec.get("title") or "Key Points").strip()
        hdr_size = 19 if len(slide_title) > 70 else (22 if len(slide_title) > 45 else 26)
        h_box = slide.shapes.add_textbox(Inches(0.7), Inches(0.22), Inches(11.9), Inches(0.85))
        hf = h_box.text_frame
        hf.word_wrap = True
        hp = hf.paragraphs[0]
        hp.text = slide_title
        hp.font.name = font_name
        hp.font.size = PptxPt(hdr_size)
        hp.font.bold = True
        hp.font.color.rgb = white

        # Bullets with adaptive best-fit font size & spacing
        b_box = slide.shapes.add_textbox(Inches(0.8), Inches(1.55), Inches(11.7), Inches(5.45))
        bf = b_box.text_frame
        bf.word_wrap = True
        bullets = [str(b).strip() for b in (slide_spec.get("bullets") or []) if str(b).strip()]
        bullet_size = _best_fit_slide_bullet_size(bullets, has_khmer=has_khmer)
        bullet_space = 8 if bullet_size <= 15 else 12
        for b_idx, bullet in enumerate(bullets):
            bp = bf.paragraphs[0] if b_idx == 0 else bf.add_paragraph()
            bp.text = f"•  {bullet}"
            bp.font.name = font_name
            bp.font.size = PptxPt(bullet_size)
            bp.font.color.rgb = dark_text
            bp.space_after = PptxPt(bullet_space)

        notes = str(slide_spec.get("notes") or "").strip()
        if notes:
            slide.notes_slide.notes_text_frame.text = notes

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# --- AI-powered service -------------------------------------------------------

_SCHEMA_PROMPTS: dict[OutputFileFormat, str] = {
    OutputFileFormat.DOCX: (
        "Return ONLY valid JSON (no extra commentary) with this exact structure:\n"
        '{"title": "Document Title", "subtitle": "Optional subtitle", '
        '"sections": [{"heading": "Section Heading", "paragraphs": ["Paragraph 1"], '
        '"bullets": ["Key point 1"]}], '
        '"tables": [{"title": "Optional table title", "headers": ["Col 1", "Col 2"], '
        '"rows": [["Val 1", "Val 2"]]}]}'
    ),
    OutputFileFormat.PDF: (
        "Return ONLY valid JSON (no extra commentary) with this exact structure (keep the same "
        "language as the user's conversation — English, Khmer, or bilingual):\n"
        '{"title": "Document Title", "subtitle": "Optional subtitle", '
        '"sections": [{"heading": "Section Heading", "paragraphs": ["Paragraph 1"], '
        '"bullets": ["Key point 1"]}], '
        '"tables": [{"title": "Optional table title", "headers": ["Col 1", "Col 2"], '
        '"rows": [["Val 1", "Val 2"]]}]}'
    ),
    OutputFileFormat.XLSX: (
        "Return ONLY valid JSON (no extra commentary) with this exact structure:\n"
        '{"title": "Workbook Title", "sheets": [{"name": "Sheet1", '
        '"headers": ["Column 1", "Column 2", "Column 3"], '
        '"rows": [["Row 1 Col 1", "Row 1 Col 2", "Row 1 Col 3"]]}]}'
    ),
    OutputFileFormat.PPTX: (
        "Return ONLY valid JSON (no extra commentary) for a clear, academic 5-8 slide deck:\n"
        '{"title": "Presentation Title", "subtitle": "Subtitle or Presenter", '
        '"slides": [{"title": "Slide Heading", "bullets": ["Concise point 1", "Concise point 2"], '
        '"notes": "Optional speaker notes"}]}'
    ),
}


@dataclass(slots=True)
class GeneratedFile:
    filename: str
    mime_type: str
    data: bytes
    file_format: OutputFileFormat
    title: str
    model: AIModel
    used_fallback: bool

    @property
    def format_label(self) -> str:
        return _LABEL_BY_FORMAT[self.file_format]


class FileGenerationService:
    def __init__(self, db: AsyncSession, router: AIRouter | None = None) -> None:
        self.db = db
        self.router = router or AIRouter(db)
        self.conversations = ConversationRepository(db)

    async def generate_from_prompt(
        self,
        user: User,
        prompt: str,
        *,
        file_format: OutputFileFormat,
        conversation_id: int | None = None,
    ) -> GeneratedFile:
        cleaned = prompt.strip()
        max_chars = get_settings().max_chat_input_chars
        if len(cleaned) > max_chars:
            cleaned = cleaned[:max_chars]

        messages: list[ChatMessage] = []
        conv = await self.conversations.get(user.id, conversation_id) if conversation_id is not None else None
        if conv is None:
            latest, _ = await self.conversations.list_for_user(user.id, limit=1, offset=0)
            if latest:
                conv = latest[0].conversation
        if conv is not None:
            recent = await self.conversations.get_recent_messages(user.id, conv.id, limit=10)
            for msg in recent:
                if msg.role in (MessageRole.USER, MessageRole.ASSISTANT):
                    messages.append(ChatMessage(role=msg.role.value, content=msg.content))
        messages.append(ChatMessage(role=MessageRole.USER, content=cleaned))

        system_prompt = (
            "You are an expert Academic English content creator generating structured data for a "
            f"{_LABEL_BY_FORMAT[file_format]} file. "
            "IMPORTANT: If there are previous messages in this conversation or a replied-to "
            "message, and the user asks to export/create a file from them (e.g., 'create pdf', "
            "'make slides from this', 'export to word'), you MUST faithfully include the EXACT "
            "questions, answers, scripts, explanations, examples, and language (English and/or "
            "Khmer) from the conversation. Do NOT invent a generic or unrelated topic.\n\n"
            f"{_SCHEMA_PROMPTS[file_format]}"
        )
        result = await self.router.generate_text(
            messages,
            request_type=RequestType.DOCUMENT,
            user_id=user.id,
            system_prompt=system_prompt,
        )

        spec = _extract_json_object(result.text)
        if not spec:
            # Graceful fallback if the model returned plain prose instead of JSON.
            spec = {
                "title": "Academic Document",
                "sections": [{"heading": "Content", "paragraphs": [result.text.strip()]}],
                "slides": [{"title": "Overview", "bullets": [result.text.strip()[:300]]}],
                "sheets": [{"name": "Content", "headers": ["Content"], "rows": [[result.text.strip()]]}],
            }

        title = str(spec.get("title") or "Academic Document").strip()
        if file_format == OutputFileFormat.DOCX:
            data = build_docx_bytes(spec)
        elif file_format == OutputFileFormat.PDF:
            data = build_pdf_bytes(spec)
        elif file_format == OutputFileFormat.XLSX:
            data = build_xlsx_bytes(spec)
        else:
            data = build_pptx_bytes(spec)

        return GeneratedFile(
            filename=_slugify_filename(title, file_format),
            mime_type=_MIME_BY_FORMAT[file_format],
            data=data,
            file_format=file_format,
            title=title,
            model=result.model,
            used_fallback=result.used_fallback,
        )
