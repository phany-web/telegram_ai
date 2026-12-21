"""Database access for image generations and uploaded documents.

Every query is scoped by `user_id` so one user can never access another user's media.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, DocumentChunk, ImageGeneration
from app.models.enums import DocumentType, JobStatus


class ImageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, user_id: int, prompt: str) -> ImageGeneration:
        record = ImageGeneration(user_id=user_id, prompt=prompt, status=JobStatus.PROCESSING)
        self.session.add(record)
        await self.session.flush()
        return record

    async def get(self, user_id: int, image_id: int) -> ImageGeneration | None:
        return await self.session.scalar(
            select(ImageGeneration).where(ImageGeneration.id == image_id, ImageGeneration.user_id == user_id)
        )

    async def mark_completed(
        self,
        record: ImageGeneration,
        *,
        provider_id: int,
        model_id: int,
        telegram_file_id: str | None = None,
    ) -> None:
        record.provider_id = provider_id
        record.model_id = model_id
        record.telegram_file_id = telegram_file_id
        record.status = JobStatus.COMPLETED
        record.completed_at = datetime.now(UTC)
        await self.session.flush()

    async def set_telegram_file_id(self, user_id: int, image_id: int, file_id: str) -> None:
        record = await self.get(user_id, image_id)
        if record is not None:
            record.telegram_file_id = file_id
            await self.session.flush()

    async def mark_failed(self, record: ImageGeneration, error_message: str) -> None:
        record.status = JobStatus.FAILED
        record.error_message = error_message[:500]
        record.completed_at = datetime.now(UTC)
        await self.session.flush()


class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        user_id: int,
        *,
        file_name: str,
        file_type: DocumentType,
        file_size: int,
        file_path: str | None = None,
    ) -> Document:
        doc = Document(
            user_id=user_id,
            file_name=file_name[:255],
            file_type=file_type,
            file_size=file_size,
            file_path=file_path,
            processing_status=JobStatus.PROCESSING,
        )
        self.session.add(doc)
        await self.session.flush()
        return doc

    async def get(self, user_id: int, document_id: int) -> Document | None:
        return await self.session.scalar(
            select(Document).where(Document.id == document_id, Document.user_id == user_id)
        )

    async def list_for_user(
        self, user_id: int, *, limit: int = 10, offset: int = 0
    ) -> tuple[list[Document], int]:
        total = (
            await self.session.scalar(
                select(func.count()).select_from(Document).where(Document.user_id == user_id)
            )
            or 0
        )
        if total == 0:
            return [], 0
        rows = list(
            await self.session.scalars(
                select(Document)
                .where(Document.user_id == user_id)
                .order_by(Document.created_at.desc(), Document.id.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        return rows, total

    async def save_chunks(self, doc: Document, chunks: list[tuple[int, str, int]]) -> None:
        for idx, content, token_count in chunks:
            self.session.add(
                DocumentChunk(
                    document_id=doc.id,
                    chunk_index=idx,
                    content=content,
                    token_count=token_count,
                )
            )
        await self.session.flush()

    async def mark_completed(self, doc: Document, chunk_count: int) -> None:
        doc.processing_status = JobStatus.COMPLETED
        doc.chunk_count = chunk_count
        doc.file_path = None
        doc.processed_at = datetime.now(UTC)
        await self.session.flush()

    async def mark_failed(self, doc: Document, error_message: str) -> None:
        doc.processing_status = JobStatus.FAILED
        doc.error_message = error_message[:500]
        doc.file_path = None
        doc.processed_at = datetime.now(UTC)
        await self.session.flush()

    async def get_chunks(self, user_id: int, document_id: int) -> list[DocumentChunk]:
        stmt = (
            select(DocumentChunk)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(Document.id == document_id, Document.user_id == user_id)
            .order_by(DocumentChunk.chunk_index.asc())
        )
        return list(await self.session.scalars(stmt))

    async def delete(self, user_id: int, document_id: int) -> bool:
        result = await self.session.execute(
            delete(Document).where(Document.id == document_id, Document.user_id == user_id)
        )
        await self.session.flush()
        return bool(result.rowcount)
