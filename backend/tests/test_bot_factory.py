import pytest
from aiogram.client.session.aiohttp import AiohttpSession

from app.bot import factory
from app.core.config import Settings
from tests.bot_helpers import BOT_TOKEN


def _use_settings(monkeypatch, **values):
    monkeypatch.setattr(factory, "get_settings", lambda: Settings(_env_file=None, **values))


async def test_bot_uses_html_parse_mode_and_no_proxy_by_default(monkeypatch):
    _use_settings(monkeypatch)
    bot = factory.create_bot(BOT_TOKEN)
    assert bot.default.parse_mode == "HTML"
    assert isinstance(bot.session, AiohttpSession)
    assert bot.session.proxy is None
    await bot.session.close()


@pytest.mark.parametrize("proxy", ["socks5://127.0.0.1:1080", "http://user:pass@proxy.local:3128"])
async def test_bot_uses_configured_proxy(monkeypatch, proxy):
    _use_settings(monkeypatch, telegram_proxy=proxy)
    bot = factory.create_bot(BOT_TOKEN)
    assert bot.session.proxy == proxy
    await bot.session.close()


def test_missing_token_gives_clear_error(monkeypatch):
    _use_settings(monkeypatch)
    with pytest.raises(RuntimeError, match="TELEGRAM_BOT_TOKEN"):
        factory.create_bot()
