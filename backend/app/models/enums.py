"""Enumerations stored in the database.

They are stored as VARCHAR plus a CHECK constraint (not native PostgreSQL ENUM types),
which keeps migrations simple when a new value is added.
"""

from __future__ import annotations

from enum import StrEnum

from sqlalchemy import Enum as SAEnum


def db_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


class UserStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    BANNED = "banned"


class ResponseStyle(StrEnum):
    BALANCED = "balanced"
    CONCISE = "concise"
    DETAILED = "detailed"


class ProviderType(StrEnum):
    GEMINI = "gemini"
    OPENAI = "openai"
    OPENROUTER = "openrouter"


class ProviderStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    ERROR = "error"


class ModelType(StrEnum):
    """What kind of output a model produces. Decides which features may use it."""

    TEXT = "text"
    IMAGE = "image"
    TRANSCRIPTION = "transcription"
    TTS = "tts"
    EMBEDDING = "embedding"


class ModelCategory(StrEnum):
    """How a text model is presented to users in the model picker."""

    GENERAL = "general"
    REASONING = "reasoning"
    CODING = "coding"
    FAST = "fast"
    IMAGE = "image"
    OTHER = "other"


class ConversationType(StrEnum):
    CHAT = "chat"
    CODING = "coding"
    TRANSLATION = "translation"
    DOCUMENT = "document"
    VOICE = "voice"


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class JobStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class DocumentType(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"
    CSV = "csv"
    XLSX = "xlsx"


class RequestType(StrEnum):
    CHAT = "chat"
    CODING = "coding"
    TRANSLATION = "translation"
    DOCUMENT = "document"
    IMAGE = "image"
    TRANSCRIPTION = "transcription"
    TTS = "tts"
    EMBEDDING = "embedding"


class RequestStatus(StrEnum):
    SUCCESS = "success"
    ERROR = "error"
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    QUOTA_EXCEEDED = "quota_exceeded"


class AdminRole(StrEnum):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    SUPPORT = "support"


class AdminStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class AnnouncementTarget(StrEnum):
    ALL = "all"
    SELECTED = "selected"


class AnnouncementStatus(StrEnum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    CANCELLED = "cancelled"


class DeliveryStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    BLOCKED = "blocked"  # user blocked the bot
