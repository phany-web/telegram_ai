"""Provider-independent request/response types and errors for AI providers."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from app.models.enums import MessageRole, ModelType


class Capability(StrEnum):
    TEXT = "text"
    STREAMING = "streaming"
    IMAGE = "image"
    TRANSCRIPTION = "transcription"
    TTS = "tts"


@dataclass(slots=True, frozen=True)
class ChatMessage:
    role: MessageRole
    content: str


@dataclass(slots=True)
class TextRequest:
    model: str  # the provider's model identifier
    messages: list[ChatMessage]
    system_prompt: str | None = None
    max_output_tokens: int | None = None
    temperature: float | None = None  # None = the model's own default


@dataclass(slots=True)
class TextResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    finish_reason: str | None = None


@dataclass(slots=True)
class TextChunk:
    """One piece of a streamed answer. Token counts are set on the last chunk when known."""

    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(slots=True)
class ImageRequest:
    model: str
    prompt: str
    size: str | None = None  # e.g. "1024x1024" for OpenAI; None = provider default


@dataclass(slots=True)
class ImageResult:
    data: bytes
    mime_type: str = "image/png"
    revised_prompt: str | None = None


@dataclass(slots=True)
class TranscriptionRequest:
    model: str
    audio_bytes: bytes
    mime_type: str = "audio/ogg"
    filename: str = "voice.ogg"
    language: str | None = None


@dataclass(slots=True)
class TranscriptionResult:
    text: str
    language: str | None = None


@dataclass(slots=True)
class TTSRequest:
    model: str
    text: str
    voice: str | None = None


@dataclass(slots=True)
class TTSResult:
    audio_bytes: bytes
    mime_type: str = "audio/mpeg"
    filename: str = "reply.mp3"


@dataclass(slots=True)
class ModelInfo:
    """A model as reported by the provider's API (used to validate and suggest configuration)."""

    identifier: str
    display_name: str
    suggested_type: ModelType | None  # best guess; the administrator confirms it
    context_window: int | None = None
    input_cost_per_million: Decimal | None = None
    output_cost_per_million: Decimal | None = None
    details: dict[str, object] = field(default_factory=dict)


# --- Errors --------------------------------------------------------------------
# `retryable`: the same request may succeed if tried again later or on another model.


class ProviderError(Exception):
    retryable = False
    code = "provider_error"

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ProviderAuthError(ProviderError):
    """Invalid, revoked or unauthorised API key. Needs an administrator."""

    code = "auth_error"


class ProviderRateLimitError(ProviderError):
    """Too many requests right now."""

    retryable = True
    code = "rate_limited"


class ProviderQuotaError(ProviderError):
    """The account's quota or credit is used up."""

    retryable = True
    code = "quota_exceeded"


class ProviderTimeoutError(ProviderError):
    retryable = True
    code = "timeout"


class ProviderUnavailableError(ProviderError):
    """Network failure or a 5xx response."""

    retryable = True
    code = "unavailable"


class ModelNotFoundError(ProviderError):
    """The configured model identifier doesn't exist (anymore) at the provider."""

    code = "model_not_found"


class ProviderBadRequestError(ProviderError):
    """The provider rejected this specific request (e.g. too long)."""

    code = "bad_request"


class ContentBlockedError(ProviderError):
    """The provider's safety system refused the prompt or the answer."""

    code = "content_blocked"


class CapabilityNotSupportedError(ProviderError):
    code = "not_supported"
