"""End-to-end bot tests: real Telegram updates go through the real dispatcher, middlewares,
handlers and PostgreSQL. Only the Telegram HTTP layer is replaced (see bot_helpers)."""

from __future__ import annotations

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import (
    AnswerCallbackQuery,
    EditMessageText,
    SendAudio,
    SendChatAction,
    SendMessage,
    SendPhoto,
    SetMyCommands,
)
from sqlalchemy import func, select

from app.bot.callbacks import (
    ChatAction,
    ChatCallback,
    CodingCallback,
    CodingMode,
    DocumentAction,
    DocumentCallback,
    HistoryAction,
    HistoryCallback,
    LanguageCallback,
    MenuAction,
    MenuCallback,
    ModelCallback,
    SettingsAction,
    SettingsCallback,
    TranslateCallback,
    VoiceCallback,
)
from app.bot.factory import create_bot, create_dispatcher, set_bot_commands
from app.bot.handlers.features import PENDING_FEATURES
from app.bot.i18n import t
from app.models import Conversation, Document, ImageGeneration, User, UserSettings
from app.models.enums import ModelCategory, ModelType, ProviderStatus, ResponseStyle, UserStatus
from app.services.ai.types import (
    ContentBlockedError,
    ImageResult,
    ProviderRateLimitError,
    TranscriptionResult,
    TTSResult,
)
from tests.ai_helpers import FakeAdapter, FakeRegistry, make_model, make_provider, ok
from tests.bot_helpers import (
    BOT_TOKEN,
    RecordingSession,
    callback_update,
    document_update,
    message_update,
    tg_user,
    voice_update,
)

pytestmark = pytest.mark.integration


@pytest.fixture(scope="session")
def dispatcher():
    # Routers can be attached to only one dispatcher, so it is shared by all tests.
    # Each test passes its own rolled-back session_factory when feeding updates.
    return create_dispatcher(storage=MemoryStorage(), session_factory=None)


@pytest.fixture
def session():
    return RecordingSession()


@pytest.fixture
def bot(session):
    return create_bot(BOT_TOKEN, session=session)


@pytest.fixture
def feed(dispatcher, bot, session_factory):
    async def _feed(update, **extra):
        extra.setdefault("rate_limiter", False)
        return await dispatcher.feed_update(bot, update, session_factory=session_factory, **extra)

    return _feed


async def _get_user(db, telegram_id: int) -> User | None:
    return await db.scalar(
        select(User).where(User.telegram_id == telegram_id).execution_options(populate_existing=True)
    )


# --- /start and registration --------------------------------------------------


async def test_start_registers_new_user_with_detected_language(feed, session, db):
    await feed(
        message_update("/start", tg_user(7001, language_code="km", first_name="Sokha", last_name="Chan"))
    )

    user = await _get_user(db, 7001)
    assert user is not None
    assert (user.first_name, user.last_name, user.username, user.language) == (
        "Sokha",
        "Chan",
        "dara_test",
        "km",
    )
    assert user.status == UserStatus.ACTIVE
    assert user.last_active_at is not None
    settings = await db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    assert settings is not None and settings.language == "km"

    [sent] = session.of_type(SendMessage)
    assert sent.text == t("km", "welcome.new", name="Sokha")
    buttons = [b for row in sent.reply_markup.inline_keyboard for b in row]
    assert len(buttons) == 11


async def test_second_start_welcomes_back_and_refreshes_profile(feed, session, db):
    await feed(message_update("/start", tg_user(7002, username="old_name")))
    session.clear()
    await feed(message_update("/start", tg_user(7002, username="new_name")))

    assert await db.scalar(select(func.count()).select_from(User).where(User.telegram_id == 7002)) == 1
    user = await _get_user(db, 7002)
    assert user.username == "new_name"
    [sent] = session.of_type(SendMessage)
    assert sent.text.startswith(t("en", "welcome.back", name="Dara")[:10])


async def test_unsupported_telegram_language_falls_back_to_english(feed, db):
    await feed(message_update("/start", tg_user(7003, language_code="fr")))
    assert (await _get_user(db, 7003)).language == "en"


async def test_user_name_is_html_escaped(feed, session):
    await feed(message_update("/start", tg_user(7004, first_name="<b>x</b>")))
    [sent] = session.of_type(SendMessage)
    assert "&lt;b&gt;x&lt;/b&gt;" in sent.text


async def test_registration_does_not_overwrite_chosen_language(feed, db):
    await feed(message_update("/start", tg_user(7005, language_code="km")))
    await feed(callback_update(LanguageCallback(code="en").pack(), tg_user(7005, language_code="km")))
    await feed(message_update("/start", tg_user(7005, language_code="km")))
    assert (await _get_user(db, 7005)).language == "en"


# --- account status -------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "key"), [(UserStatus.BANNED, "account.banned"), (UserStatus.INACTIVE, "account.inactive")]
)
async def test_blocked_users_get_status_message_only(feed, session, db, status, key):
    await feed(message_update("/start", tg_user(7010, language_code="km")))
    user = await _get_user(db, 7010)
    user.status = status
    await db.commit()
    session.clear()

    await feed(message_update("/start", tg_user(7010, language_code="km")))
    [sent] = session.of_type(SendMessage)
    assert sent.text == t("km", key)
    assert sent.reply_markup is None

    session.clear()
    await feed(callback_update(MenuCallback(action=MenuAction.HELP).pack(), tg_user(7010)))
    [answer] = session.of_type(AnswerCallbackQuery)
    assert answer.text == t("km", key) and answer.show_alert
    assert not session.of_type(EditMessageText)


# --- menus ------------------------------------------------------------------------


async def test_menu_command_and_main_menu_button(feed, session):
    await feed(message_update("/menu", tg_user(7020)))
    assert session.of_type(SendMessage)[0].text == t("en", "menu.title")

    session.clear()
    await feed(callback_update(MenuCallback(action=MenuAction.MAIN).pack(), tg_user(7020)))
    [edit] = session.of_type(EditMessageText)
    assert edit.text == t("en", "menu.title")
    assert len(session.of_type(AnswerCallbackQuery)) == 1  # spinner stopped


async def test_help_command_and_button(feed, session):
    await feed(message_update("/help", tg_user(7021, language_code="km")))
    assert session.of_type(SendMessage)[0].text == t("km", "help.text")
    session.clear()
    await feed(callback_update(MenuCallback(action=MenuAction.HELP).pack(), tg_user(7021)))
    assert session.of_type(EditMessageText)[0].text == t("km", "help.text")


async def test_every_main_menu_button_is_handled(dispatcher):
    # All 11 main menu features are now implemented; none remain pending.
    assert not PENDING_FEATURES
    handled = {
        MenuAction.MAIN,
        MenuAction.CHAT,
        MenuAction.IMAGE,
        MenuAction.DOCUMENT,
        MenuAction.TRANSLATE,
        MenuAction.CODING,
        MenuAction.VOICE,
        MenuAction.HISTORY,
        MenuAction.PROFILE,
        MenuAction.HELP,
        MenuAction.SETTINGS,
        MenuAction.LANGUAGE,
        MenuAction.MODELS,
    }
    assert set(MenuAction) == handled


async def test_unknown_command_shows_fallback_with_menu(feed, session):
    await feed(message_update("/doesnotexist", tg_user(7023)))
    [sent] = session.of_type(SendMessage)
    assert sent.text == t("en", "fallback.text")
    assert sent.reply_markup is not None


async def test_group_messages_are_ignored_and_not_registered(feed, session, db):
    await feed(message_update("/start", tg_user(7024), chat_type="group"))
    assert session.requests == []
    assert await _get_user(db, 7024) is None


# --- settings / language ---------------------------------------------------------------


async def test_settings_and_language_picker(feed, session):
    await feed(callback_update(MenuCallback(action=MenuAction.SETTINGS).pack(), tg_user(7030)))
    assert "English" in session.of_type(EditMessageText)[0].text
    session.clear()
    await feed(message_update("/language", tg_user(7030)))
    assert session.of_type(SendMessage)[0].text == t("en", "language.choose")


async def test_change_language_updates_user_and_settings(feed, session, db):
    await feed(message_update("/start", tg_user(7031, language_code="en")))
    session.clear()
    await feed(callback_update(LanguageCallback(code="km").pack(), tg_user(7031)))

    user = await _get_user(db, 7031)
    assert user.language == "km"
    settings = await db.scalar(
        select(UserSettings).where(UserSettings.user_id == user.id).execution_options(populate_existing=True)
    )
    assert settings.language == "km"
    [edit] = session.of_type(EditMessageText)
    assert edit.text.startswith("⚙️ <b>ការកំណត់</b>")
    [answer] = session.of_type(AnswerCallbackQuery)
    assert answer.text == t("km", "language.changed")


async def test_forged_language_code_is_rejected(feed, session, db):
    await feed(message_update("/start", tg_user(7032)))
    session.clear()
    await feed(callback_update(LanguageCallback(code="xx").pack(), tg_user(7032)))
    assert (await _get_user(db, 7032)).language == "en"
    assert not session.of_type(EditMessageText)
    # Rejected quietly by the handler, not by crashing into the error handler.
    [answer] = session.of_type(AnswerCallbackQuery)
    assert answer.text is None
    assert not session.of_type(SendMessage)


# --- Telegram errors ---------------------------------------------------------------------


async def test_uneditable_message_falls_back_to_new_message(feed, session):
    session.fail_next[EditMessageText] = TelegramBadRequest(method=None, message="message can't be edited")
    await feed(callback_update(MenuCallback(action=MenuAction.HELP).pack(), tg_user(7040)))
    assert session.of_type(SendMessage)[0].text == t("en", "help.text")


async def test_not_modified_does_not_send_duplicate(feed, session):
    session.fail_next[EditMessageText] = TelegramBadRequest(
        method=None, message="Bad Request: message is not modified"
    )
    await feed(callback_update(MenuCallback(action=MenuAction.HELP).pack(), tg_user(7041)))
    assert not session.of_type(SendMessage)
    assert len(session.of_type(AnswerCallbackQuery)) == 1


async def test_handler_error_sends_generic_message_and_rolls_back(feed, session, db):
    session.fail_next[SendMessage] = RuntimeError("boom")
    await feed(message_update("/start", tg_user(7042, language_code="km")))

    sends = session.of_type(SendMessage)
    assert len(sends) == 2  # failed welcome, then the error notice
    assert sends[1].text == t("km", "error.generic")
    # The registration ran in the same transaction as the failed handler, so it was rolled back.
    assert await _get_user(db, 7042) is None


async def test_set_bot_commands_registers_each_language(bot, session):
    await set_bot_commands(bot)
    calls = session.of_type(SetMyCommands)
    assert {c.language_code for c in calls} == {None, "km"}
    km = next(c for c in calls if c.language_code == "km")
    assert [c.command for c in km.commands] == ["start", "new", "menu", "language", "help"]


# --- AI model selection ---------------------------------------------------------------


def _model_buttons(markup):
    return [b for row in markup.inline_keyboard for b in row if b.callback_data.startswith("model:")]


async def test_models_menu_without_models(feed, session):
    await feed(callback_update(MenuCallback(action=MenuAction.MODELS).pack(), tg_user(7050)))
    [edit] = session.of_type(EditMessageText)
    assert edit.text == t("en", "models.none")
    assert _model_buttons(edit.reply_markup) == []


async def test_models_menu_lists_only_usable_text_models(feed, session, db):
    provider = await make_provider(db)
    broken = await make_provider(db, "Broken", status=ProviderStatus.ERROR)
    fast = await make_model(db, provider, "fast", category=ModelCategory.FAST, order=2)
    main = await make_model(db, provider, "main", default=True, order=1)
    await make_model(db, provider, "off", enabled=False)
    await make_model(db, provider, "img", model_type=ModelType.IMAGE)
    await make_model(db, broken, "broken")
    await db.commit()

    await feed(callback_update(MenuCallback(action=MenuAction.MODELS).pack(), tg_user(7051)))
    [edit] = session.of_type(EditMessageText)
    assert edit.text == t("en", "models.title", model="Main")
    buttons = _model_buttons(edit.reply_markup)
    assert [ModelCallback.unpack(b.callback_data).model_id for b in buttons] == [main.id, fast.id]
    assert buttons[0].text.startswith("✅ ")  # global default is current
    assert "⚡ Fast · Fast" in buttons[1].text


async def test_selecting_a_model_saves_user_default(feed, session, db):
    provider = await make_provider(db)
    await make_model(db, provider, "main", default=True)
    other = await make_model(db, provider, "other")
    await db.commit()

    await feed(message_update("/start", tg_user(7052)))
    session.clear()
    await feed(callback_update(ModelCallback(model_id=other.id).pack(), tg_user(7052)))

    user = await _get_user(db, 7052)
    settings = await db.scalar(
        select(UserSettings).where(UserSettings.user_id == user.id).execution_options(populate_existing=True)
    )
    assert settings.default_model_id == other.id
    [answer] = session.of_type(AnswerCallbackQuery)
    assert answer.text == t("en", "models.selected", model="Other")
    [edit] = session.of_type(EditMessageText)
    assert edit.text == t("en", "models.title", model="Other")


async def test_selecting_unusable_or_forged_model_is_rejected(feed, session, db):
    provider = await make_provider(db)
    await make_model(db, provider, "main", default=True)
    disabled = await make_model(db, provider, "off", enabled=False)
    await db.commit()
    await feed(message_update("/start", tg_user(7053)))

    for model_id in (disabled.id, 999999):
        session.clear()
        await feed(callback_update(ModelCallback(model_id=model_id).pack(), tg_user(7053)))
        [answer] = session.of_type(AnswerCallbackQuery)
        assert answer.text == t("en", "models.unavailable")

    user = await _get_user(db, 7053)
    settings = await db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    assert settings.default_model_id is None


# --- AI chat & conversation history (Phase 5) ------------------------------------------


async def test_chat_flow_sends_typing_formats_html_and_preserves_context(feed, session, db):
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    await db.commit()

    adapter = FakeAdapter({"flash": [ok("Hello **world**!"), ok("You asked hello.")]})
    registry = FakeRegistry(adapter)
    user_tg = tg_user(7100)

    await feed(callback_update(MenuCallback(action=MenuAction.CHAT).pack(), user_tg))
    assert "Flash" in session.of_type(EditMessageText)[0].text
    session.clear()

    await feed(message_update("Hi AI", user_tg), ai_registry=registry)
    assert session.of_type(SendChatAction)  # typing indicator sent
    [sent] = session.of_type(SendMessage)
    assert "<b>world</b>" in sent.text

    session.clear()
    await feed(message_update("What did I say?", user_tg), ai_registry=registry)
    assert [m.content for m in adapter.calls[1].messages] == ["Hi AI", "Hello **world**!", "What did I say?"]

    # Starting a new chat via /new clears context for the next message.
    session.clear()
    await feed(message_update("/new", user_tg), ai_registry=registry)
    assert "New conversation" in session.of_type(SendMessage)[0].text

    adapter.scripts["flash"].append(ok("Fresh start"))
    session.clear()
    await feed(message_update("Brand new topic", user_tg), ai_registry=registry)
    assert [m.content for m in adapter.calls[2].messages] == ["Brand new topic"]


async def test_chat_long_reply_splits_and_html_error_falls_back_to_plain(feed, session, db):
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    await db.commit()

    long_reply = "\n\n".join(f"Section {i}: " + ("abc " * 120) for i in range(15))
    adapter = FakeAdapter({"flash": [ok(long_reply), ok("Plain **fallback**")]})
    registry = FakeRegistry(adapter)
    user_tg = tg_user(7101)

    await feed(message_update("Write a long essay", user_tg), ai_registry=registry)
    sends = session.of_type(SendMessage)
    assert len(sends) >= 2
    assert all(len(m.text) <= 4096 for m in sends)
    assert sends[-1].reply_markup is not None

    # Simulate Telegram rejecting HTML entities on the next reply.
    session.clear()
    session.fail_next[SendMessage] = TelegramBadRequest(
        method=None, message="Bad Request: can't parse entities"
    )
    await feed(message_update("Trigger fallback", user_tg), ai_registry=registry)
    sends = session.of_type(SendMessage)
    assert len(sends) == 2  # failed HTML attempt, then plain-text retry
    assert sends[1].parse_mode is None


async def test_chat_fallback_notice_and_error_handling(feed, session, db):
    provider = await make_provider(db)
    backup = await make_model(db, provider, "backup")
    await make_model(db, provider, "primary", default=True, fallback=backup)
    await db.commit()

    adapter = FakeAdapter(
        {
            "primary": [
                ProviderRateLimitError("429"),
                ContentBlockedError("unsafe"),
                ProviderRateLimitError("429"),
            ],
            "backup": [ok("From backup"), ProviderRateLimitError("429")],
        }
    )
    registry = FakeRegistry(adapter)
    user_tg = tg_user(7102)

    # 1. Fallback model succeeds -> user sees fallback notice.
    await feed(message_update("First", user_tg), ai_registry=registry)
    assert "Backup" in session.of_type(SendMessage)[0].text

    # 2. Safety block -> polite safety message.
    session.clear()
    await feed(message_update("Blocked", user_tg), ai_registry=registry)
    assert session.of_type(SendMessage)[0].text == t("en", "chat.blocked")

    # 3. All models unavailable -> polite unavailable message.
    session.clear()
    await feed(message_update("Down", user_tg), ai_registry=registry)
    assert session.of_type(SendMessage)[0].text == t("en", "chat.unavailable")

    # 4. Over-length message -> rejected before calling AI.
    session.clear()
    await feed(message_update("x" * 9000, user_tg), ai_registry=registry)
    assert "too long" in session.of_type(SendMessage)[0].text.lower()


async def test_switching_model_mid_chat_updates_active_conversation(feed, session, db):
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    pro = await make_model(db, provider, "pro")
    await db.commit()

    adapter = FakeAdapter({"flash": [ok("Hi")], "pro": [ok("Pro answer")]})
    registry = FakeRegistry(adapter)
    user_tg = tg_user(7103)

    await feed(message_update("Start", user_tg), ai_registry=registry)
    await feed(callback_update(ModelCallback(model_id=pro.id).pack(), user_tg))
    await feed(message_update("Follow up", user_tg), ai_registry=registry)

    assert adapter.called_models == ["flash", "pro"]


async def test_history_pagination_view_continue_delete_and_isolation(feed, session, db):
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    await db.commit()

    alice_tg = tg_user(7110, first_name="Alice")
    bob_tg = tg_user(7111, first_name="Bob")

    # Empty history screen.
    await feed(callback_update(MenuCallback(action=MenuAction.HISTORY).pack(), alice_tg))
    assert session.of_type(EditMessageText)[0].text == t("en", "history.empty")

    # Create 6 conversations for Alice so pagination has 2 pages (5 + 1).
    adapter = FakeAdapter({"flash": [ok(f"Reply {i}") for i in range(7)]})
    registry = FakeRegistry(adapter)
    for i in range(6):
        await feed(callback_update(ChatCallback(action=ChatAction.NEW).pack(), alice_tg))
        await feed(message_update(f"Topic {i}", alice_tg), ai_registry=registry)

    # Page 1 and Page 2.
    session.clear()
    await feed(callback_update(MenuCallback(action=MenuAction.HISTORY).pack(), alice_tg))
    p1 = session.of_type(EditMessageText)[0]
    assert "(6)" in p1.text
    view_btns = [
        b for row in p1.reply_markup.inline_keyboard for b in row if b.callback_data.startswith("hist:view:")
    ]
    assert len(view_btns) == 5

    session.clear()
    await feed(callback_update(HistoryCallback(action=HistoryAction.LIST, page=2).pack(), alice_tg))
    p2 = session.of_type(EditMessageText)[0]
    p2_btns = [
        b for row in p2.reply_markup.inline_keyboard for b in row if b.callback_data.startswith("hist:view:")
    ]
    assert len(p2_btns) == 1

    # View a conversation and continue it.
    target_conv_id = HistoryCallback.unpack(view_btns[0].callback_data).conversation_id
    session.clear()
    await feed(
        callback_update(
            HistoryCallback(action=HistoryAction.VIEW, conversation_id=target_conv_id, page=1).pack(),
            alice_tg,
        )
    )
    assert "Topic 5" in session.of_type(EditMessageText)[0].text

    # Bob tries to view, continue, and delete Alice's conversation -> all blocked!
    for action in (HistoryAction.VIEW, HistoryAction.CONTINUE, HistoryAction.CONFIRM_DELETE):
        session.clear()
        await feed(
            callback_update(
                HistoryCallback(action=action, conversation_id=target_conv_id, page=1).pack(),
                bob_tg,
            )
        )
        assert session.of_type(AnswerCallbackQuery)[0].text == t("en", "history.not_found")

    # Alice's conversation still exists.
    assert await db.scalar(select(Conversation).where(Conversation.id == target_conv_id)) is not None

    # Alice continues it -> context is restored.
    session.clear()
    await feed(
        callback_update(
            HistoryCallback(action=HistoryAction.CONTINUE, conversation_id=target_conv_id, page=1).pack(),
            alice_tg,
        )
    )
    await feed(message_update("Continue topic 5", alice_tg), ai_registry=registry)
    assert any(m.content == "Topic 5" for m in adapter.calls[-1].messages)

    # Alice deletes it with confirmation.
    session.clear()
    await feed(
        callback_update(
            HistoryCallback(action=HistoryAction.DELETE, conversation_id=target_conv_id, page=1).pack(),
            alice_tg,
        )
    )
    assert "Topic 5" in session.of_type(EditMessageText)[0].text

    session.clear()
    await feed(
        callback_update(
            HistoryCallback(
                action=HistoryAction.CONFIRM_DELETE, conversation_id=target_conv_id, page=1
            ).pack(),
            alice_tg,
        )
    )
    assert session.of_type(AnswerCallbackQuery)[0].text == t("en", "history.deleted")
    assert await db.scalar(select(Conversation).where(Conversation.id == target_conv_id)) is None


# --- Phase 6: Advanced AI tools --------------------------------------------------------


async def test_image_generation_bot_flow(feed, session, db):
    user_tg = tg_user(7201)
    # Without an enabled image model, user gets a plain message.
    await feed(callback_update(MenuCallback(action=MenuAction.IMAGE).pack(), user_tg))
    assert session.of_type(EditMessageText)[0].text == t("en", "image.no_model")

    provider = await make_provider(db)
    await make_model(db, provider, "imagen", model_type=ModelType.IMAGE, default=True)
    await db.commit()

    session.clear()
    await feed(callback_update(MenuCallback(action=MenuAction.IMAGE).pack(), user_tg))
    assert session.of_type(EditMessageText)[0].text == t("en", "image.prompt_ask")

    adapter = FakeAdapter({"imagen": [ImageResult(data=b"\x89PNGfake", mime_type="image/png")]})
    session.clear()
    await feed(message_update("A glowing lotus flower", user_tg), ai_registry=FakeRegistry(adapter))
    [photo_call] = session.of_type(SendPhoto)
    assert "Imagen" in photo_call.caption
    assert await db.scalar(select(func.count()).select_from(ImageGeneration)) == 1


async def test_document_assistant_bot_flow(feed, session, db, tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    await db.commit()

    user_tg = tg_user(7202)
    session.files["doc1"] = b"name,role\nDara,Engineer\n"
    await feed(document_update("doc1", "team.csv", 24, user_tg))
    assert "team.csv" in session.of_type(SendMessage)[0].text

    doc = await db.scalar(select(Document).where(Document.file_name == "team.csv"))
    assert doc is not None

    adapter = FakeAdapter({"flash": [ok("Dara is an Engineer."), ok("Summary of team.csv.")]})
    registry = FakeRegistry(adapter)

    session.clear()
    await feed(message_update("What is Dara's role?", user_tg), ai_registry=registry)
    assert "Engineer" in session.of_type(SendMessage)[0].text

    session.clear()
    await feed(
        callback_update(
            DocumentCallback(action=DocumentAction.SUMMARIZE, document_id=doc.id).pack(), user_tg
        ),
        ai_registry=registry,
    )
    assert "Summary of team.csv" in session.of_type(SendMessage)[0].text

    session.clear()
    await feed(
        callback_update(DocumentCallback(action=DocumentAction.DELETE, document_id=doc.id).pack(), user_tg)
    )
    assert session.of_type(AnswerCallbackQuery)[0].text == t("en", "doc.deleted")


async def test_translation_and_coding_bot_flows(feed, session, db):
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    await db.commit()

    adapter = FakeAdapter({"flash": [ok("Bonjour"), ok("```python\nprint(42)\n```")]})
    registry = FakeRegistry(adapter)
    user_tg = tg_user(7203)

    # Translation flow
    await feed(callback_update(MenuCallback(action=MenuAction.TRANSLATE).pack(), user_tg))
    await feed(callback_update(TranslateCallback(target="fr").pack(), user_tg))
    session.clear()
    await feed(message_update("Hello", user_tg), ai_registry=registry)
    assert "Bonjour" in session.of_type(SendMessage)[0].text
    assert "French" in (adapter.calls[0].system_prompt or "")

    # Coding flow
    await feed(callback_update(MenuCallback(action=MenuAction.CODING).pack(), user_tg))
    await feed(callback_update(CodingCallback(mode=CodingMode.DEBUG).pack(), user_tg))
    session.clear()
    await feed(message_update("Fix my loop", user_tg), ai_registry=registry)
    assert "<pre>" in session.of_type(SendMessage)[0].text
    assert "debugger" in (adapter.calls[1].system_prompt or "").lower()


async def test_voice_assistant_bot_flow_with_tts(feed, session, db):
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    await make_model(db, provider, "whisper", model_type=ModelType.TRANSCRIPTION)
    await make_model(db, provider, "tts-1", model_type=ModelType.TTS)
    await db.commit()

    user_tg = tg_user(7204)
    await feed(callback_update(MenuCallback(action=MenuAction.VOICE).pack(), user_tg))
    await feed(callback_update(VoiceCallback(action="toggle_tts").pack(), user_tg))

    session.files["voice1"] = b"ogg-audio-bytes"
    adapter = FakeAdapter(
        {
            "whisper": [TranscriptionResult(text="Hello assistant")],
            "flash": [ok("Hello human!")],
            "tts-1": [TTSResult(audio_bytes=b"mp3-bytes")],
        }
    )
    session.clear()
    await feed(voice_update("voice1", user_tg), ai_registry=FakeRegistry(adapter))
    assert "Hello assistant" in session.of_type(SendMessage)[0].text
    assert "Hello human!" in session.of_type(SendMessage)[0].text
    assert len(session.of_type(SendAudio)) == 1


# --- Phase 7: Profile & user settings -------------------------------------------------


async def test_profile_and_settings_preferences(feed, session, db):
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    await db.commit()

    user_tg = tg_user(7301, first_name="Sokha", username="sokha_dev")
    await feed(message_update("/start", user_tg))

    # Create one conversation so profile stats are non-zero.
    adapter = FakeAdapter({"flash": [ok("Hi Sokha!")]})
    await feed(message_update("Hello", user_tg), ai_registry=FakeRegistry(adapter))

    session.clear()
    await feed(callback_update(MenuCallback(action=MenuAction.PROFILE).pack(), user_tg))
    profile_text = session.of_type(EditMessageText)[0].text
    assert "Sokha" in profile_text and "@sokha_dev" in profile_text
    assert "Flash" in profile_text
    assert "Conversations: 1 (2 messages)" in profile_text

    # Change response style (and reject forged style value).
    session.clear()
    await feed(
        callback_update(SettingsCallback(action=SettingsAction.SET_STYLE, value="concise").pack(), user_tg)
    )
    user = await _get_user(db, 7301)
    settings = await db.scalar(
        select(UserSettings).where(UserSettings.user_id == user.id).execution_options(populate_existing=True)
    )
    assert settings.response_style == ResponseStyle.CONCISE

    session.clear()
    await feed(
        callback_update(SettingsCallback(action=SettingsAction.SET_STYLE, value="forged").pack(), user_tg)
    )
    assert not session.of_type(EditMessageText)

    # Toggle save_history OFF.
    session.clear()
    await feed(callback_update(SettingsCallback(action=SettingsAction.TOGGLE_HISTORY).pack(), user_tg))
    settings = await db.scalar(
        select(UserSettings).where(UserSettings.user_id == user.id).execution_options(populate_existing=True)
    )
    assert settings.save_history is False

    # Change context window (and reject invalid value).
    session.clear()
    await feed(
        callback_update(SettingsCallback(action=SettingsAction.SET_CONTEXT, value="10").pack(), user_tg)
    )
    settings = await db.scalar(
        select(UserSettings).where(UserSettings.user_id == user.id).execution_options(populate_existing=True)
    )
    assert settings.context_messages == 10

    session.clear()
    await feed(
        callback_update(SettingsCallback(action=SettingsAction.SET_CONTEXT, value="999").pack(), user_tg)
    )
    assert not session.of_type(EditMessageText)


async def test_delete_my_data_wipes_only_callers_data(feed, session, db, tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    await db.commit()

    alice_tg = tg_user(7310, first_name="Alice")
    bob_tg = tg_user(7311, first_name="Bob")
    adapter = FakeAdapter({"flash": [ok("Alice reply"), ok("Bob reply")]})
    registry = FakeRegistry(adapter)

    await feed(message_update("Alice chat", alice_tg), ai_registry=registry)
    await feed(message_update("Bob chat", bob_tg), ai_registry=registry)
    session.files["alice_doc"] = b"hello alice"
    await feed(document_update("alice_doc", "a.txt", 11, alice_tg))

    alice = await _get_user(db, 7310)
    bob = await _get_user(db, 7311)

    # Confirmation screen shows Alice's counts.
    session.clear()
    await feed(callback_update(SettingsCallback(action=SettingsAction.DELETE_DATA).pack(), alice_tg))
    assert "conversations (1)" in session.of_type(EditMessageText)[0].text
    assert "documents (1)" in session.of_type(EditMessageText)[0].text

    # Confirm delete -> Alice's data is wiped, Bob's data is untouched.
    session.clear()
    await feed(callback_update(SettingsCallback(action=SettingsAction.CONFIRM_DELETE_DATA).pack(), alice_tg))
    assert session.of_type(AnswerCallbackQuery)[0].text == t("en", "settings.delete.done")
    assert (
        await db.scalar(
            select(func.count()).select_from(Conversation).where(Conversation.user_id == alice.id)
        )
        == 0
    )
    assert (
        await db.scalar(select(func.count()).select_from(Document).where(Document.user_id == alice.id)) == 0
    )
    assert (
        await db.scalar(select(func.count()).select_from(Conversation).where(Conversation.user_id == bob.id))
        == 1
    )
