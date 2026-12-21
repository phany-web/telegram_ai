"""Tests for the production Telegram webhook endpoint and maintenance tasks."""

from __future__ import annotations

import os
import time

import httpx
from aiogram import Dispatcher, Router
from aiogram.filters import Command
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import SendMessage
from aiogram.types import Message
from pydantic import SecretStr

from app.bot.factory import create_bot
from app.core.config import BotMode, get_settings
from app.main import create_app
from app.tasks.maintenance import cleanup_temp_uploads
from tests.bot_helpers import BOT_TOKEN, RecordingSession, message_update, tg_user


async def test_webhook_disabled_in_polling_mode(monkeypatch):
    monkeypatch.setattr(get_settings(), "bot_mode", BotMode.POLLING)
    app = create_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/telegram/webhook", json={"update_id": 1})
    assert resp.status_code == 404


async def test_webhook_secret_validation_and_update_dispatch(monkeypatch):
    monkeypatch.setattr(get_settings(), "bot_mode", BotMode.WEBHOOK)
    monkeypatch.setattr(get_settings(), "webhook_secret_token", SecretStr("my-super-secret"))

    app = create_app()
    rec = RecordingSession()
    bot = create_bot(BOT_TOKEN, session=rec)
    local_router = Router(name="webhook_test")

    @local_router.message(Command("ping"))
    async def _ping(message: Message) -> None:
        await message.answer("webhook-pong")

    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(local_router)
    app.state.telegram_bot = bot
    app.state.telegram_dp = dp

    update = message_update("/ping", tg_user(9100))
    payload = update.model_dump(mode="json", exclude_none=True)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # Missing or wrong secret token -> 403.
        r1 = await client.post("/telegram/webhook", json=payload)
        assert r1.status_code == 403
        r2 = await client.post(
            "/telegram/webhook",
            json=payload,
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
        )
        assert r2.status_code == 403

        # Valid secret token -> 200 and handler runs.
        r3 = await client.post(
            "/telegram/webhook",
            json=payload,
            headers={"X-Telegram-Bot-Api-Secret-Token": "my-super-secret"},
        )
        assert r3.status_code == 200
        assert r3.json() == {"ok": True}

    assert rec.of_type(SendMessage)[0].text == "webhook-pong"


def test_cleanup_temp_uploads_removes_only_stale_files(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    uploads = tmp_path / "uploads" / "1"
    uploads.mkdir(parents=True)
    old_file = uploads / "stale.pdf"
    fresh_file = uploads / "fresh.pdf"
    old_file.write_bytes(b"old")
    fresh_file.write_bytes(b"new")

    two_hours_ago = time.time() - 7200
    os.utime(old_file, (two_hours_ago, two_hours_ago))

    removed = cleanup_temp_uploads(max_age_seconds=3600)
    assert removed == 1
    assert not old_file.exists()
    assert fresh_file.exists()
