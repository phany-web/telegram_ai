import string

import pytest

from app.bot.callbacks import LanguageCallback, MenuAction, MenuCallback
from app.bot.handlers.chat import chat_actions_keyboard
from app.bot.i18n import SUPPORTED_LANGUAGES, TRANSLATIONS, normalize_language, t
from app.bot.keyboards.menus import MAIN_MENU_ITEMS, language_keyboard, main_menu_keyboard


def _placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_every_language_has_every_key():
    keys = {lang: set(texts) for lang, texts in TRANSLATIONS.items()}
    for lang in SUPPORTED_LANGUAGES:
        assert keys[lang] == keys["en"], f"{lang} differs: {keys[lang] ^ keys['en']}"


@pytest.mark.parametrize("key", sorted(TRANSLATIONS["en"]))
def test_placeholders_match_between_languages(key):
    expected = _placeholders(TRANSLATIONS["en"][key])
    for lang in SUPPORTED_LANGUAGES:
        assert _placeholders(TRANSLATIONS[lang][key]) == expected, (lang, key)


@pytest.mark.parametrize(
    ("code", "expected"),
    [("km", "km"), ("km-KH", "km"), ("en-US", "en"), ("fr", "en"), (None, "en"), ("", "en")],
)
def test_normalize_language(code, expected):
    assert normalize_language(code) == expected


def test_translate_falls_back_to_english_then_key():
    assert t("zz", "menu.help") == TRANSLATIONS["en"]["menu.help"]
    assert t("km", "no.such.key") == "no.such.key"
    assert "Dara" in t("km", "welcome.new", name="Dara")


@pytest.mark.parametrize("lang", list(SUPPORTED_LANGUAGES))
def test_main_menu_has_all_items_with_translated_labels(lang):
    keyboard = main_menu_keyboard(lang)
    buttons = [b for row in keyboard.inline_keyboard for b in row]
    assert [MenuCallback.unpack(b.callback_data).action for b in buttons] == MAIN_MENU_ITEMS
    assert all(b.text == t(lang, f"menu.{MenuCallback.unpack(b.callback_data).action}") for b in buttons)
    assert all(len(row) <= 2 for row in keyboard.inline_keyboard)


def test_callback_data_fits_telegram_limit():
    for action in MenuAction:
        assert len(MenuCallback(action=action).pack().encode()) <= 64
    for code in SUPPORTED_LANGUAGES:
        assert len(LanguageCallback(code=code).pack().encode()) <= 64


def test_language_keyboard_marks_current_language():
    keyboard = language_keyboard("km")
    labels = [b.text for b in keyboard.inline_keyboard[0]]
    assert f"✅ {SUPPORTED_LANGUAGES['km']}" in labels
    assert SUPPORTED_LANGUAGES["en"] in labels


def test_chat_hub_keyboard_includes_combined_ai_tools():
    keyboard = chat_actions_keyboard("en")
    menu_actions = {
        MenuCallback.unpack(b.callback_data).action
        for row in keyboard.inline_keyboard
        for b in row
        if b.callback_data.startswith("m:")
    }
    assert {
        MenuAction.MODELS,
        MenuAction.IMAGE,
        MenuAction.DOCUMENT,
        MenuAction.TRANSLATE,
        MenuAction.CODING,
        MenuAction.VOICE,
        MenuAction.HISTORY,
        MenuAction.MAIN,
    }.issubset(menu_actions)

    compact = chat_actions_keyboard("en", include_main_menu=False, include_tools=False)
    compact_actions = {
        MenuCallback.unpack(b.callback_data).action
        for row in compact.inline_keyboard
        for b in row
        if b.callback_data.startswith("m:")
    }
    assert compact_actions == {MenuAction.MODELS, MenuAction.HISTORY}
