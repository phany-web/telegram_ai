"""Unit and integration tests for Phase 6 (Images, Documents, Translation, Coding, Voice)."""

from __future__ import annotations

import base64
import io
import zipfile

import docx
import httpx
import openpyxl
import pytest
from sqlalchemy import select

from app.models import Document, ImageGeneration, UsageLog, User
from app.models.enums import DocumentType, JobStatus, ModelType, RequestType
from app.repositories.users import TelegramProfile, UserRepository
from app.services.ai.gemini import GeminiProvider
from app.services.ai.openai_compat import OpenAIProvider
from app.services.ai.router import AIContentBlockedError, AIRouter
from app.services.ai.types import (
    ContentBlockedError,
    ImageRequest,
    ImageResult,
    ProviderUnavailableError,
    TranscriptionRequest,
    TranscriptionResult,
    TTSRequest,
    TTSResult,
)
from app.services.documents.extractor import (
    DocumentValidationError,
    chunk_text,
    detect_and_validate,
    extract_text,
    retrieve_relevant_chunks,
    sanitize_filename,
)
from app.services.documents.service import DocumentNotFoundError, DocumentService
from app.services.images.service import ImageService
from app.services.tools import CodingService, TranslationService
from app.services.voice.service import VoiceService
from tests.ai_helpers import FakeAdapter, FakeRegistry, make_model, make_provider, ok

# --- fixture builders for real document formats -------------------------------


def _make_docx_bytes(paragraph: str, table_row: tuple[str, str] | None = None) -> bytes:
    d = docx.Document()
    d.add_paragraph(paragraph)
    if table_row:
        tbl = d.add_table(rows=1, cols=2)
        tbl.rows[0].cells[0].text = table_row[0]
        tbl.rows[0].cells[1].text = table_row[1]
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _make_xlsx_bytes(rows: list[list[object]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Budget"
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_minimal_pdf_bytes(text: str) -> bytes:
    # Minimal valid PDF 1.4 with a single page containing `text` in Helvetica.
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        b"4 0 obj << /Length "
        + str(len(stream)).encode()
        + b" >> stream\n"
        + stream
        + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    return bytes(out)


# --- unit tests: document validation, extraction, chunking, retrieval ---------


def test_document_extract_all_five_formats(tmp_path):
    pdf_path = tmp_path / "sample.pdf"
    pdf_path.write_bytes(_make_minimal_pdf_bytes("Quarterly revenue grew 25 percent"))
    assert detect_and_validate("sample.pdf", pdf_path.read_bytes(), max_bytes=10_000) == DocumentType.PDF
    assert "Quarterly revenue" in extract_text(pdf_path, DocumentType.PDF)

    docx_path = tmp_path / "sample.docx"
    docx_path.write_bytes(_make_docx_bytes("Project charter", ("Owner", "Dara")))
    assert detect_and_validate("sample.docx", docx_path.read_bytes(), max_bytes=100_000) == DocumentType.DOCX
    docx_text = extract_text(docx_path, DocumentType.DOCX)
    assert "Project charter" in docx_text and "Owner | Dara" in docx_text

    xlsx_path = tmp_path / "sample.xlsx"
    xlsx_path.write_bytes(_make_xlsx_bytes([["Item", "Cost"], ["Server", 50]]))
    assert detect_and_validate("sample.xlsx", xlsx_path.read_bytes(), max_bytes=100_000) == DocumentType.XLSX
    xlsx_text = extract_text(xlsx_path, DocumentType.XLSX)
    assert "Sheet: Budget" in xlsx_text and "Server | 50" in xlsx_text

    csv_path = tmp_path / "sample.csv"
    csv_path.write_bytes(b"name,city\nSokha,Phnom Penh\n")
    assert detect_and_validate("sample.csv", csv_path.read_bytes(), max_bytes=10_000) == DocumentType.CSV
    assert "Sokha | Phnom Penh" in extract_text(csv_path, DocumentType.CSV)

    txt_path = tmp_path / "sample.txt"
    txt_path.write_bytes("សួស្តីកម្ពុជា".encode())
    assert detect_and_validate("sample.txt", txt_path.read_bytes(), max_bytes=10_000) == DocumentType.TXT
    assert extract_text(txt_path, DocumentType.TXT) == "សួស្តីកម្ពុជា"


def test_document_validation_rejects_spoofed_and_bad_files():
    with pytest.raises(DocumentValidationError) as exc:
        detect_and_validate("evil.exe", b"MZ...", max_bytes=10_000)
    assert exc.value.code == "unsupported_type"

    with pytest.raises(DocumentValidationError) as exc:
        detect_and_validate("fake.pdf", b"not actually a pdf", max_bytes=10_000)
    assert exc.value.code == "invalid_content"

    # Plain ZIP without word/document.xml must be rejected as DOCX.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("hello.txt", "world")
    with pytest.raises(DocumentValidationError) as exc:
        detect_and_validate("fake.docx", buf.getvalue(), max_bytes=10_000)
    assert exc.value.code == "invalid_content"

    with pytest.raises(DocumentValidationError) as exc:
        detect_and_validate("binary.txt", b"abc\x00def", max_bytes=10_000)
    assert exc.value.code == "invalid_content"

    with pytest.raises(DocumentValidationError) as exc:
        detect_and_validate("big.txt", b"a" * 500, max_bytes=100)
    assert exc.value.code == "too_large"

    assert sanitize_filename("../../etc/passwd") == "passwd"


def test_chunk_text_and_retrieval():
    text = "\n\n".join(
        [
            "Paragraph about cats and kittens playing in the garden.",
            "Paragraph about PostgreSQL database indexing and vacuum tuning.",
            "Paragraph about Phnom Penh weather and monsoon rainfall.",
            "Paragraph about Python asyncio event loop and coroutines.",
            "Paragraph about Kubernetes pods and service discovery.",
            "Paragraph about Khmer New Year celebrations in April.",
        ]
    )
    chunks = chunk_text(text, chunk_size=120, overlap=20)
    assert len(chunks) >= 4
    top = retrieve_relevant_chunks("PostgreSQL vacuum", chunks, top_k=2)
    assert any("PostgreSQL" in chunks[i] for i in top)


# --- unit tests: Gemini & OpenAI Phase 6 adapter methods ----------------------


async def test_gemini_image_and_transcription_adapters():
    img_bytes = b"\x89PNG\r\n\x1a\nfake"
    b64_img = base64.b64encode(img_bytes).decode("ascii")

    def handler(request: httpx.Request) -> httpx.Response:
        if "img-model" in request.url.path:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": b64_img}}]}}
                    ]
                },
            )
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "Hello from audio"}]}}]},
        )

    provider = GeminiProvider("k", transport=httpx.MockTransport(handler))
    try:
        img = await provider.generate_image(ImageRequest(model="img-model", prompt="a cat"))
        assert img.data == img_bytes and img.mime_type == "image/png"

        tr = await provider.transcribe_audio(
            TranscriptionRequest(model="gemini-flash", audio_bytes=b"ogg-bytes")
        )
        assert tr.text == "Hello from audio"
    finally:
        await provider.aclose()


async def test_openai_image_transcription_and_tts_adapters():
    img_bytes = b"\x89PNGfake"
    b64_img = base64.b64encode(img_bytes).decode("ascii")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/images/generations"):
            return httpx.Response(200, json={"data": [{"b64_json": b64_img, "revised_prompt": "A cute cat"}]})
        if request.url.path.endswith("/audio/transcriptions"):
            return httpx.Response(200, json={"text": "Transcribed speech", "language": "en"})
        if request.url.path.endswith("/audio/speech"):
            return httpx.Response(200, content=b"ID3mp3data", headers={"content-type": "audio/mpeg"})
        return httpx.Response(404)

    provider = OpenAIProvider("k", transport=httpx.MockTransport(handler))
    try:
        img = await provider.generate_image(ImageRequest(model="gpt-image-1", prompt="a cat"))
        assert img.data == img_bytes and img.revised_prompt == "A cute cat"

        tr = await provider.transcribe_audio(
            TranscriptionRequest(model="whisper-1", audio_bytes=b"ogg-bytes")
        )
        assert tr.text == "Transcribed speech" and tr.language == "en"

        tts = await provider.text_to_speech(TTSRequest(model="tts-1", text="Hello"))
        assert tts.audio_bytes == b"ID3mp3data" and tts.mime_type == "audio/mpeg"
    finally:
        await provider.aclose()


# --- integration tests: Phase 6 services + PostgreSQL -------------------------


async def _make_user(db, tg_id: int) -> User:
    user, _ = await UserRepository(db).upsert_from_telegram(
        TelegramProfile(
            telegram_id=tg_id, username=f"u{tg_id}", first_name="Test", last_name=None, language="en"
        )
    )
    await db.flush()
    return user


@pytest.mark.integration
async def test_image_service_records_completed_and_failed(db):
    user = await _make_user(db, 8501)
    provider = await make_provider(db)
    await make_model(db, provider, "imagen", model_type=ModelType.IMAGE, default=True)
    adapter = FakeAdapter(
        {
            "imagen": [
                ImageResult(data=b"png-bytes", mime_type="image/png"),
                ContentBlockedError("unsafe"),
            ]
        }
    )
    service = ImageService(db, router=AIRouter(db, registry=FakeRegistry(adapter), retry_delay=0))

    assert await service.has_available_model() is True
    gen = await service.generate(user, "Sunset over Angkor Wat")
    assert gen.data == b"png-bytes"
    row = await db.get(ImageGeneration, gen.record_id)
    assert row is not None and row.status == JobStatus.COMPLETED

    with pytest.raises(AIContentBlockedError):
        await service.generate(user, "Blocked prompt")
    rows = list(await db.scalars(select(ImageGeneration).where(ImageGeneration.user_id == user.id)))
    assert any(r.status == JobStatus.FAILED for r in rows)


@pytest.mark.integration
async def test_document_service_ingest_deletes_temp_file_and_enforces_isolation(db, tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    alice = await _make_user(db, 8502)
    bob = await _make_user(db, 8503)
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)

    adapter = FakeAdapter({"flash": [ok("Revenue is $50."), ok("Summary of budget.")]})
    service = DocumentService(db, router=AIRouter(db, registry=FakeRegistry(adapter), retry_delay=0))

    xlsx_bytes = _make_xlsx_bytes([["Item", "Revenue"], ["Widgets", "$50"]])
    doc = await service.ingest(alice, file_name="budget.xlsx", data=xlsx_bytes)
    assert doc.processing_status == JobStatus.COMPLETED
    assert doc.chunk_count >= 1
    assert doc.file_path is None
    # Temporary uploaded file must be deleted after processing.
    assert list((tmp_path / "uploads" / str(alice.id)).glob("*")) == []

    # Alice can ask & summarize.
    ans = await service.ask(alice, doc.id, "What is the revenue?")
    assert ans.text == "Revenue is $50."
    assert "Widgets" in adapter.calls[0].messages[0].content
    summary = await service.summarize(alice, doc.id)
    assert summary.text == "Summary of budget."

    # Bob cannot read, summarize, or delete Alice's document.
    with pytest.raises(DocumentNotFoundError):
        await service.ask(bob, doc.id, "Steal info")
    assert await service.delete_document(bob, doc.id) is False
    assert await db.get(Document, doc.id) is not None

    assert await service.delete_document(alice, doc.id) is True
    assert await db.get(Document, doc.id) is None


@pytest.mark.integration
async def test_translation_and_coding_services_log_request_types(db):
    user = await _make_user(db, 8504)
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    adapter = FakeAdapter({"flash": [ok("សួស្តី"), ok("```python\nprint(1)\n```")]})
    router = AIRouter(db, registry=FakeRegistry(adapter), retry_delay=0)

    tr = await TranslationService(db, router=router).translate(user, "Hello", target="km")
    assert tr.text == "សួស្តី"
    assert "Khmer" in (adapter.calls[0].system_prompt or "")

    code = await CodingService(db, router=router).assist(user, "Print 1 in Python", mode="debug")
    assert "print(1)" in code.text
    assert "debugger" in (adapter.calls[1].system_prompt or "").lower()

    logs = list(await db.scalars(select(UsageLog).where(UsageLog.user_id == user.id)))
    assert {log.request_type for log in logs} == {RequestType.TRANSLATION, RequestType.CODING}


@pytest.mark.integration
async def test_voice_service_transcribe_answer_and_optional_tts(db):
    user = await _make_user(db, 8505)
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    await make_model(db, provider, "whisper", model_type=ModelType.TRANSCRIPTION)
    await make_model(db, provider, "tts-1", model_type=ModelType.TTS)

    adapter = FakeAdapter(
        {
            "whisper": [TranscriptionResult(text="How are you?"), TranscriptionResult(text="Second")],
            "flash": [ok("I am doing great!"), ok("Still works without TTS.")],
            "tts-1": [
                TTSResult(audio_bytes=b"mp3-audio"),
                ProviderUnavailableError("tts down"),
                ProviderUnavailableError("tts down"),
            ],
        }
    )
    service = VoiceService(db, router=AIRouter(db, registry=FakeRegistry(adapter), retry_delay=0))

    r1 = await service.process_voice(user, b"ogg-bytes", with_tts=True)
    assert r1.transcript == "How are you?"
    assert r1.answer_text == "I am doing great!"
    assert r1.audio_bytes == b"mp3-audio"

    # If optional TTS fails, text reply is still returned gracefully.
    r2 = await service.process_voice(user, b"ogg-bytes", with_tts=True)
    assert r2.answer_text == "Still works without TTS."
    assert r2.audio_bytes is None
