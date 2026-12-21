"""Admin AI provider and model management routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_admin, get_db, record_audit, require_roles
from app.core.security import encrypt_secret, mask_secret
from app.models import AdminUser, AIModel, AIProvider
from app.models.enums import AdminRole, ProviderStatus
from app.repositories.ai import AIRepository
from app.schemas.admin import (
    AIModelCreateRequest,
    AIModelOut,
    AIModelUpdateRequest,
    DiscoveredModelOut,
    ProviderCreateRequest,
    ProviderHealthOut,
    ProviderOut,
    ProviderUpdateRequest,
)
from app.services.ai import management
from app.services.ai.registry import registry as ai_registry
from app.services.ai.types import ProviderError

router = APIRouter(prefix="/admin", tags=["admin-ai"])

_ADMIN_ROLES = (AdminRole.SUPER_ADMIN, AdminRole.ADMIN)


def _model_out(model: AIModel) -> AIModelOut:
    data = AIModelOut.model_validate(model)
    data.provider_name = model.provider.name if model.provider else ""
    return data


# --- Providers ----------------------------------------------------------------


@router.get("/providers", response_model=list[ProviderOut])
async def list_providers(
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> list[ProviderOut]:
    rows = await AIRepository(db).list_providers()
    return [ProviderOut.model_validate(p) for p in rows]


@router.post("/providers", response_model=ProviderOut, status_code=status.HTTP_201_CREATED)
async def create_provider(
    body: ProviderCreateRequest,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> ProviderOut:
    existing = await AIRepository(db).get_provider_by_name(body.name.strip())
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Provider name already exists")

    provider = AIProvider(
        name=body.name.strip(),
        provider_type=body.provider_type,
        base_url=body.base_url.strip() if body.base_url else None,
        encrypted_api_key=encrypt_secret(body.api_key),
        api_key_hint=mask_secret(body.api_key),
        status=ProviderStatus.ACTIVE,
        priority=body.priority,
    )
    db.add(provider)
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="provider.create",
        resource_type="ai_provider",
        resource_id=provider.id,
        details={"name": provider.name, "type": provider.provider_type.value},
        request=request,
    )
    return ProviderOut.model_validate(provider)


@router.patch("/providers/{provider_id}", response_model=ProviderOut)
async def update_provider(
    provider_id: int,
    body: ProviderUpdateRequest,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> ProviderOut:
    provider = await db.get(AIProvider, provider_id)
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")

    changes: dict[str, object] = {}
    if body.name is not None:
        provider.name = body.name.strip()
        changes["name"] = provider.name
    if body.base_url is not None:
        provider.base_url = body.base_url.strip() or None
        changes["base_url"] = provider.base_url
    if body.api_key is not None:
        provider.encrypted_api_key = encrypt_secret(body.api_key)
        provider.api_key_hint = mask_secret(body.api_key)
        changes["api_key"] = "rotated"
    if body.status is not None:
        provider.status = body.status
        if body.status == ProviderStatus.ACTIVE:
            provider.last_error = None
        changes["status"] = body.status.value
    if body.priority is not None:
        provider.priority = body.priority
        changes["priority"] = body.priority

    await db.flush()
    await ai_registry.invalidate(provider.id)
    await record_audit(
        db,
        admin=admin,
        action="provider.update",
        resource_type="ai_provider",
        resource_id=provider.id,
        details=changes,
        request=request,
    )
    return ProviderOut.model_validate(provider)


@router.post("/providers/{provider_id}/test", response_model=ProviderHealthOut)
async def test_provider(
    provider_id: int,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> ProviderHealthOut:
    provider = await db.get(AIProvider, provider_id)
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")
    err = await management.test_provider(db, provider, ai_registry)
    await record_audit(
        db,
        admin=admin,
        action="provider.test_failed" if err else "provider.test_ok",
        resource_type="ai_provider",
        resource_id=provider.id,
        request=request,
    )
    return ProviderHealthOut(ok=err is None, status=provider.status, error=err)


@router.get("/providers/{provider_id}/discover", response_model=list[DiscoveredModelOut])
async def discover_provider_models(
    provider_id: int,
    _: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> list[DiscoveredModelOut]:
    provider = await db.get(AIProvider, provider_id)
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")
    try:
        items = await management.discover_models(provider, ai_registry)
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from None
    return [
        DiscoveredModelOut(
            identifier=m.identifier,
            display_name=m.display_name,
            suggested_type=m.suggested_type,
            context_window=m.context_window,
            input_cost_per_million=m.input_cost_per_million,
            output_cost_per_million=m.output_cost_per_million,
        )
        for m in items
    ]


# --- Models -------------------------------------------------------------------


@router.get("/models", response_model=list[AIModelOut])
async def list_models(
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AIModelOut]:
    rows = await AIRepository(db).list_models()
    return [_model_out(m) for m in rows]


@router.post("/models", response_model=AIModelOut, status_code=status.HTTP_201_CREATED)
async def create_model(
    body: AIModelCreateRequest,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> AIModelOut:
    provider = await db.get(AIProvider, body.provider_id)
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")

    if body.validate_remote:
        try:
            model = await management.add_model(
                db,
                provider,
                ai_registry,
                body.model_identifier,
                display_name=body.display_name,
                model_type=body.model_type,
                category=body.category,
                make_default=body.is_default,
                sort_order=body.sort_order,
            )
            if body.fallback_model_id is not None:
                model.fallback_model_id = body.fallback_model_id
                await db.flush()
        except (management.ModelValidationError, ProviderError) as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    else:
        if body.is_default:
            await db.execute(
                update(AIModel).where(AIModel.model_type == body.model_type).values(is_default=False)
            )
        model = AIModel(
            provider_id=provider.id,
            model_identifier=body.model_identifier.strip(),
            display_name=(body.display_name or body.model_identifier).strip(),
            model_type=body.model_type,
            category=body.category,
            is_enabled=True,
            is_default=body.is_default,
            fallback_model_id=body.fallback_model_id,
            sort_order=body.sort_order,
        )
        db.add(model)
        await db.flush()

    loaded = await db.scalar(
        select(AIModel).options(selectinload(AIModel.provider)).where(AIModel.id == model.id)
    )
    await record_audit(
        db,
        admin=admin,
        action="model.create",
        resource_type="ai_model",
        resource_id=model.id,
        details={"identifier": model.model_identifier, "type": model.model_type.value},
        request=request,
    )
    return _model_out(loaded or model)


@router.patch("/models/{model_id}", response_model=AIModelOut)
async def update_model(
    model_id: int,
    body: AIModelUpdateRequest,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> AIModelOut:
    model = await AIRepository(db).get_model(model_id)
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found")

    if body.is_default:
        await db.execute(
            update(AIModel)
            .where(AIModel.model_type == model.model_type, AIModel.id != model.id)
            .values(is_default=False)
        )
    for field in (
        "display_name",
        "category",
        "is_enabled",
        "is_default",
        "fallback_model_id",
        "input_cost_per_million",
        "output_cost_per_million",
        "sort_order",
    ):
        val = getattr(body, field)
        if val is not None:
            setattr(model, field, val)
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="model.update",
        resource_type="ai_model",
        resource_id=model.id,
        details=body.model_dump(exclude_none=True, mode="json"),
        request=request,
    )
    return _model_out(model)


@router.delete("/models/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model(
    model_id: int,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> None:
    model = await db.get(AIModel, model_id)
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found")
    identifier = model.model_identifier
    await db.delete(model)
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="model.delete",
        resource_type="ai_model",
        resource_id=model_id,
        details={"identifier": identifier},
        request=request,
    )
