"""Google Gemini adapter (Gemini API REST, v1beta).

Endpoints used:
  GET  /v1beta/models                                   list models (paginated)
  POST /v1beta/models/{model}:generateContent           text
  POST /v1beta/models/{model}:streamGenerateContent?alt=sse   streamed text
Image generation, transcription and TTS are added in Phase 6.
"""

from __future__ import annotations

import base64
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.models.enums import MessageRole, ModelType, ProviderType
from app.services.ai.base import AIProvider
from app.services.ai.http import request_json, stream_sse
from app.services.ai.types import (
    Capability,
    ContentBlockedError,
    ImageRequest,
    ImageResult,
    ModelInfo,
    ProviderBadRequestError,
    ProviderUnavailableError,
    TextChunk,
    TextRequest,
    TextResult,
    TranscriptionRequest,
    TranscriptionResult,
)

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com"
_BLOCKED_FINISH = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "IMAGE_SAFETY"}
# Specialised model families that are not general chat models.
_NOT_CHAT = (
    "lyria",
    "robotics",
    "computer-use",
    "deep-research",
    "antigravity",
    "live",
    "native-audio",
    "genie",
)


def suggest_model_type(identifier: str, methods: list[str]) -> ModelType | None:
    """Best guess at what a Gemini model produces. The API doesn't say, so this uses the name."""
    name = identifier.lower()
    if "embedContent" in methods:
        return ModelType.EMBEDDING
    if "generateContent" not in methods:
        return None
    if "tts" in name:
        return ModelType.TTS
    if "image" in name or "banana" in name:
        return ModelType.IMAGE
    if "transcribe" in name:
        return ModelType.TRANSCRIPTION
    if any(word in name for word in _NOT_CHAT):
        return None
    return ModelType.TEXT


class GeminiProvider(AIProvider):
    provider_type = ProviderType.GEMINI
    capabilities = frozenset(
        {Capability.TEXT, Capability.STREAMING, Capability.IMAGE, Capability.TRANSCRIPTION}
    )

    def __init__(
        self,
        api_key: str,
        base_url: str | None = None,
        *,
        timeout: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=(base_url or DEFAULT_BASE_URL).rstrip("/"),
            # Key in a header, not the URL, so it never appears in access logs.
            headers={"x-goog-api-key": api_key},
            timeout=httpx.Timeout(timeout, connect=10.0),
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    # --- request building ---------------------------------------------------
    @staticmethod
    def _body(request: TextRequest) -> dict[str, Any]:
        contents = [
            {"role": "model" if m.role == MessageRole.ASSISTANT else "user", "parts": [{"text": m.content}]}
            for m in request.messages
            if m.role != MessageRole.SYSTEM
        ]
        system_parts = [m.content for m in request.messages if m.role == MessageRole.SYSTEM]
        if request.system_prompt:
            system_parts.insert(0, request.system_prompt)
        body: dict[str, Any] = {"contents": contents}
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        config: dict[str, Any] = {}
        if request.max_output_tokens:
            config["maxOutputTokens"] = request.max_output_tokens
        if request.temperature is not None:
            config["temperature"] = request.temperature
        if config:
            body["generationConfig"] = config
        return body

    @staticmethod
    def _model_path(model: str) -> str:
        return model if model.startswith("models/") else f"models/{model}"

    # --- response parsing ---------------------------------------------------
    @staticmethod
    def _usage(data: dict[str, Any]) -> tuple[int | None, int | None]:
        usage = data.get("usageMetadata")
        if not usage:
            return None, None
        output = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
        return usage.get("promptTokenCount", 0), output

    @staticmethod
    def _text_of(candidate: dict[str, Any]) -> str:
        parts = candidate.get("content", {}).get("parts", [])
        # Skip "thought" parts (internal reasoning summaries); keep only the answer.
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))

    @staticmethod
    def _check_blocked(data: dict[str, Any]) -> None:
        reason = data.get("promptFeedback", {}).get("blockReason")
        if reason:
            raise ContentBlockedError(f"Prompt blocked by Gemini ({reason})")

    async def generate_text(self, request: TextRequest) -> TextResult:
        data = await request_json(
            self._client,
            "POST",
            f"/v1beta/{self._model_path(request.model)}:generateContent",
            json=self._body(request),
        )
        self._check_blocked(data)
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderUnavailableError("Gemini returned no answer")
        candidate = candidates[0]
        text = self._text_of(candidate)
        finish = candidate.get("finishReason")
        if not text:
            if finish in _BLOCKED_FINISH:
                raise ContentBlockedError(f"Answer blocked by Gemini ({finish})")
            if finish == "MAX_TOKENS":
                raise ProviderBadRequestError("The output token limit was reached before any answer text")
            raise ProviderUnavailableError(f"Gemini returned an empty answer ({finish})")
        input_tokens, output_tokens = self._usage(data)
        return TextResult(
            text=text, input_tokens=input_tokens or 0, output_tokens=output_tokens or 0, finish_reason=finish
        )

    async def generate_image(self, request: ImageRequest) -> ImageResult:
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": request.prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"]},
        }
        data = await request_json(
            self._client,
            "POST",
            f"/v1beta/{self._model_path(request.model)}:generateContent",
            json=body,
        )
        self._check_blocked(data)
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderUnavailableError("Gemini returned no image")
        candidate = candidates[0]
        finish = candidate.get("finishReason")
        for part in candidate.get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                raw = base64.b64decode(inline["data"])
                mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                return ImageResult(data=raw, mime_type=mime)
        if finish in _BLOCKED_FINISH:
            raise ContentBlockedError(f"Image blocked by Gemini ({finish})")
        raise ProviderUnavailableError(f"Gemini returned no image data ({finish})")

    async def transcribe_audio(self, request: TranscriptionRequest) -> TranscriptionResult:
        prompt = "Transcribe this audio accurately in its original language. Return only the transcript text."
        if request.language:
            prompt += f" Expected language: {request.language}."
        body: dict[str, Any] = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": prompt},
                        {
                            "inlineData": {
                                "mimeType": request.mime_type,
                                "data": base64.b64encode(request.audio_bytes).decode("ascii"),
                            }
                        },
                    ],
                }
            ]
        }
        data = await request_json(
            self._client,
            "POST",
            f"/v1beta/{self._model_path(request.model)}:generateContent",
            json=body,
        )
        self._check_blocked(data)
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderUnavailableError("Gemini returned no transcription")
        text = self._text_of(candidates[0]).strip()
        if not text:
            finish = candidates[0].get("finishReason")
            if finish in _BLOCKED_FINISH:
                raise ContentBlockedError(f"Transcription blocked by Gemini ({finish})")
            raise ProviderUnavailableError("Gemini returned an empty transcription")
        return TranscriptionResult(text=text, language=request.language)

    async def stream_text(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        path = f"/v1beta/{self._model_path(request.model)}:streamGenerateContent"
        input_tokens = output_tokens = None
        produced = False
        last_finish = None
        async with stream_sse(
            self._client, "POST", path, params={"alt": "sse"}, json=self._body(request)
        ) as events:
            async for data in events:
                self._check_blocked(data)
                usage = self._usage(data)
                if usage[0] is not None:  # each event carries running totals; keep the latest
                    input_tokens, output_tokens = usage
                for candidate in data.get("candidates") or []:
                    last_finish = candidate.get("finishReason") or last_finish
                    text = self._text_of(candidate)
                    if text:
                        produced = True
                        yield TextChunk(text=text)
        if not produced and last_finish in _BLOCKED_FINISH:
            raise ContentBlockedError(f"Answer blocked by Gemini ({last_finish})")
        yield TextChunk(text="", input_tokens=input_tokens, output_tokens=output_tokens)

    async def list_models(self) -> list[ModelInfo]:
        models: list[ModelInfo] = []
        page_token: str | None = None
        while True:
            params: dict[str, Any] = {"pageSize": 1000}
            if page_token:
                params["pageToken"] = page_token
            data = await request_json(self._client, "GET", "/v1beta/models", params=params)
            for item in data.get("models", []):
                identifier = item["name"].removeprefix("models/")
                methods = item.get("supportedGenerationMethods", [])
                models.append(
                    ModelInfo(
                        identifier=identifier,
                        display_name=item.get("displayName") or identifier,
                        suggested_type=suggest_model_type(identifier, methods),
                        context_window=item.get("inputTokenLimit"),
                        details={"methods": methods, "output_token_limit": item.get("outputTokenLimit")},
                    )
                )
            page_token = data.get("nextPageToken")
            if not page_token:
                return models
