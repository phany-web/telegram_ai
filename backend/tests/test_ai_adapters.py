"""Provider adapter tests: real adapter code against a fake HTTP transport (no network, no cost)."""

from __future__ import annotations

import json
from decimal import Decimal

import httpx
import pytest

from app.models.enums import MessageRole, ModelType
from app.services.ai.gemini import GeminiProvider, suggest_model_type
from app.services.ai.openai_compat import OpenAIProvider, OpenRouterProvider, suggest_openai_model_type
from app.services.ai.types import (
    ChatMessage,
    ContentBlockedError,
    ModelNotFoundError,
    ProviderAuthError,
    ProviderBadRequestError,
    ProviderQuotaError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    TextRequest,
)

KEY = "test-key-123"


class Recorder:
    """httpx transport handler that records requests and replies with a scripted response."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    @property
    def last_json(self):
        return json.loads(self.requests[-1].content)


def gemini(*responses):
    rec = Recorder(*responses)
    return GeminiProvider(KEY, transport=httpx.MockTransport(rec)), rec


def openai(*responses):
    rec = Recorder(*responses)
    return OpenAIProvider(KEY, transport=httpx.MockTransport(rec)), rec


def openrouter(*responses):
    rec = Recorder(*responses)
    return OpenRouterProvider(KEY, transport=httpx.MockTransport(rec)), rec


def sse(*events) -> httpx.Response:
    body = "".join(f"data: {e if isinstance(e, str) else json.dumps(e)}\n\n" for e in events)
    return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})


REQUEST = TextRequest(
    model="gemini-x",
    system_prompt="Be brief.",
    messages=[
        ChatMessage(MessageRole.USER, "Hi"),
        ChatMessage(MessageRole.ASSISTANT, "Hello!"),
        ChatMessage(MessageRole.USER, "How are you?"),
    ],
    max_output_tokens=100,
)

GEMINI_OK = {
    "candidates": [
        {
            "content": {
                "parts": [{"text": "thinking...", "thought": True}, {"text": "Fine, "}, {"text": "thanks."}]
            },
            "finishReason": "STOP",
        }
    ],
    "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 3, "thoughtsTokenCount": 20},
}


# --- Gemini ------------------------------------------------------------------------


async def test_gemini_request_format_and_parsing():
    provider, rec = gemini(httpx.Response(200, json=GEMINI_OK))
    result = await provider.generate_text(REQUEST)

    req = rec.requests[0]
    assert req.url.path == "/v1beta/models/gemini-x:generateContent"
    assert req.headers["x-goog-api-key"] == KEY
    assert KEY not in str(req.url)  # key never in the URL (it would end up in logs)
    body = rec.last_json
    assert body["systemInstruction"] == {"parts": [{"text": "Be brief."}]}
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    assert body["generationConfig"] == {"maxOutputTokens": 100}

    assert result.text == "Fine, thanks."  # thought part skipped
    assert (result.input_tokens, result.output_tokens) == (12, 23)  # thinking tokens are billed output
    await provider.aclose()


async def test_gemini_blocked_prompt():
    provider, _ = gemini(httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}))
    with pytest.raises(ContentBlockedError):
        await provider.generate_text(REQUEST)


async def test_gemini_blocked_answer():
    data = {"candidates": [{"content": {"parts": []}, "finishReason": "SAFETY"}]}
    provider, _ = gemini(httpx.Response(200, json=data))
    with pytest.raises(ContentBlockedError):
        await provider.generate_text(REQUEST)


async def test_gemini_max_tokens_without_text():
    data = {"candidates": [{"content": {"parts": []}, "finishReason": "MAX_TOKENS"}]}
    provider, _ = gemini(httpx.Response(200, json=data))
    with pytest.raises(ProviderBadRequestError):
        await provider.generate_text(REQUEST)


def _gemini_error(code: int, message: str, status: str) -> httpx.Response:
    return httpx.Response(code, json={"error": {"code": code, "message": message, "status": status}})


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (
            _gemini_error(400, "API key not valid. Please pass a valid API key.", "INVALID_ARGUMENT"),
            ProviderAuthError,
        ),
        (_gemini_error(403, "Permission denied", "PERMISSION_DENIED"), ProviderAuthError),
        (_gemini_error(429, "You exceeded your current quota", "RESOURCE_EXHAUSTED"), ProviderQuotaError),
        (_gemini_error(429, "Too many requests", "RESOURCE_EXHAUSTED"), ProviderRateLimitError),
        (_gemini_error(404, "models/x is not found", "NOT_FOUND"), ModelNotFoundError),
        (_gemini_error(503, "The model is overloaded", "UNAVAILABLE"), ProviderUnavailableError),
        (_gemini_error(504, "Deadline exceeded", "DEADLINE_EXCEEDED"), ProviderTimeoutError),
        (_gemini_error(400, "Request too long", "INVALID_ARGUMENT"), ProviderBadRequestError),
        (httpx.ConnectError("boom"), ProviderUnavailableError),
        (httpx.ReadTimeout("slow"), ProviderTimeoutError),
    ],
)
async def test_gemini_error_mapping(response, error):
    provider, _ = gemini(response)
    with pytest.raises(error):
        await provider.generate_text(REQUEST)


async def test_gemini_streaming_collects_text_and_final_usage():
    provider, rec = gemini(
        sse(
            {
                "candidates": [{"content": {"parts": [{"text": "Hel"}]}}],
                "usageMetadata": {"promptTokenCount": 5},
            },
            {
                "candidates": [{"content": {"parts": [{"text": "lo"}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 2},
            },
        )
    )
    chunks = [c async for c in provider.stream_text(REQUEST)]
    assert rec.requests[0].url.params["alt"] == "sse"
    assert "".join(c.text for c in chunks) == "Hello"
    assert (chunks[-1].input_tokens, chunks[-1].output_tokens) == (5, 2)


async def test_gemini_stream_error_status():
    provider, _ = gemini(_gemini_error(429, "Too many requests", "RESOURCE_EXHAUSTED"))
    with pytest.raises(ProviderRateLimitError):
        [c async for c in provider.stream_text(REQUEST)]


async def test_gemini_list_models_follows_pages():
    page1 = {
        "models": [
            {
                "name": "models/gemini-a",
                "displayName": "A",
                "inputTokenLimit": 1000,
                "supportedGenerationMethods": ["generateContent"],
            }
        ],
        "nextPageToken": "p2",
    }
    page2 = {
        "models": [
            {
                "name": "models/gemini-a-tts",
                "displayName": "A TTS",
                "supportedGenerationMethods": ["generateContent"],
            }
        ]
    }
    provider, rec = gemini(httpx.Response(200, json=page1), httpx.Response(200, json=page2))
    models = await provider.list_models()
    assert [m.identifier for m in models] == ["gemini-a", "gemini-a-tts"]
    assert [m.suggested_type for m in models] == [ModelType.TEXT, ModelType.TTS]
    assert models[0].context_window == 1000
    assert rec.requests[1].url.params["pageToken"] == "p2"


@pytest.mark.parametrize(
    ("identifier", "methods", "expected"),
    [
        ("gemini-flash-latest", ["generateContent"], ModelType.TEXT),
        ("gemini-3-pro-image", ["generateContent"], ModelType.IMAGE),
        ("nano-banana-pro-preview", ["generateContent"], ModelType.IMAGE),
        ("gemini-3.8-flash-tts", ["generateContent"], ModelType.TTS),
        ("gemini-transcribe-1", ["generateContent"], ModelType.TRANSCRIPTION),
        ("gemini-embedding-2", ["embedContent"], ModelType.EMBEDDING),
        ("lyria-4", ["generateContent"], None),
        ("gemini-4-live", ["bidiGenerateContent"], None),
    ],
)
def test_gemini_type_suggestions(identifier, methods, expected):
    assert suggest_model_type(identifier, methods) == expected


# --- OpenAI ---------------------------------------------------------------------------


OPENAI_OK = {
    "choices": [{"message": {"role": "assistant", "content": "Fine."}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 9, "completion_tokens": 2},
}


async def test_openai_request_format_and_parsing():
    provider, rec = openai(httpx.Response(200, json=OPENAI_OK))
    result = await provider.generate_text(REQUEST)
    req = rec.requests[0]
    assert str(req.url) == "https://api.openai.com/v1/chat/completions"
    assert req.headers["authorization"] == f"Bearer {KEY}"
    body = rec.last_json
    assert body["messages"][0] == {"role": "system", "content": "Be brief."}
    assert [m["role"] for m in body["messages"][1:]] == ["user", "assistant", "user"]
    assert body["max_completion_tokens"] == 100 and "max_tokens" not in body
    assert "temperature" not in body  # left to the model default unless set
    assert (result.text, result.input_tokens, result.output_tokens) == ("Fine.", 9, 2)


@pytest.mark.parametrize(
    ("status", "payload", "error"),
    [
        (
            401,
            {"error": {"message": "Incorrect API key", "type": "invalid_request_error"}},
            ProviderAuthError,
        ),
        (
            429,
            {"error": {"message": "You exceeded your current quota", "code": "insufficient_quota"}},
            ProviderQuotaError,
        ),
        (
            429,
            {"error": {"message": "Rate limit reached for requests", "code": "rate_limit_exceeded"}},
            ProviderRateLimitError,
        ),
        (500, {"error": {"message": "server error"}}, ProviderUnavailableError),
    ],
)
async def test_openai_error_mapping(status, payload, error):
    provider, _ = openai(httpx.Response(status, json=payload))
    with pytest.raises(error):
        await provider.generate_text(REQUEST)


async def test_openai_content_filter():
    data = {"choices": [{"message": {"content": None, "refusal": "I can't help"}, "finish_reason": "stop"}]}
    provider, _ = openai(httpx.Response(200, json=data))
    with pytest.raises(ContentBlockedError):
        await provider.generate_text(REQUEST)


async def test_openai_streaming():
    provider, rec = openai(
        sse(
            {"choices": [{"delta": {"role": "assistant"}}]},
            {"choices": [{"delta": {"content": "Hi"}}]},
            {"choices": [{"delta": {"content": " there"}, "finish_reason": "stop"}]},
            {"choices": [], "usage": {"prompt_tokens": 4, "completion_tokens": 2}},
            "[DONE]",
        )
    )
    chunks = [c async for c in provider.stream_text(REQUEST)]
    assert rec.last_json["stream"] is True
    assert rec.last_json["stream_options"] == {"include_usage": True}
    assert "".join(c.text for c in chunks) == "Hi there"
    assert (chunks[-1].input_tokens, chunks[-1].output_tokens) == (4, 2)


@pytest.mark.parametrize(
    ("identifier", "expected"),
    [
        ("gpt-5-mini", ModelType.TEXT),
        ("gpt-image-1", ModelType.IMAGE),
        ("whisper-1", ModelType.TRANSCRIPTION),
        ("gpt-4o-mini-tts", ModelType.TTS),
        ("text-embedding-3-small", ModelType.EMBEDDING),
        ("omni-moderation-latest", None),
    ],
)
def test_openai_type_suggestions(identifier, expected):
    assert suggest_openai_model_type(identifier) == expected


# --- OpenRouter ---------------------------------------------------------------------------


async def test_openrouter_uses_max_tokens_and_title_header():
    provider, rec = openrouter(httpx.Response(200, json=OPENAI_OK))
    await provider.generate_text(REQUEST)
    assert str(rec.requests[0].url) == "https://openrouter.ai/api/v1/chat/completions"
    assert rec.requests[0].headers["x-title"] == "Telegram AI Assistant"
    assert rec.last_json["max_tokens"] == 100


async def test_openrouter_out_of_credits_is_quota_error():
    provider, _ = openrouter(httpx.Response(402, json={"error": {"message": "Insufficient credits"}}))
    with pytest.raises(ProviderQuotaError):
        await provider.generate_text(REQUEST)


async def test_openrouter_error_inside_stream():
    provider, _ = openrouter(sse({"error": {"message": "upstream failed"}}))
    with pytest.raises(ProviderUnavailableError):
        [c async for c in provider.stream_text(REQUEST)]


async def test_openrouter_list_models_pricing_and_types():
    data = {
        "data": [
            {
                "id": "vendor/text-model",
                "name": "Text",
                "context_length": 128000,
                "architecture": {"output_modalities": ["text"]},
                "pricing": {"prompt": "0.0000001", "completion": "0.0000004"},
            },
            {
                "id": "vendor/image-model",
                "name": "Img",
                "architecture": {"output_modalities": ["image", "text"]},
                "pricing": {"prompt": "-1", "completion": "0"},
            },
        ]
    }
    provider, _ = openrouter(httpx.Response(200, json=data))
    text_model, image_model = await provider.list_models()
    assert text_model.suggested_type == ModelType.TEXT
    assert text_model.input_cost_per_million == Decimal("0.1")
    assert text_model.output_cost_per_million == Decimal("0.4")
    assert text_model.context_window == 128000
    assert image_model.suggested_type == ModelType.IMAGE
    assert image_model.input_cost_per_million is None  # "-1" means variable pricing
