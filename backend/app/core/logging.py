"""Logging setup.

Logs go to stdout so Docker can collect them. A filter redacts anything that looks
like a Telegram bot token or a common AI provider key, as a safety net in case a
secret ends up in an exception message.
"""

from __future__ import annotations

import logging
import re
import sys
from collections import deque
from datetime import UTC, datetime
from typing import Any

_SECRET_PATTERNS = [
    # Telegram bot token. No leading \b: in API URLs it follows "bot" directly (/bot123:AA…).
    re.compile(r"(?<!\d)\d{6,12}:[A-Za-z0-9_-]{30,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),  # OpenAI / OpenRouter style keys
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),  # Google API keys
]


def redact(text: str) -> str:
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


class RedactSecretsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = None
        return True


class RingBufferHandler(logging.Handler):
    """Keeps the most recent redacted log entries in memory for the admin system-logs endpoint."""

    def __init__(self, maxlen: int = 500) -> None:
        super().__init__()
        self.entries: deque[dict[str, Any]] = deque(maxlen=maxlen)

    def emit(self, record: logging.LogRecord) -> None:
        self.entries.append(
            {
                "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": redact(record.getMessage()),
            }
        )


_ring_buffer = RingBufferHandler(maxlen=500)
_ring_buffer.addFilter(RedactSecretsFilter())


def get_recent_logs(*, level: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    items = list(_ring_buffer.entries)
    if level:
        wanted = level.upper()
        items = [e for e in items if e["level"] == wanted]
    return list(reversed(items[-limit:]))


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-8s %(name)s: %(message)s"))
    handler.addFilter(RedactSecretsFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.addHandler(_ring_buffer)
    root.setLevel(level.upper())

    # httpx logs full request URLs, and the Telegram API puts the bot token in the URL.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
