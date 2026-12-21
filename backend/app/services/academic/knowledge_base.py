"""Local Knowledge Base (RAG) for Academic English study guides, rubrics, and word lists.

Files placed in `<storage_dir>/knowledge_base/` (.md, .txt, .pdf, .docx) are automatically
extracted, chunked, and searched via keyword overlap retrieval to ground AI answers.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings
from app.models.enums import DocumentType
from app.services.documents.extractor import chunk_text, extract_text, retrieve_relevant_chunks

logger = logging.getLogger(__name__)

SUPPORTED_KB_EXTENSIONS: dict[str, DocumentType | None] = {
    ".md": DocumentType.TXT,
    ".txt": DocumentType.TXT,
    ".pdf": DocumentType.PDF,
    ".docx": DocumentType.DOCX,
}


@dataclass(frozen=True, slots=True)
class KnowledgeChunk:
    source: str
    index: int
    content: str


@dataclass(frozen=True, slots=True)
class KnowledgeFileInfo:
    name: str
    path: Path
    size_bytes: int
    chunks: int


class AcademicKnowledgeBase:
    """File-backed lightweight RAG store for Academic English reference materials."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or (get_settings().storage_dir / "knowledge_base")
        self._signature: tuple[tuple[str, int, int], ...] = ()
        self._chunks: list[KnowledgeChunk] = []
        self._file_infos: list[KnowledgeFileInfo] = []

    def _scan_files(self) -> list[Path]:
        if not self.directory.exists():
            return []
        files = [
            p
            for p in sorted(self.directory.iterdir())
            if p.is_file() and p.suffix.lower() in SUPPORTED_KB_EXTENSIONS
        ]
        return files

    def _compute_signature(self, files: list[Path]) -> tuple[tuple[str, int, int], ...]:
        sig: list[tuple[str, int, int]] = []
        for p in files:
            try:
                st = p.stat()
                sig.append((p.name, st.st_size, int(st.st_mtime_ns)))
            except OSError:
                continue
        return tuple(sig)

    def reload_if_changed(self) -> None:
        files = self._scan_files()
        sig = self._compute_signature(files)
        if sig == self._signature:
            return

        chunks: list[KnowledgeChunk] = []
        infos: list[KnowledgeFileInfo] = []
        for path in files:
            doc_type = SUPPORTED_KB_EXTENSIONS.get(path.suffix.lower())
            if doc_type is None:
                continue
            try:
                raw_text = extract_text(path, doc_type)
                pieces = chunk_text(raw_text, chunk_size=1200, overlap=150)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to index knowledge base file %s: %s", path.name, type(exc).__name__)
                continue
            for idx, piece in enumerate(pieces):
                chunks.append(KnowledgeChunk(source=path.name, index=idx, content=piece))
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            infos.append(KnowledgeFileInfo(name=path.name, path=path, size_bytes=size, chunks=len(pieces)))

        self._chunks = chunks
        self._file_infos = infos
        self._signature = sig

    def list_files(self) -> list[KnowledgeFileInfo]:
        self.reload_if_changed()
        return list(self._file_infos)

    def search(self, query: str, *, top_k: int = 3) -> list[KnowledgeChunk]:
        self.reload_if_changed()
        if not self._chunks or not query.strip():
            return []
        texts = [c.content for c in self._chunks]
        indices = retrieve_relevant_chunks(query, texts, top_k=top_k)
        return [self._chunks[i] for i in indices]

    def format_context(self, query: str, *, top_k: int = 3, max_chars: int = 3200) -> str | None:
        hits = self.search(query, top_k=top_k)
        if not hits:
            return None
        parts: list[str] = []
        total = 0
        for hit in hits:
            block = f"[Reference: {hit.source}]\n{hit.content}"
            if total + len(block) > max_chars and parts:
                break
            parts.append(block)
            total += len(block)
        return "\n\n---\n\n".join(parts) if parts else None


_DEFAULT_KB: AcademicKnowledgeBase | None = None


def get_knowledge_base() -> AcademicKnowledgeBase:
    global _DEFAULT_KB
    if _DEFAULT_KB is None:
        _DEFAULT_KB = AcademicKnowledgeBase()
    return _DEFAULT_KB
