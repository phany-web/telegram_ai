"""Inline keyboards for menus."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot.callbacks import LanguageCallback, MenuAction, MenuCallback
from app.bot.i18n import SUPPORTED_LANGUAGES, t

# Order of the main menu buttons (AI Chat full-width on top, then two per row).
MAIN_MENU_ITEMS: list[MenuAction] = [
    MenuAction.CHAT,
    MenuAction.ACADEMIC,
    MenuAction.DOCUMENT,
    MenuAction.HISTORY,
    MenuAction.PROFILE,
    MenuAction.SETTINGS,
    MenuAction.HELP,
]


def _button(lang: str, key: str, action: MenuAction) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=t(lang, key), callback_data=MenuCallback(action=action).pack())


def main_menu_keyboard(lang: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_button(lang, f"menu.{MenuAction.CHAT.value}", MenuAction.CHAT))
    rest = [action for action in MAIN_MENU_ITEMS if action != MenuAction.CHAT]
    for i in range(0, len(rest), 2):
        builder.row(*(_button(lang, f"menu.{action.value}", action) for action in rest[i : i + 2]))
    return builder.as_markup()


def back_to_menu_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_button(lang, "button.main_menu", MenuAction.MAIN)]])


def back_to_chat_row(lang: str) -> list[InlineKeyboardButton]:
    return [
        _button(lang, "button.back_to_chat", MenuAction.CHAT),
        _button(lang, "button.main_menu", MenuAction.MAIN),
    ]


def back_to_chat_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[back_to_chat_row(lang)])


def settings_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_button(lang, "button.language", MenuAction.LANGUAGE)],
            [_button(lang, "button.main_menu", MenuAction.MAIN)],
        ]
    )


def language_keyboard(lang: str, back_to: MenuAction = MenuAction.SETTINGS) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for code, name in SUPPORTED_LANGUAGES.items():
        label = f"✅ {name}" if code == lang else name
        builder.button(text=label, callback_data=LanguageCallback(code=code))
    builder.adjust(len(SUPPORTED_LANGUAGES))
    builder.row(_button(lang, "button.back", back_to))
    return builder.as_markup()
