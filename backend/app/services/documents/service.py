"""Document assistant service: secure temp ingestion, chunking, retrieval, and Q&A."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AIModel, Document, User
from app.models.enums import JobStatus, MessageRole, RequestType
from app.repositories.media import DocumentRepository
from app.services.ai.router import AIRouter
from app.services.ai.types import ChatMessage
from app.services.documents.extractor import (
    DocumentValidationError,
    chunk_text,
    detect_and_validate,
    estimate_tokens,
    extract_text,
    retrieve_relevant_chunks,
    sanitize_filename,
)

logger = logging.getLogger(__name__)

MAX_DOC_QUESTION_CHARS = 4000
MAX_SUMMARY_CONTEXT_CHARS = 12000


class DocumentNotFoundError(LookupError):
    """The document does not exist or does not belong to this user."""


class DocumentEmptyError(ValueError):
    """No readable text could be extracted from the document."""


@dataclass(slots=True)
class DocumentAnswer:
    text: str
    model: AIModel
    used_fallback: bool
    document: Document


class DocumentService:
    def __init__(self, db: AsyncSession, router: AIRouter | None = None) -> None:
        self.db = db
        self.router = router or AIRouter(db)
        self.repo = DocumentRepository(db)

    async def ingest(self, user: User, *, file_name: str, data: bytes) -> Document:
        """Validate, extract, chunk, and persist a user document; always deletes the temp file."""
        settings = get_settings()
        max_bytes = settings.max_document_size_mb * 1024 * 1024
        safe_name = sanitize_filename(file_name)
        doc_type = detect_and_validate(safe_name, data, max_bytes=max_bytes)

        user_dir = settings.storage_dir / "uploads" / str(user.id)
        user_dir.mkdir(parents=True, exist_ok=True)
        temp_path = user_dir / f"{uuid.uuid4().hex}.{doc_type.value}"

        doc = await self.repo.create(
            user.id,
            file_name=safe_name,
            file_type=doc_type,
            file_size=len(data),
            file_path=str(temp_path),
        )
        try:
            temp_path.write_bytes(data)
            extracted = extract_text(temp_path, doc_type)
            pieces = chunk_text(extracted)
            if not pieces:
                await self.repo.mark_failed(doc, "No readable text found in document")
                raise DocumentEmptyError("No readable text found in document")
            chunk_rows = [(idx, piece, estimate_tokens(piece)) for idx, piece in enumerate(pieces)]
            await self.repo.save_chunks(doc, chunk_rows)
            await self.repo.mark_completed(doc, len(chunk_rows))
            return doc
        except DocumentEmptyError:
            raise
        except DocumentValidationError as exc:
            await self.repo.mark_failed(doc, str(exc))
            raise
        except Exception as exc:
            logger.warning("Failed to extract document id=%s: %s", doc.id, type(exc).__name__)
            await self.repo.mark_failed(doc, f"Extraction failed ({type(exc).__name__})")
            raise DocumentValidationError("extract_failed", "Could not read document content") from exc
        finally:
            try:
                if temp_path.exists():
                    temp_path.unlink()
            except OSError:
                logger.warning("Could not remove temp upload file for document id=%s", doc.id)

    async def _load_ready_doc(self, user: User, document_id: int) -> tuple[Document, list[str]]:
        doc = await self.repo.get(user.id, document_id)
        if doc is None or doc.processing_status != JobStatus.COMPLETED:
            raise DocumentNotFoundError("Document not found")
        chunks = await self.repo.get_chunks(user.id, doc.id)
        if not chunks:
            raise DocumentEmptyError("Document has no extracted chunks")
        return doc, [c.content for c in chunks]

    async def ask(self, user: User, document_id: int, question: str) -> DocumentAnswer:
        cleaned = question.strip()
        if not cleaned or len(cleaned) > MAX_DOC_QUESTION_CHARS:
            raise DocumentValidationError("invalid_question", "Question is empty or too long")

        doc, chunk_texts = await self._load_ready_doc(user, document_id)
        indices = retrieve_relevant_chunks(cleaned, chunk_texts, top_k=5)
        excerpts = "\n\n---\n\n".join(f"[Excerpt {i + 1}]\n{chunk_texts[i]}" for i in indices)

        system_prompt = (
            "You are a document assistant inside Telegram. Answer the user's question using ONLY "
            "the provided document excerpts. If the answer is not in the excerpts, say so clearly. "
            "Reply in the same language as the user's question."
        )
        user_content = f"Document: {doc.file_name}\n\n{excerpts}\n\nQuestion: {cleaned}"
        result = await self.router.generate_text(
            [ChatMessage(role=MessageRole.USER, content=user_content)],
            request_type=RequestType.DOCUMENT,
            user_id=user.id,
            system_prompt=system_prompt,
        )
        return DocumentAnswer(
            text=result.text, model=result.model, used_fallback=result.used_fallback, document=doc
        )

    async def summarize(self, user: User, document_id: int, *, language: str = "en") -> DocumentAnswer:
        doc, chunk_texts = await self._load_ready_doc(user, document_id)
        collected: list[str] = []
        total = 0
        for piece in chunk_texts:
            if total + len(piece) > MAX_SUMMARY_CONTEXT_CHARS and collected:
                break
            collected.append(piece)
            total += len(piece)
        excerpts = "\n\n---\n\n".join(collected)

        lang_hint = "Khmer" if language == "km" else "English"
        system_prompt = (
            f"You are a document assistant inside Telegram. Provide a clear, structured summary "
            f"of the document in {lang_hint} with key points and takeaways."
        )
        result = await self.router.generate_text(
            [ChatMessage(role=MessageRole.USER, content=f"Document: {doc.file_name}\n\n{excerpts}")],
            request_type=RequestType.DOCUMENT,
            user_id=user.id,
            system_prompt=system_prompt,
        )
        return DocumentAnswer(
            text=result.text, model=result.model, used_fallback=result.used_fallback, document=doc
        )

    async def list_documents(self, user: User, *, limit: int = 10) -> list[Document]:
        docs, _ = await self.repo.list_for_user(user.id, limit=limit, offset=0)
        return [d for d in docs if d.processing_status == JobStatus.COMPLETED]

    async def delete_document(self, user: User, document_id: int) -> bool:
        return await self.repo.delete(user.id, document_id)
