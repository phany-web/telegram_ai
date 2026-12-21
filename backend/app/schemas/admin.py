"""Pydantic schemas for the admin dashboard REST API.

Security invariant: provider API keys and admin password hashes never appear in any response schema.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    AdminRole,
    AdminStatus,
    AnnouncementStatus,
    AnnouncementTarget,
    ConversationType,
    DocumentType,
    JobStatus,
    MessageRole,
    ModelCategory,
    ModelType,
    ProviderStatus,
    ProviderType,
    RequestStatus,
    RequestType,
    UserStatus,
)


class Paginated[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


# --- Auth & Admin Users -------------------------------------------------------


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: AdminRole
    status: AdminStatus
    last_login_at: datetime | None
    created_at: datetime


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    admin: AdminUserOut


class AdminCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=10, max_length=256)
    role: AdminRole = AdminRole.SUPPORT


class AdminUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    role: AdminRole | None = None
    status: AdminStatus | None = None
    password: str | None = Field(default=None, min_length=10, max_length=256)


# --- Overview & Analytics -----------------------------------------------------


class OverviewStats(BaseModel):
    total_users: int
    active_users_24h: int
    banned_users: int
    total_conversations: int
    total_messages: int
    total_documents: int
    total_images: int
    requests_24h: int
    errors_24h: int
    total_cost_usd: Decimal
    active_providers: int
    enabled_models: int


class BreakdownItem(BaseModel):
    label: str
    requests: int
    errors: int
    input_tokens: int
    output_tokens: int
    estimated_cost: Decimal
    avg_latency_ms: float


class DailyUsagePoint(BaseModel):
    day: str
    requests: int
    errors: int
    estimated_cost: Decimal


class AnalyticsResponse(BaseModel):
    days: int
    total_requests: int
    total_errors: int
    total_input_tokens: int
    total_output_tokens: int
    total_cost_usd: Decimal
    by_request_type: list[BreakdownItem]
    by_model: list[BreakdownItem]
    daily: list[DailyUsagePoint]


# --- Telegram Users -----------------------------------------------------------


class TelegramUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    telegram_id: int
    username: str | None
    first_name: str | None
    last_name: str | None
    language: str
    status: UserStatus
    ban_reason: str | None
    last_active_at: datetime | None
    created_at: datetime


class UserStatusUpdateRequest(BaseModel):
    status: UserStatus
    ban_reason: str | None = Field(default=None, max_length=500)


# --- AI Providers & Models ----------------------------------------------------


class ProviderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    provider_type: ProviderType
    base_url: str | None
    api_key_hint: str
    status: ProviderStatus
    priority: int
    last_error: str | None
    last_health_check_at: datetime | None
    created_at: datetime


class ProviderCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    provider_type: ProviderType
    api_key: str = Field(min_length=4, max_length=512)
    base_url: str | None = Field(default=None, max_length=255)
    priority: int = Field(default=100, ge=0, le=10000)


class ProviderUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    api_key: str | None = Field(default=None, min_length=4, max_length=512)
    base_url: str | None = Field(default=None, max_length=255)
    status: ProviderStatus | None = None
    priority: int | None = Field(default=None, ge=0, le=10000)


class ProviderHealthOut(BaseModel):
    ok: bool
    status: ProviderStatus
    error: str | None = None


class DiscoveredModelOut(BaseModel):
    identifier: str
    display_name: str
    suggested_type: ModelType | None
    context_window: int | None
    input_cost_per_million: Decimal | None
    output_cost_per_million: Decimal | None


class AIModelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    provider_id: int
    provider_name: str = ""
    model_identifier: str
    display_name: str
    model_type: ModelType
    category: ModelCategory
    is_enabled: bool
    is_default: bool
    fallback_model_id: int | None
    max_context_tokens: int | None = None
    input_cost_per_million: Decimal | None
    output_cost_per_million: Decimal | None
    sort_order: int


class AIModelCreateRequest(BaseModel):
    provider_id: int
    model_identifier: str = Field(min_length=1, max_length=150)
    display_name: str | None = Field(default=None, max_length=150)
    model_type: ModelType = ModelType.TEXT
    category: ModelCategory = ModelCategory.GENERAL
    is_default: bool = False
    fallback_model_id: int | None = None
    sort_order: int = 100
    validate_remote: bool = True


class AIModelUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=150)
    category: ModelCategory | None = None
    is_enabled: bool | None = None
    is_default: bool | None = None
    fallback_model_id: int | None = None
    input_cost_per_million: Decimal | None = None
    output_cost_per_million: Decimal | None = None
    sort_order: int | None = None


# --- Conversations, Images, Documents -----------------------------------------


class ConversationAdminOut(BaseModel):
    id: int
    user_id: int
    user_telegram_id: int | None = None
    user_name: str | None = None
    title: str
    conversation_type: ConversationType
    model_name: str | None = None
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class MessageAdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: MessageRole
    content: str
    input_tokens: int | None
    output_tokens: int | None
    created_at: datetime


class ImageAdminOut(BaseModel):
    id: int
    user_id: int
    user_telegram_id: int | None = None
    prompt: str
    model_name: str | None = None
    status: JobStatus
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class DocumentAdminOut(BaseModel):
    id: int
    user_id: int
    user_telegram_id: int | None = None
    file_name: str
    file_type: DocumentType
    file_size: int
    chunk_count: int
    processing_status: JobStatus
    error_message: str | None
    created_at: datetime
    processed_at: datetime | None


# --- Announcements, Audit Logs, Settings --------------------------------------


class AnnouncementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    content: str
    target_type: AnnouncementTarget
    status: AnnouncementStatus
    scheduled_at: datetime | None
    sent_at: datetime | None
    total_recipients: int
    sent_count: int
    failed_count: int
    created_at: datetime


class AnnouncementCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=4000)
    target_type: AnnouncementTarget = AnnouncementTarget.ALL
    scheduled_at: datetime | None = None


class AuditLogOut(BaseModel):
    id: int
    admin_id: int | None
    admin_email: str | None = None
    action: str
    resource_type: str
    resource_id: str | None
    details: dict[str, Any] | None
    ip_address: str | None
    created_at: datetime


class SystemSettingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    setting_key: str
    setting_value: Any
    description: str | None
    updated_at: datetime


class SystemSettingUpdateRequest(BaseModel):
    setting_value: Any
    description: str | None = Field(default=None, max_length=500)


class SystemLogEntryOut(BaseModel):
    timestamp: str
    level: str
    logger: str
    message: str


class UsageLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    provider_id: int | None
    model_id: int | None
    request_type: RequestType
    input_tokens: int
    output_tokens: int
    estimated_cost: Decimal
    response_time_ms: int
    status: RequestStatus
    error_code: str | None
    created_at: datetime
