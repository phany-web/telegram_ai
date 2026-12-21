"""Unit tests for Academic English prompts, Knowledge Base (RAG), fine-tuning export, and bot UI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.bot.callbacks import AcademicCallback, MenuAction, MenuCallback
from app.bot.handlers.academic import academic_keyboard
from app.bot.handlers.chat import chat_actions_keyboard
from app.models.enums import ResponseStyle
from app.services.academic.finetune import (
    CURATED_ACADEMIC_EXAMPLES,
    DatasetFormat,
    export_jsonl,
)
from app.services.academic.knowledge_base import AcademicKnowledgeBase
from app.services.academic.prompts import (
    AcademicMode,
    build_academic_chat_prompt,
    build_academic_document_ask_prompt,
    build_academic_document_summary_prompt,
    build_academic_mode_prompt,
    build_academic_translation_prompt,
    build_academic_voice_prompt,
)


def test_academic_chat_prompt_includes_style_and_rag_context():
    concise = build_academic_chat_prompt(ResponseStyle.CONCISE)
    assert "academic english" in concise.lower()
    assert "brief" in concise.lower()
    assert "khmer" in concise.lower()

    with_kb = build_academic_chat_prompt(
        ResponseStyle.DETAILED,
        knowledge_context="[Reference: rubric.md]\nBand 8 requires wide lexical resource.",
    )
    assert "Band 8 requires wide lexical resource." in with_kb


@pytest.mark.parametrize("mode", list(AcademicMode))
def test_academic_mode_prompts_and_callbacks(mode: AcademicMode):
    prompt = build_academic_mode_prompt(mode, knowledge_context="Sample reference")
    assert "Academic English" in prompt
    assert "Sample reference" in prompt
    packed = AcademicCallback(mode=mode).pack()
    assert len(packed.encode()) <= 64
    assert AcademicCallback.unpack(packed).mode == mode


def test_supporting_academic_prompts():
    assert "Academic English" in build_academic_document_ask_prompt()
    assert "Khmer" in build_academic_document_summary_prompt("km")
    assert "Speaking" in build_academic_voice_prompt()
    assert "Academic English" in build_academic_translation_prompt("auto", "Auto")
    assert "Academic English" in build_academic_translation_prompt("en", "English")


def test_knowledge_base_loads_and_retrieves(tmp_path: Path):
    (tmp_path / "ielts.md").write_text(
        "# IELTS Task 2\nA strong thesis statement must be specific and arguable.\n",
        encoding="utf-8",
    )
    (tmp_path / "hedging.txt").write_text(
        "Use hedging verbs like suggests, indicates, and appears to avoid overgeneralization.\n",
        encoding="utf-8",
    )
    (tmp_path / "ignored.bin").write_bytes(b"\x00\x01\x02")

    kb = AcademicKnowledgeBase(directory=tmp_path)
    files = kb.list_files()
    assert [f.name for f in files] == ["hedging.txt", "ielts.md"]
    assert all(f.chunks >= 1 for f in files)

    hits = kb.search("thesis statement arguable", top_k=1)
    assert len(hits) == 1
    assert hits[0].source == "ielts.md"

    ctx = kb.format_context("hedging verbs overgeneralization", top_k=2)
    assert ctx is not None
    assert "hedging.txt" in ctx


def test_default_bundled_knowledge_base_has_guides():
    kb_dir = Path(__file__).resolve().parents[1] / "storage" / "knowledge_base"
    kb = AcademicKnowledgeBase(directory=kb_dir)
    names = {f.name for f in kb.list_files()}
    assert {
        "ielts_writing_rubric.md",
        "academic_style_and_hedging.md",
        "academic_word_list_collocations.md",
        "citation_and_essay_structure.md",
    }.issubset(names)
    hits = kb.search("APA 7th edition in-text citation", top_k=1)
    assert hits and hits[0].source == "citation_and_essay_structure.md"


@pytest.mark.parametrize("fmt", [DatasetFormat.OPENAI, DatasetFormat.GEMINI])
def test_export_finetune_jsonl(tmp_path: Path, fmt: DatasetFormat):
    out = tmp_path / f"academic_{fmt.value}.jsonl"
    count = export_jsonl(CURATED_ACADEMIC_EXAMPLES, out, fmt=fmt)
    assert count == len(CURATED_ACADEMIC_EXAMPLES)
    lines = out.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == count
    first = json.loads(lines[0])
    if fmt == DatasetFormat.OPENAI:
        assert [m["role"] for m in first["messages"]] == ["system", "user", "assistant"]
    else:
        assert "systemInstruction" in first
        assert [c["role"] for c in first["contents"]] == ["user", "model"]


def test_academic_keyboard_and_chat_hub_include_academic():
    kb = academic_keyboard("en")
    actions_in_studio = {
        MenuCallback.unpack(b.callback_data).action
        for row in kb.inline_keyboard
        for b in row
        if b.callback_data.startswith("m:")
    }
    assert actions_in_studio == {MenuAction.CHAT, MenuAction.MAIN}

    chat_kb = chat_actions_keyboard("en")
    actions = {
        MenuCallback.unpack(b.callback_data).action
        for row in chat_kb.inline_keyboard
        for b in row
        if b.callback_data.startswith("m:")
    }
    assert MenuAction.ACADEMIC in actions


def test_combine_with_reply_context():
    from types import SimpleNamespace

    from app.bot.handlers.common import combine_with_reply_context

    no_reply = SimpleNamespace(reply_to_message=None)
    assert combine_with_reply_context(no_reply, "Hello") == "Hello"

    with_reply = SimpleNamespace(
        reply_to_message=SimpleNamespace(
            text="Q: What is hedging?\nA: Cautious academic phrasing.", caption=None
        )
    )
    combined = combine_with_reply_context(with_reply, "Literal breakdown please")
    assert "[Replied-to message]" in combined
    assert "What is hedging?" in combined
    assert "Literal breakdown please" in combined
