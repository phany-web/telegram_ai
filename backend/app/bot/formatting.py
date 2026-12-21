"""Convert AI Markdown output to Telegram-safe HTML and split long messages cleanly.

Telegram enforces a 4096-character limit per text message and rejects unbalanced or
unsupported HTML tags. This module converts common Markdown constructs into Telegram's
supported HTML subset, escapes all raw HTML characters, and splits long replies at
natural boundaries without breaking fenced code blocks.
"""

from __future__ import annotations

import re
from html import escape

TELEGRAM_MESSAGE_LIMIT = 4096

_FENCE_RE = re.compile(r"```([A-Za-z0-9_+-]*)[ \t]*\n(.*?)```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_LINK_RE = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)
_BOLD_STAR_RE = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_BOLD_UNDER_RE = re.compile(r"(?<!\w)__(.+?)__(?!\w)", re.DOTALL)
_STRIKE_RE = re.compile(r"~~(.+?)~~", re.DOTALL)
_ITALIC_STAR_RE = re.compile(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)")
_OPEN_FENCE_LINE_RE = re.compile(r"^```([A-Za-z0-9_+-]*)[ \t]*$")


def markdown_to_telegram_html(text: str) -> str:
    """Convert standard Markdown to Telegram's safe HTML subset."""
    if not text:
        return ""

    placeholders: list[str] = []

    def _stash(html: str) -> str:
        idx = len(placeholders)
        placeholders.append(html)
        return f"\x00PH{idx}\x00"

    def _replace_fence(match: re.Match[str]) -> str:
        lang = match.group(1).strip()
        code = escape(match.group(2).rstrip("\n"), quote=False)
        if lang:
            return _stash(f'<pre><code class="language-{escape(lang, quote=True)}">{code}</code></pre>')
        return _stash(f"<pre>{code}</pre>")

    def _replace_inline_code(match: re.Match[str]) -> str:
        return _stash(f"<code>{escape(match.group(1), quote=False)}</code>")

    def _replace_link(match: re.Match[str]) -> str:
        label = escape(match.group(1), quote=False)
        url = escape(match.group(2), quote=True)
        return _stash(f'<a href="{url}">{label}</a>')

    # Protect code blocks and inline code first so their contents are never formatted.
    work = _FENCE_RE.sub(_replace_fence, text)
    work = _INLINE_CODE_RE.sub(_replace_inline_code, work)
    work = _LINK_RE.sub(_replace_link, work)

    # Escape all remaining raw HTML characters before inserting formatting tags.
    work = escape(work, quote=False)

    work = _HEADING_RE.sub(r"<b>\1</b>", work)
    work = _BOLD_STAR_RE.sub(r"<b>\1</b>", work)
    work = _BOLD_UNDER_RE.sub(r"<b>\1</b>", work)
    work = _STRIKE_RE.sub(r"<s>\1</s>", work)
    work = _ITALIC_STAR_RE.sub(r"<i>\1</i>", work)

    # Restore stashed HTML fragments.
    for idx, html in enumerate(placeholders):
        work = work.replace(f"\x00PH{idx}\x00", html)
    return work


def _open_fence_state(text: str) -> str | None:
    """Return the language string (possibly '') if `text` ends inside an unclosed ``` fence, else None."""
    inside: str | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if inside is None:
            match = _OPEN_FENCE_LINE_RE.match(stripped)
            if match:
                inside = match.group(1)
        elif stripped == "```":
            inside = None
    return inside


def _find_split_point(text: str, max_len: int) -> int:
    """Choose a clean cut index <= max_len (preferring paragraph, line, then space)."""
    if len(text) <= max_len:
        return len(text)
    window = text[:max_len]
    for sep in ("\n\n", "\n", " "):
        pos = window.rfind(sep)
        if pos > max_len // 3:
            return pos + len(sep)
    return max_len


def split_markdown(text: str, limit: int = TELEGRAM_MESSAGE_LIMIT) -> list[str]:
    """Split Markdown into chunks <= `limit`, closing and reopening fenced code blocks cleanly."""
    if not text:
        return [""]
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break

        # Reserve room in case we need to close a fenced code block with "\n```".
        cut = _find_split_point(remaining, max(1, limit - 8))
        piece = remaining[:cut]
        rest = remaining[cut:]

        open_lang = _open_fence_state(piece)
        if open_lang is not None:
            piece = piece.rstrip("\n") + "\n```"
            reopen = f"```{open_lang}\n"
            rest = reopen + rest.lstrip("\n")
        else:
            piece = piece.rstrip()
            rest = rest.lstrip("\n")

        chunks.append(piece)
        remaining = rest

    return [c for c in chunks if c] or [""]


def format_and_split_telegram_html(text: str, limit: int = TELEGRAM_MESSAGE_LIMIT) -> list[str]:
    """Split Markdown and convert each chunk to Telegram HTML, guaranteeing every chunk <= `limit`."""
    if not text:
        return [""]

    rendered = markdown_to_telegram_html(text)
    if len(rendered) <= limit:
        return [rendered]

    # Start with a conservative raw-markdown budget and shrink only chunks whose HTML exceeds `limit`.
    raw_chunks = split_markdown(text, limit=max(200, limit - 256))
    result: list[str] = []
    queue = list(raw_chunks)
    while queue:
        md_chunk = queue.pop(0)
        html_chunk = markdown_to_telegram_html(md_chunk)
        if len(html_chunk) <= limit:
            result.append(html_chunk)
            continue
        # HTML entities/tags pushed this chunk over the limit: split the Markdown chunk further.
        if len(md_chunk) <= 1:
            result.append(html_chunk[:limit])
            continue
        sub_limit = max(50, int(len(md_chunk) * (limit / len(html_chunk)) * 0.85))
        sub_chunks = split_markdown(md_chunk, limit=sub_limit)
        if len(sub_chunks) == 1:
            # Fallback: hard split raw text to guarantee termination.
            mid = len(md_chunk) // 2
            sub_chunks = [md_chunk[:mid], md_chunk[mid:]]
        queue = sub_chunks + queue

    return result
