"""Document validation (extension, size, magic bytes), text extraction, chunking, and retrieval."""

from __future__ import annotations

import csv
import io
import math
import re
import zipfile
from collections import Counter
from pathlib import Path

import docx
import openpyxl
from pypdf import PdfReader

from app.models.enums import DocumentType

EXTENSION_MAP: dict[str, DocumentType] = {
    ".pdf": DocumentType.PDF,
    ".docx": DocumentType.DOCX,
    ".txt": DocumentType.TXT,
    ".csv": DocumentType.CSV,
    ".xlsx": DocumentType.XLSX,
}

_ZIP_MAGIC = (b"PK\x03\x04", b"PK\x05\x06")
_WORD_RE = re.compile(r"\w+", re.UNICODE)


class DocumentValidationError(ValueError):
    """The uploaded file failed extension, size, or content validation."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def sanitize_filename(name: str | None) -> str:
    """Keep a safe display-only filename without path separators or control chars."""
    base = Path(name or "document").name
    cleaned = re.sub(r"[\x00-\x1f/\\<>:\"|?*]+", "_", base).strip(" .")
    return (cleaned or "document")[:255]


def detect_and_validate(file_name: str, data: bytes, *, max_bytes: int) -> DocumentType:
    """Validate extension allow-list, size limit, and file magic bytes / content."""
    if not data:
        raise DocumentValidationError("empty", "File is empty")
    if len(data) > max_bytes:
        raise DocumentValidationError("too_large", f"File exceeds {max_bytes} bytes")

    ext = Path(file_name).suffix.lower()
    doc_type = EXTENSION_MAP.get(ext)
    if doc_type is None:
        raise DocumentValidationError("unsupported_type", f"Unsupported file extension: {ext}")

    if doc_type == DocumentType.PDF:
        if not data.lstrip().startswith(b"%PDF-"):
            raise DocumentValidationError("invalid_content", "File content is not a valid PDF")
    elif doc_type in (DocumentType.DOCX, DocumentType.XLSX):
        if not data.startswith(_ZIP_MAGIC):
            raise DocumentValidationError(
                "invalid_content", f"File content is not a valid {doc_type.value.upper()}"
            )
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = set(zf.namelist())
        except zipfile.BadZipFile as exc:
            raise DocumentValidationError("invalid_content", "Corrupted Office archive") from exc
        required = "word/document.xml" if doc_type == DocumentType.DOCX else "xl/workbook.xml"
        if required not in names:
            raise DocumentValidationError("invalid_content", f"Archive does not contain {required}")
    elif doc_type in (DocumentType.TXT, DocumentType.CSV) and b"\x00" in data[:8192]:
        raise DocumentValidationError("invalid_content", "Binary file rejected as text")

    return doc_type


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def extract_text(path: Path, doc_type: DocumentType) -> str:
    """Extract plain text from a validated document file on disk."""
    if doc_type == DocumentType.PDF:
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(p.strip() for p in pages if p.strip())

    if doc_type == DocumentType.DOCX:
        document = docx.Document(str(path))
        parts = [p.text.strip() for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n\n".join(parts)

    if doc_type == DocumentType.XLSX:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        try:
            sheets_out: list[str] = []
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                rows_out: list[str] = []
                for row in ws.iter_rows(values_only=True):
                    vals = [str(v).strip() for v in row if v is not None and str(v).strip()]
                    if vals:
                        rows_out.append(" | ".join(vals))
                if rows_out:
                    sheets_out.append(f"Sheet: {sheet_name}\n" + "\n".join(rows_out))
            return "\n\n".join(sheets_out)
        finally:
            wb.close()

    raw = path.read_bytes()
    decoded = _decode_text(raw)
    if doc_type == DocumentType.CSV:
        reader = csv.reader(io.StringIO(decoded))
        lines = [" | ".join(cell.strip() for cell in row) for row in reader if any(c.strip() for c in row)]
        return "\n".join(lines)

    return decoded.strip()


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def chunk_text(text: str, *, chunk_size: int = 1200, overlap: int = 150) -> list[str]:
    """Split extracted text into overlapping chunks along natural boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    length = len(cleaned)
    while start < length:
        end = min(length, start + chunk_size)
        if end < length:
            window = cleaned[start:end]
            for sep in ("\n\n", "\n", ". ", " "):
                pos = window.rfind(sep)
                if pos > chunk_size // 2:
                    end = start + pos + len(sep)
                    break
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        start = max(start + 1, end - overlap)
    return chunks


def _tokenize(text: str) -> list[str]:
    return [tok.lower() for tok in _WORD_RE.findall(text) if len(tok) > 1]


def retrieve_relevant_chunks(query: str, chunks: list[str], *, top_k: int = 5) -> list[int]:
    """Return up to `top_k` chunk indices most relevant to `query` (ordered by chunk index)."""
    if not chunks:
        return []
    if len(chunks) <= top_k:
        return list(range(len(chunks)))

    query_tokens = _tokenize(query)
    if not query_tokens:
        return list(range(top_k))

    doc_tokens = [Counter(_tokenize(c)) for c in chunks]
    n_docs = len(chunks)
    df: Counter[str] = Counter()
    for counts in doc_tokens:
        for tok in counts:
            df[tok] += 1

    scores: list[tuple[float, int]] = []
    query_lower = query.lower().strip()
    for idx, counts in enumerate(doc_tokens):
        score = 0.0
        for tok in query_tokens:
            tf = counts.get(tok, 0)
            if tf:
                idf = math.log((n_docs + 1) / (df[tok] + 1)) + 1.0
                score += tf * idf
        # Substring boost helps scripts without spaces (e.g. Khmer).
        if query_lower and query_lower in chunks[idx].lower():
            score += 5.0
        scores.append((score, idx))

    scores.sort(key=lambda pair: (-pair[0], pair[1]))
    if scores[0][0] <= 0:
        return list(range(top_k))
    chosen = sorted(idx for _, idx in scores[:top_k])
    return chosen
