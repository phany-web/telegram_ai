"""Admin views for conversations, generated images, and uploaded documents."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db, record_audit, require_roles
from app.models import AdminUser, AIModel, Conversation, Document, ImageGeneration, Message, User
from app.models.enums import AdminRole
from app.schemas.admin import (
    ConversationAdminOut,
    DocumentAdminOut,
    ImageAdminOut,
    MessageAdminOut,
    Paginated,
)

router = APIRouter(prefix="/admin", tags=["admin-content"])
_ADMIN_ROLES = (AdminRole.SUPER_ADMIN, AdminRole.ADMIN)


@router.get("/conversations", response_model=Paginated[ConversationAdminOut])
async def list_conversations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> Paginated[ConversationAdminOut]:
    total = await db.scalar(select(func.count()).select_from(Conversation)) or 0
    msg_counts = (
        select(Message.conversation_id, func.count(Message.id).label("cnt"))
        .group_by(Message.conversation_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(
                Conversation,
                User.telegram_id,
                User.username,
                User.first_name,
                AIModel.display_name,
                func.coalesce(msg_counts.c.cnt, 0),
            )
            .join(User, Conversation.user_id == User.id)
            .outerjoin(AIModel, Conversation.model_id == AIModel.id)
            .outerjoin(msg_counts, Conversation.id == msg_counts.c.conversation_id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    items = [
        ConversationAdminOut(
            id=conv.id,
            user_id=conv.user_id,
            user_telegram_id=tg_id,
            user_name=uname or fname or str(tg_id),
            title=conv.title,
            conversation_type=conv.conversation_type,
            model_name=model_name,
            message_count=int(cnt),
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )
        for conv, tg_id, uname, fname, model_name, cnt in rows
    ]
    return Paginated(items=items, total=total, page=page, page_size=page_size)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageAdminOut])
async def list_conversation_messages(
    conversation_id: int,
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> list[MessageAdminOut]:
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    msgs = list(
        await db.scalars(
            select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id.asc())
        )
    )
    return [MessageAdminOut.model_validate(m) for m in msgs]


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: int,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> None:
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    await db.delete(conv)
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="conversation.delete",
        resource_type="conversation",
        resource_id=conversation_id,
        request=request,
    )


@router.get("/images", response_model=Paginated[ImageAdminOut])
async def list_images(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> Paginated[ImageAdminOut]:
    total = await db.scalar(select(func.count()).select_from(ImageGeneration)) or 0
    rows = (
        await db.execute(
            select(ImageGeneration, User.telegram_id, AIModel.display_name)
            .join(User, ImageGeneration.user_id == User.id)
            .outerjoin(AIModel, ImageGeneration.model_id == AIModel.id)
            .order_by(ImageGeneration.created_at.desc(), ImageGeneration.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [
        ImageAdminOut(
            id=img.id,
            user_id=img.user_id,
            user_telegram_id=tg_id,
            prompt=img.prompt,
            model_name=model_name,
            status=img.status,
            error_message=img.error_message,
            created_at=img.created_at,
            completed_at=img.completed_at,
        )
        for img, tg_id, model_name in rows
    ]
    return Paginated(items=items, total=total, page=page, page_size=page_size)


@router.get("/documents", response_model=Paginated[DocumentAdminOut])
async def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> Paginated[DocumentAdminOut]:
    total = await db.scalar(select(func.count()).select_from(Document)) or 0
    rows = (
        await db.execute(
            select(Document, User.telegram_id)
            .join(User, Document.user_id == User.id)
            .order_by(Document.created_at.desc(), Document.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [
        DocumentAdminOut(
            id=doc.id,
            user_id=doc.user_id,
            user_telegram_id=tg_id,
            file_name=doc.file_name,
            file_type=doc.file_type,
            file_size=doc.file_size,
            chunk_count=doc.chunk_count,
            processing_status=doc.processing_status,
            error_message=doc.error_message,
            created_at=doc.created_at,
            processed_at=doc.processed_at,
        )
        for doc, tg_id in rows
    ]
    return Paginated(items=items, total=total, page=page, page_size=page_size)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: int,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> None:
    doc = await db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    await db.delete(doc)
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="document.delete",
        resource_type="document",
        resource_id=document_id,
        request=request,
    )
