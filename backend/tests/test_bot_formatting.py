"""Unit tests for Markdown-to-Telegram-HTML conversion and safe long-message splitting."""

from __future__ import annotations

from app.bot.formatting import (
    TELEGRAM_MESSAGE_LIMIT,
    format_and_split_telegram_html,
    markdown_to_telegram_html,
    split_markdown,
)


def test_markdown_basic_formatting():
    md = "# Title\n\nHello **bold**, *italic*, ~~old~~, and `x < y`."
    html = markdown_to_telegram_html(md)
    assert "<b>Title</b>" in html
    assert "<b>bold</b>" in html
    assert "<i>italic</i>" in html
    assert "<s>old</s>" in html
    assert "<code>x &lt; y</code>" in html


def test_markdown_escapes_raw_html_and_preserves_snake_case():
    md = "Use <script>alert(1)</script> & snake_case_value safely."
    html = markdown_to_telegram_html(md)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&amp;" in html
    assert "snake_case_value" in html
    assert "<i>" not in html


def test_markdown_fenced_code_blocks_not_parsed_inside():
    md = "```python\nx = **not_bold**\nif a < b:\n    print(a)\n```"
    html = markdown_to_telegram_html(md)
    assert (
        html == '<pre><code class="language-python">x = **not_bold**\nif a &lt; b:\n    print(a)</code></pre>'
    )


def test_markdown_links_allow_only_http_and_https():
    md = "[Good](https://example.com/a?x=1&y=2) and [Bad](javascript:alert(1))"
    html = markdown_to_telegram_html(md)
    assert '<a href="https://example.com/a?x=1&amp;y=2">Good</a>' in html
    assert "javascript:" not in html or '<a href="javascript:' not in html


def test_split_markdown_keeps_short_text_intact():
    assert split_markdown("hello world", limit=100) == ["hello world"]


def test_split_markdown_closes_and_reopens_fenced_code_block():
    code_lines = "\n".join(f"print({i})" for i in range(40))
    md = f"Intro\n\n```python\n{code_lines}\n```\n\nOutro"
    chunks = split_markdown(md, limit=180)
    assert len(chunks) >= 3
    for chunk in chunks:
        assert len(chunk) <= 180
        # Every chunk must have balanced ``` fences.
        assert chunk.count("```") % 2 == 0
    # At least one split reopened the python fence.
    assert any(chunk.startswith("```python\n") for chunk in chunks[1:])


def test_format_and_split_respects_html_expansion_limit():
    # Each '<' expands to '&lt;' (4x growth), testing dynamic re-splitting.
    md = "<" * 1500
    chunks = format_and_split_telegram_html(md, limit=500)
    assert len(chunks) > 1
    assert all(len(c) <= 500 for c in chunks)
    assert "".join(chunks) == "&lt;" * 1500


def test_format_and_split_default_telegram_limit():
    long_text = "\n\n".join(f"Paragraph {i}: " + ("word " * 80) for i in range(25))
    chunks = format_and_split_telegram_html(long_text)
    assert len(chunks) >= 2
    assert all(len(c) <= TELEGRAM_MESSAGE_LIMIT for c in chunks)
