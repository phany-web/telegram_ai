"""Adapters for OpenAI and OpenRouter, which share the Chat Completions API format.

Endpoints used:
  GET  {base}/models               list models
  POST {base}/chat/completions     text (and streamed text with "stream": true)
OpenAI image generation, transcription and TTS are added in Phase 6.
"""

from __future__ import annotations

import base64
from collections.abc import AsyncIterator
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.models.enums import ModelType, ProviderType
from app.services.ai.base import AIProvider
from app.services.ai.http import request_bytes, request_json, stream_sse
from app.services.ai.types import (
    Capability,
    ContentBlockedError,
    ImageRequest,
    ImageResult,
    ModelInfo,
    ProviderUnavailableError,
    TextChunk,
    TextRequest,
    TextResult,
    TranscriptionRequest,
    TranscriptionResult,
    TTSRequest,
    TTSResult,
)


class OpenAICompatibleProvider(AIProvider):
    default_base_url: str
    capabilities = frozenset({Capability.TEXT, Capability.STREAMING})
    max_tokens_field = "max_tokens"

    def __init__(
        self,
        api_key: str,
        base_url: str | None = None,
        *,
        timeout: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=(base_url or self.default_base_url).rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}", **self.extra_headers()},
            timeout=httpx.Timeout(timeout, connect=10.0),
            transport=transport,
        )

    def extra_headers(self) -> dict[str, str]:
        return {}

    async def aclose(self) -> None:
        await self._client.aclose()

    def _body(self, request: TextRequest, *, stream: bool = False) -> dict[str, Any]:
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages += [{"role": m.role.value, "content": m.content} for m in request.messages]
        body: dict[str, Any] = {"model": request.model, "messages": messages}
        if request.max_output_tokens:
            body[self.max_tokens_field] = request.max_output_tokens
        if request.temperature is not None:
            body["temperature"] = request.temperature
        if stream:
            body["stream"] = True
            body["stream_options"] = {"include_usage": True}
        return body

    async def generate_text(self, request: TextRequest) -> TextResult:
        data = await request_json(self._client, "POST", "/chat/completions", json=self._body(request))
        choices = data.get("choices") or []
        if not choices:
            raise ProviderUnavailableError("Provider returned no answer")
        choice = choices[0]
        message = choice.get("message") or {}
        text = message.get("content") or ""
        finish = choice.get("finish_reason")
        if not text:
            if finish == "content_filter" or message.get("refusal"):
                raise ContentBlockedError("The provider refused to answer this request")
            raise ProviderUnavailableError(f"Provider returned an empty answer ({finish})")
        usage = data.get("usage") or {}
        return TextResult(
            text=text,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            finish_reason=finish,
        )

    async def stream_text(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        input_tokens = output_tokens = None
        produced = False
        filtered = False
        async with stream_sse(
            self._client, "POST", "/chat/completions", json=self._body(request, stream=True)
        ) as events:
            async for data in events:
                if "error" in data:  # OpenRouter can report errors inside the stream
                    raise ProviderUnavailableError(str(data["error"].get("message", "stream error"))[:300])
                usage = data.get("usage")
                if usage:
                    input_tokens, output_tokens = usage.get("prompt_tokens"), usage.get("completion_tokens")
                for choice in data.get("choices") or []:
                    filtered = filtered or choice.get("finish_reason") == "content_filter"
                    text = (choice.get("delta") or {}).get("content")
                    if text:
                        produced = True
                        yield TextChunk(text=text)
        if not produced and filtered:
            raise ContentBlockedError("The provider refused to answer this request")
        yield TextChunk(text="", input_tokens=input_tokens, output_tokens=output_tokens)

    async def list_models(self) -> list[ModelInfo]:
        data = await request_json(self._client, "GET", "/models")
        return [self._model_info(item) for item in data.get("data", [])]

    def _model_info(self, item: dict[str, Any]) -> ModelInfo:
        raise NotImplementedError


def suggest_openai_model_type(identifier: str) -> ModelType | None:
    """OpenAI's /models gives only ids, so the type is guessed from the name."""
    name = identifier.lower()
    if "embedding" in name:
        return ModelType.EMBEDDING
    if "tts" in name:
        return ModelType.TTS
    if "whisper" in name or "transcribe" in name:
        return ModelType.TRANSCRIPTION
    if "dall-e" in name or "image" in name:
        return ModelType.IMAGE
    if any(word in name for word in ("moderation", "realtime", "audio", "search", "babbage", "davinci")):
        return None
    return ModelType.TEXT


class OpenAIProvider(OpenAICompatibleProvider):
    provider_type = ProviderType.OPENAI
    default_base_url = "https://api.openai.com/v1"
    capabilities = frozenset(
        {Capability.TEXT, Capability.STREAMING, Capability.IMAGE, Capability.TRANSCRIPTION, Capability.TTS}
    )
    # Newer OpenAI models reject "max_tokens" and require this name.
    max_tokens_field = "max_completion_tokens"

    def _model_info(self, item: dict[str, Any]) -> ModelInfo:
        identifier = item["id"]
        return ModelInfo(
            identifier=identifier,
            display_name=identifier,
            suggested_type=suggest_openai_model_type(identifier),
            details={"owned_by": item.get("owned_by")},
        )

    async def generate_image(self, request: ImageRequest) -> ImageResult:
        body: dict[str, Any] = {
            "model": request.model,
            "prompt": request.prompt,
            "n": 1,
            "response_format": "b64_json",
        }
        if request.size:
            body["size"] = request.size
        data = await request_json(self._client, "POST", "/images/generations", json=body)
        items = data.get("data") or []
        if not items:
            raise ProviderUnavailableError("OpenAI returned no image")
        first = items[0]
        b64 = first.get("b64_json")
        if not b64:
            raise ProviderUnavailableError("OpenAI returned no base64 image payload")
        return ImageResult(
            data=base64.b64decode(b64),
            mime_type="image/png",
            revised_prompt=first.get("revised_prompt"),
        )

    async def transcribe_audio(self, request: TranscriptionRequest) -> TranscriptionResult:
        form_data: dict[str, str] = {"model": request.model}
        if request.language:
            form_data["language"] = request.language
        data = await request_json(
            self._client,
            "POST",
            "/audio/transcriptions",
            data=form_data,
            files={"file": (request.filename, request.audio_bytes, request.mime_type)},
        )
        text = str(data.get("text") or "").strip()
        if not text:
            raise ProviderUnavailableError("OpenAI returned an empty transcription")
        return TranscriptionResult(text=text, language=data.get("language") or request.language)

    async def text_to_speech(self, request: TTSRequest) -> TTSResult:
        body = {
            "model": request.model,
            "input": request.text,
            "voice": request.voice or "alloy",
            "response_format": "mp3",
        }
        audio_bytes, content_type = await request_bytes(self._client, "POST", "/audio/speech", json=body)
        if not audio_bytes:
            raise ProviderUnavailableError("OpenAI returned empty audio")
        return TTSResult(
            audio_bytes=audio_bytes, mime_type=content_type or "audio/mpeg", filename="reply.mp3"
        )


def _per_million(value: object) -> Decimal | None:
    """OpenRouter prices are USD per token as strings; convert to USD per 1M tokens."""
    try:
        price = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if price < 0:  # OpenRouter uses -1 for "variable" pricing
        return None
    return (price * 1_000_000).quantize(Decimal("0.000001"))


class OpenRouterProvider(OpenAICompatibleProvider):
    provider_type = ProviderType.OPENROUTER
    default_base_url = "https://openrouter.ai/api/v1"

    def extra_headers(self) -> dict[str, str]:
        # Optional attribution headers recommended by OpenRouter.
        return {"X-Title": "Telegram AI Assistant"}

    def _model_info(self, item: dict[str, Any]) -> ModelInfo:
        architecture = item.get("architecture") or {}
        outputs = architecture.get("output_modalities") or []
        if "image" in outputs:
            suggested: ModelType | None = ModelType.IMAGE
        elif outputs == ["text"] or not outputs:
            suggested = ModelType.TEXT
        else:
            suggested = None
        pricing = item.get("pricing") or {}
        return ModelInfo(
            identifier=item["id"],
            display_name=item.get("name") or item["id"],
            suggested_type=suggested,
            context_window=item.get("context_length"),
            input_cost_per_million=_per_million(pricing.get("prompt")),
            output_cost_per_million=_per_million(pricing.get("completion")),
            details={"input_modalities": architecture.get("input_modalities"), "output_modalities": outputs},
        )
