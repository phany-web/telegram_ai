"""Admin overview KPIs and usage analytics endpoints."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models import (
    AIModel,
    AIProvider,
    Conversation,
    Document,
    ImageGeneration,
    Message,
    UsageLog,
    User,
)
from app.models.enums import ProviderStatus, RequestStatus, UserStatus
from app.schemas.admin import AnalyticsResponse, BreakdownItem, DailyUsagePoint, OverviewStats

router = APIRouter(prefix="/admin", tags=["admin-overview"], dependencies=[Depends(get_current_admin)])


@router.get("/overview", response_model=OverviewStats)
async def get_overview(db: AsyncSession = Depends(get_db)) -> OverviewStats:
    since_24h = datetime.now(UTC) - timedelta(hours=24)

    total_users = await db.scalar(select(func.count()).select_from(User)) or 0
    active_users_24h = (
        await db.scalar(select(func.count()).select_from(User).where(User.last_active_at >= since_24h)) or 0
    )
    banned_users = (
        await db.scalar(select(func.count()).select_from(User).where(User.status == UserStatus.BANNED)) or 0
    )
    total_conversations = await db.scalar(select(func.count()).select_from(Conversation)) or 0
    total_messages = await db.scalar(select(func.count()).select_from(Message)) or 0
    total_documents = await db.scalar(select(func.count()).select_from(Document)) or 0
    total_images = await db.scalar(select(func.count()).select_from(ImageGeneration)) or 0
    requests_24h = (
        await db.scalar(select(func.count()).select_from(UsageLog).where(UsageLog.created_at >= since_24h))
        or 0
    )
    errors_24h = (
        await db.scalar(
            select(func.count())
            .select_from(UsageLog)
            .where(UsageLog.created_at >= since_24h, UsageLog.status != RequestStatus.SUCCESS)
        )
        or 0
    )
    total_cost = await db.scalar(select(func.coalesce(func.sum(UsageLog.estimated_cost), 0))) or Decimal("0")
    active_providers = (
        await db.scalar(
            select(func.count()).select_from(AIProvider).where(AIProvider.status == ProviderStatus.ACTIVE)
        )
        or 0
    )
    enabled_models = (
        await db.scalar(select(func.count()).select_from(AIModel).where(AIModel.is_enabled.is_(True))) or 0
    )

    return OverviewStats(
        total_users=total_users,
        active_users_24h=active_users_24h,
        banned_users=banned_users,
        total_conversations=total_conversations,
        total_messages=total_messages,
        total_documents=total_documents,
        total_images=total_images,
        requests_24h=requests_24h,
        errors_24h=errors_24h,
        total_cost_usd=Decimal(str(total_cost)),
        active_providers=active_providers,
        enabled_models=enabled_models,
    )


@router.get("/analytics", response_model=AnalyticsResponse)
async def get_analytics(
    days: int = Query(default=14, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsResponse:
    since = datetime.now(UTC) - timedelta(days=days)
    error_case = case((UsageLog.status != RequestStatus.SUCCESS, 1), else_=0)

    totals_row = (
        await db.execute(
            select(
                func.count(UsageLog.id),
                func.coalesce(func.sum(error_case), 0),
                func.coalesce(func.sum(UsageLog.input_tokens), 0),
                func.coalesce(func.sum(UsageLog.output_tokens), 0),
                func.coalesce(func.sum(UsageLog.estimated_cost), 0),
            ).where(UsageLog.created_at >= since)
        )
    ).one()

    by_type_rows = (
        await db.execute(
            select(
                UsageLog.request_type,
                func.count(UsageLog.id),
                func.coalesce(func.sum(error_case), 0),
                func.coalesce(func.sum(UsageLog.input_tokens), 0),
                func.coalesce(func.sum(UsageLog.output_tokens), 0),
                func.coalesce(func.sum(UsageLog.estimated_cost), 0),
                func.coalesce(func.avg(UsageLog.response_time_ms), 0.0),
            )
            .where(UsageLog.created_at >= since)
            .group_by(UsageLog.request_type)
            .order_by(func.count(UsageLog.id).desc())
        )
    ).all()

    by_model_rows = (
        await db.execute(
            select(
                func.coalesce(AIModel.display_name, "Unknown"),
                func.count(UsageLog.id),
                func.coalesce(func.sum(error_case), 0),
                func.coalesce(func.sum(UsageLog.input_tokens), 0),
                func.coalesce(func.sum(UsageLog.output_tokens), 0),
                func.coalesce(func.sum(UsageLog.estimated_cost), 0),
                func.coalesce(func.avg(UsageLog.response_time_ms), 0.0),
            )
            .outerjoin(AIModel, UsageLog.model_id == AIModel.id)
            .where(UsageLog.created_at >= since)
            .group_by(AIModel.display_name)
            .order_by(func.count(UsageLog.id).desc())
        )
    ).all()

    day_expr = func.to_char(func.date_trunc("day", UsageLog.created_at), "YYYY-MM-DD")
    daily_rows = (
        await db.execute(
            select(
                day_expr,
                func.count(UsageLog.id),
                func.coalesce(func.sum(error_case), 0),
                func.coalesce(func.sum(UsageLog.estimated_cost), 0),
            )
            .where(UsageLog.created_at >= since)
            .group_by(day_expr)
            .order_by(day_expr.asc())
        )
    ).all()

    return AnalyticsResponse(
        days=days,
        total_requests=int(totals_row[0]),
        total_errors=int(totals_row[1]),
        total_input_tokens=int(totals_row[2]),
        total_output_tokens=int(totals_row[3]),
        total_cost_usd=Decimal(str(totals_row[4])),
        by_request_type=[
            BreakdownItem(
                label=r[0].value if hasattr(r[0], "value") else str(r[0]),
                requests=int(r[1]),
                errors=int(r[2]),
                input_tokens=int(r[3]),
                output_tokens=int(r[4]),
                estimated_cost=Decimal(str(r[5])),
                avg_latency_ms=round(float(r[6]), 1),
            )
            for r in by_type_rows
        ],
        by_model=[
            BreakdownItem(
                label=str(r[0]),
                requests=int(r[1]),
                errors=int(r[2]),
                input_tokens=int(r[3]),
                output_tokens=int(r[4]),
                estimated_cost=Decimal(str(r[5])),
                avg_latency_ms=round(float(r[6]), 1),
            )
            for r in by_model_rows
        ],
        daily=[
            DailyUsagePoint(
                day=str(r[0]),
                requests=int(r[1]),
                errors=int(r[2]),
                estimated_cost=Decimal(str(r[3])),
            )
            for r in daily_rows
        ],
    )
