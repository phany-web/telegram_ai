"""HTTP helpers shared by the REST-based provider adapters."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from app.services.ai.types import (
    ModelNotFoundError,
    ProviderAuthError,
    ProviderBadRequestError,
    ProviderError,
    ProviderQuotaError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

_QUOTA_HINTS = ("quota", "insufficient", "billing", "credit", "exceeded your current")


def error_message(response: httpx.Response) -> str:
    """Extract the provider's error text (never includes our API key)."""
    try:
        data = response.json()
    except ValueError:
        return response.text[:300] or response.reason_phrase
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        return str(error.get("message") or error.get("status") or error)[:500]
    if isinstance(error, str):
        return error[:500]
    return str(data)[:300]


def raise_for_status(response: httpx.Response) -> None:
    """Translate an HTTP error response into a typed ProviderError."""
    status = response.status_code
    if status < 400:
        return
    message = error_message(response)
    lowered = message.lower()
    if status in (401, 403) or "api key not valid" in lowered or "api_key_invalid" in lowered:
        raise ProviderAuthError(message, status_code=status)
    if status == 402 or (status == 429 and any(h in lowered for h in _QUOTA_HINTS)):
        raise ProviderQuotaError(message, status_code=status)
    if status == 429:
        raise ProviderRateLimitError(message, status_code=status)
    if status == 404:
        raise ModelNotFoundError(message, status_code=status)
    if status == 408 or status == 504:
        raise ProviderTimeoutError(message, status_code=status)
    if status >= 500:
        raise ProviderUnavailableError(message, status_code=status)
    raise ProviderBadRequestError(message, status_code=status)


def _network_error(exc: httpx.HTTPError) -> ProviderError:
    if isinstance(exc, httpx.TimeoutException):
        return ProviderTimeoutError(f"Request timed out ({type(exc).__name__})")
    return ProviderUnavailableError(f"Network error ({type(exc).__name__})")


async def request_json(client: httpx.AsyncClient, method: str, url: str, **kwargs: Any) -> Any:
    try:
        response = await client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise _network_error(exc) from exc
    raise_for_status(response)
    try:
        return response.json()
    except ValueError as exc:
        raise ProviderUnavailableError("Provider returned invalid JSON") from exc


async def request_bytes(client: httpx.AsyncClient, method: str, url: str, **kwargs: Any) -> tuple[bytes, str]:
    """Perform an HTTP request expecting a binary payload. Returns (bytes, content_type)."""
    try:
        response = await client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise _network_error(exc) from exc
    raise_for_status(response)
    content_type = response.headers.get("content-type", "application/octet-stream").split(";")[0].strip()
    return response.content, content_type


@asynccontextmanager
async def stream_sse(
    client: httpx.AsyncClient, method: str, url: str, **kwargs: Any
) -> AsyncIterator[AsyncIterator[dict[str, Any]]]:
    """Open a Server-Sent Events stream and yield an iterator of decoded `data:` JSON payloads."""
    try:
        async with client.stream(method, url, **kwargs) as response:
            if response.status_code >= 400:
                await response.aread()
                raise_for_status(response)

            async def events() -> AsyncIterator[dict[str, Any]]:
                try:
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue  # comments (": keep-alive"), event names, blank lines
                        payload = line[5:].strip()
                        if not payload or payload == "[DONE]":
                            continue
                        try:
                            yield json.loads(payload)
                        except ValueError:
                            continue
                except httpx.HTTPError as exc:
                    raise _network_error(exc) from exc

            yield events()
    except httpx.HTTPError as exc:
        raise _network_error(exc) from exc
