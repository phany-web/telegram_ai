"""AI Router: picks the model, calls the provider, retries or falls back, and records usage.

Models are tried in this order, each followed by its fallback chain (duplicates skipped):
  1. the model explicitly requested (e.g. the conversation's model)
  2. the user's default model (user_settings.default_model_id)
  3. the global default model for the request's model type
  4. any remaining usable models of the same type (automatic fallback)

"Usable" means: enabled, the right model type, and its provider is active.

Failure handling per model:
  * timeout / provider outage   -> retry the same model (ai_transient_retries times), then fall back
  * rate limit / quota used up  -> fall back immediately
  * invalid API key             -> mark the provider as "error" (an admin must fix it), fall back
  * model not found / bad request -> fall back
  * content blocked by safety   -> stop; do not shop around for a model that will answer
Every attempt is written to usage_logs. If nothing can answer, AIUnavailableError is raised,
so callers can tell the user politely. A fake answer is never returned.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AIModel, UsageLog
from app.models.enums import ModelType, ProviderStatus, RequestStatus, RequestType
from app.repositories.ai import AIRepository, is_usable
from app.services.ai.base import AIProvider
from app.services.ai.cost import estimate_cost
from app.services.ai.registry import ProviderRegistry
from app.services.ai.registry import registry as default_registry
from app.services.ai.types import (
    ChatMessage,
    ContentBlockedError,
    ImageRequest,
    ImageResult,
    ProviderAuthError,
    ProviderError,
    ProviderQuotaError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    TextRequest,
    TextResult,
    TranscriptionRequest,
    TranscriptionResult,
    TTSRequest,
    TTSResult,
)
from app.services.limits import (
    ConcurrencyLimitError,
    RateLimiter,
    get_int_setting,
    is_provider_within_daily_quota,
)

T = TypeVar("T")

logger = logging.getLogger(__name__)

_TRANSIENT = (ProviderTimeoutError, ProviderUnavailableError)
_STATUS_BY_ERROR: dict[type[ProviderError], RequestStatus] = {
    ProviderTimeoutError: RequestStatus.TIMEOUT,
    ProviderRateLimitError: RequestStatus.RATE_LIMITED,
    ProviderQuotaError: RequestStatus.QUOTA_EXCEEDED,
}


class AIUnavailableError(Exception):
    """No configured model could answer right now."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class AIContentBlockedError(Exception):
    """The provider's safety system refused the request."""


@dataclass(slots=True)
class RoutedTextResult:
    text: str
    model: AIModel
    input_tokens: int
    output_tokens: int
    used_fallback: bool


@dataclass(slots=True)
class RoutedImageResult:
    data: bytes
    mime_type: str
    model: AIModel
    revised_prompt: str | None
    used_fallback: bool


@dataclass(slots=True)
class RoutedTranscriptionResult:
    text: str
    language: str | None
    model: AIModel
    used_fallback: bool


@dataclass(slots=True)
class RoutedTTSResult:
    audio_bytes: bytes
    mime_type: str
    filename: str
    model: AIModel
    used_fallback: bool


class AIRouter:
    def __init__(
        self,
        db: AsyncSession,
        registry: ProviderRegistry | None = None,
        *,
        retry_delay: float = 1.0,
        rate_limiter: RateLimiter | None = None,
    ) -> None:
        settings = get_settings()
        self.db = db
        self.repo = AIRepository(db)
        self.registry = registry or default_registry
        self.rate_limiter = rate_limiter
        self.timeout = settings.ai_request_timeout_seconds
        self.transient_retries = settings.ai_transient_retries
        self.max_fallback_depth = settings.ai_max_fallback_depth
        self.retry_delay = retry_delay

    async def resolve_candidates(
        self, model_type: ModelType, *, model_id: int | None = None, user_id: int | None = None
    ) -> list[AIModel]:
        """Ordered, de-duplicated list of usable models to try."""
        starts: list[AIModel | None] = []
        if model_id is not None:
            starts.append(await self.repo.get_model(model_id))
        if user_id is not None:
            user_model_id = await self.repo.get_user_default_model_id(user_id)
            if user_model_id is not None and user_model_id != model_id:
                starts.append(await self.repo.get_model(user_model_id))
        starts.append(await self.repo.get_default_model(model_type))
        starts.extend(await self.repo.list_usable_models(model_type))

        candidates: list[AIModel] = []
        seen: set[int] = set()
        for start in starts:
            model, hops = start, 0
            # Follow the fallback chain; `seen` also protects against cycles.
            while model is not None and model.id not in seen and hops <= self.max_fallback_depth:
                seen.add(model.id)
                if is_usable(model, model_type):
                    candidates.append(model)
                model = (
                    await self.repo.get_model(model.fallback_model_id) if model.fallback_model_id else None
                )
                hops += 1
        return candidates

    async def _run_with_fallback(
        self,
        model_type: ModelType,
        *,
        request_type: RequestType,
        user_id: int | None,
        model_id: int | None,
        call: Callable[[AIProvider, AIModel], Awaitable[T]],
        extract_tokens: Callable[[T], tuple[int, int]] | None = None,
    ) -> tuple[T, AIModel, bool]:
        candidates = await self.resolve_candidates(model_type, model_id=model_id, user_id=user_id)
        if not candidates:
            raise AIUnavailableError("no_model_configured")

        limiter = self.rate_limiter or RateLimiter()
        settings = get_settings()
        global_rpm = await get_int_setting(self.db, "global_rpm", settings.global_rate_limit_rpm)
        if not await limiter.check_global_limit(rpm=global_rpm):
            raise AIUnavailableError("global_rate_limited")

        max_conc = await get_int_setting(self.db, "max_concurrent_ai", settings.max_concurrent_ai_requests)
        try:
            async with limiter.concurrency_slot(max_concurrent=max_conc):
                return await self._execute_candidates(
                    candidates,
                    request_type=request_type,
                    user_id=user_id,
                    call=call,
                    extract_tokens=extract_tokens,
                )
        except ConcurrencyLimitError as exc:
            raise AIUnavailableError("concurrency_limited") from exc

    async def _execute_candidates(
        self,
        candidates: list[AIModel],
        *,
        request_type: RequestType,
        user_id: int | None,
        call: Callable[[AIProvider, AIModel], Awaitable[T]],
        extract_tokens: Callable[[T], tuple[int, int]] | None,
    ) -> tuple[T, AIModel, bool]:
        last_reason = "unavailable"
        checked_quotas: dict[int, bool] = {}
        for index, model in enumerate(candidates):
            if model.provider.status != ProviderStatus.ACTIVE:
                continue  # marked as failing earlier in this request
            within_quota = checked_quotas.get(model.provider_id)
            if within_quota is None:
                within_quota = await is_provider_within_daily_quota(self.db, model.provider_id)
                checked_quotas[model.provider_id] = within_quota
            if not within_quota:
                logger.warning(
                    "Provider %s daily quota reached; skipping model=%s", model.provider_id, model.id
                )
                self._log_usage(
                    model,
                    user_id,
                    request_type,
                    RequestStatus.QUOTA_EXCEEDED,
                    time.perf_counter(),
                    error_code="provider_daily_quota",
                )
                last_reason = "provider_daily_quota"
                continue
            for attempt in range(1 + self.transient_retries):
                started = time.perf_counter()
                try:
                    provider = await self.registry.get(model.provider)
                    async with asyncio.timeout(self.timeout):
                        result = await call(provider, model)
                except TimeoutError:
                    error: ProviderError = ProviderTimeoutError(f"No answer within {self.timeout:.0f}s")
                except ProviderError as exc:
                    error = exc
                except Exception as exc:
                    logger.exception(
                        "Unexpected error calling model=%s provider=%s", model.id, model.provider_id
                    )
                    error = ProviderUnavailableError(f"Unexpected error ({type(exc).__name__})")
                else:
                    in_tok, out_tok = extract_tokens(result) if extract_tokens else (0, 0)
                    self._log_usage(
                        model,
                        user_id,
                        request_type,
                        RequestStatus.SUCCESS,
                        started,
                        in_tok,
                        out_tok,
                    )
                    return result, model, index > 0

                self._log_usage(
                    model,
                    user_id,
                    request_type,
                    _STATUS_BY_ERROR.get(type(error), RequestStatus.ERROR),
                    started,
                    error_code=error.code,
                )
                logger.warning(
                    "AI request failed: model=%s provider=%s error=%s attempt=%s",
                    model.id,
                    model.provider_id,
                    error.code,
                    attempt + 1,
                )
                last_reason = error.code
                if isinstance(error, ContentBlockedError):
                    raise AIContentBlockedError(error.message) from error
                if isinstance(error, ProviderAuthError):
                    self._mark_provider_failed(model, error)
                    await self.db.flush()  # persist now, not only if the caller commits
                    break
                if isinstance(error, _TRANSIENT) and attempt < self.transient_retries:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))
                    continue
                break  # rate limit, quota, bad request, model not found: try the next model

        raise AIUnavailableError(last_reason)

    async def generate_text(
        self,
        messages: list[ChatMessage],
        *,
        request_type: RequestType,
        user_id: int | None = None,
        model_id: int | None = None,
        system_prompt: str | None = None,
        max_output_tokens: int | None = None,
        temperature: float | None = None,
    ) -> RoutedTextResult:
        async def _call(provider: AIProvider, model: AIModel) -> TextResult:
            effective_system_prompt = system_prompt
            if system_prompt is not None and request_type == RequestType.CHAT:
                effective_system_prompt = (
                    f"{system_prompt}\n\n"
                    f"Runtime Context: You are currently answering using the configured AI model "
                    f'"{model.display_name}" (API model ID: {model.model_identifier}). '
                    "If the user asks which AI model they are using, state this model name and ID "
                    "directly and accurately."
                )
            text_result = await provider.generate_text(
                TextRequest(
                    model=model.model_identifier,
                    messages=messages,
                    system_prompt=effective_system_prompt,
                    max_output_tokens=max_output_tokens,
                    temperature=temperature,
                )
            )
            if not text_result.text or not text_result.text.strip():
                raise ProviderUnavailableError("Provider returned an empty response")
            return text_result

        result, model, used_fallback = await self._run_with_fallback(
            ModelType.TEXT,
            request_type=request_type,
            user_id=user_id,
            model_id=model_id,
            call=_call,
            extract_tokens=lambda r: (r.input_tokens, r.output_tokens),
        )
        return RoutedTextResult(
            text=result.text,
            model=model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            used_fallback=used_fallback,
        )

    async def generate_image(
        self,
        prompt: str,
        *,
        user_id: int | None = None,
        model_id: int | None = None,
        size: str | None = None,
    ) -> RoutedImageResult:
        async def _call(provider: AIProvider, model: AIModel) -> ImageResult:
            return await provider.generate_image(
                ImageRequest(model=model.model_identifier, prompt=prompt, size=size)
            )

        result, model, used_fallback = await self._run_with_fallback(
            ModelType.IMAGE,
            request_type=RequestType.IMAGE,
            user_id=user_id,
            model_id=model_id,
            call=_call,
        )
        return RoutedImageResult(
            data=result.data,
            mime_type=result.mime_type,
            model=model,
            revised_prompt=result.revised_prompt,
            used_fallback=used_fallback,
        )

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        *,
        mime_type: str = "audio/ogg",
        filename: str = "voice.ogg",
        language: str | None = None,
        user_id: int | None = None,
        model_id: int | None = None,
    ) -> RoutedTranscriptionResult:
        async def _call(provider: AIProvider, model: AIModel) -> TranscriptionResult:
            return await provider.transcribe_audio(
                TranscriptionRequest(
                    model=model.model_identifier,
                    audio_bytes=audio_bytes,
                    mime_type=mime_type,
                    filename=filename,
                    language=language,
                )
            )

        result, model, used_fallback = await self._run_with_fallback(
            ModelType.TRANSCRIPTION,
            request_type=RequestType.TRANSCRIPTION,
            user_id=user_id,
            model_id=model_id,
            call=_call,
        )
        return RoutedTranscriptionResult(
            text=result.text,
            language=result.language,
            model=model,
            used_fallback=used_fallback,
        )

    async def text_to_speech(
        self,
        text: str,
        *,
        voice: str | None = None,
        user_id: int | None = None,
        model_id: int | None = None,
    ) -> RoutedTTSResult:
        async def _call(provider: AIProvider, model: AIModel) -> TTSResult:
            return await provider.text_to_speech(
                TTSRequest(model=model.model_identifier, text=text, voice=voice)
            )

        result, model, used_fallback = await self._run_with_fallback(
            ModelType.TTS,
            request_type=RequestType.TTS,
            user_id=user_id,
            model_id=model_id,
            call=_call,
        )
        return RoutedTTSResult(
            audio_bytes=result.audio_bytes,
            mime_type=result.mime_type,
            filename=result.filename,
            model=model,
            used_fallback=used_fallback,
        )

    # --- helpers ------------------------------------------------------------------
    def _log_usage(
        self,
        model: AIModel,
        user_id: int | None,
        request_type: RequestType,
        status: RequestStatus,
        started: float,
        input_tokens: int = 0,
        output_tokens: int = 0,
        *,
        error_code: str | None = None,
    ) -> None:
        self.db.add(
            UsageLog(
                user_id=user_id,
                provider_id=model.provider_id,
                model_id=model.id,
                request_type=request_type,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost=estimate_cost(model, input_tokens, output_tokens),
                response_time_ms=int((time.perf_counter() - started) * 1000),
                status=status,
                error_code=error_code,
            )
        )

    @staticmethod
    def _mark_provider_failed(model: AIModel, error: ProviderError) -> None:
        provider = model.provider
        logger.error("Provider %s disabled after authentication failure", provider.id)
        provider.status = ProviderStatus.ERROR
        provider.last_error = error.message[:500]
        provider.last_health_check_at = datetime.now(UTC)
