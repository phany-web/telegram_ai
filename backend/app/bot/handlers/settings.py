"""👤 My Profile and ⚙️ Settings (language, default model, response style, history, context, delete data)."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import LanguageCallback, MenuAction, MenuCallback, SettingsAction, SettingsCallback
from app.bot.handlers.common import show_screen
from app.bot.handlers.models import current_model
from app.bot.i18n import SUPPORTED_LANGUAGES, t
from app.bot.keyboards.menus import language_keyboard
from app.models import User, UserSettings
from app.models.enums import ModelType, ResponseStyle
from app.repositories.ai import AIRepository
from app.repositories.users import UserRepository

router = Router(name="settings")

CONTEXT_CHOICES: tuple[int, ...] = (5, 10, 20, 40)


async def _active_model_name(db: AsyncSession, user: User) -> str:
    repo = AIRepository(db)
    usable = await repo.list_usable_models(ModelType.TEXT)
    selected = await current_model(repo, user, usable)
    return selected.display_name if selected else "—"


def _full_settings_keyboard(lang: str, user_settings: UserSettings) -> InlineKeyboardMarkup:
    history_key = "button.history_on" if user_settings.save_history else "button.history_off"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "button.language"),
                    callback_data=MenuCallback(action=MenuAction.LANGUAGE).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "menu.models"),
                    callback_data=MenuCallback(action=MenuAction.MODELS).pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "button.style"),
                    callback_data=SettingsCallback(action=SettingsAction.STYLE_MENU).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "button.context", count=user_settings.context_messages),
                    callback_data=SettingsCallback(action=SettingsAction.CONTEXT_MENU).pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, history_key),
                    callback_data=SettingsCallback(action=SettingsAction.TOGGLE_HISTORY).pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "button.delete_data"),
                    callback_data=SettingsCallback(action=SettingsAction.DELETE_DATA).pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "button.main_menu"),
                    callback_data=MenuCallback(action=MenuAction.MAIN).pack(),
                ),
            ],
        ]
    )


def _style_keyboard(lang: str, current: ResponseStyle) -> InlineKeyboardMarkup:
    rows = []
    for style in ResponseStyle:
        mark = "✅ " if style == current else ""
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{mark}{t(lang, f'settings.style.{style.value}')}",
                    callback_data=SettingsCallback(action=SettingsAction.SET_STYLE, value=style.value).pack(),
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=t(lang, "button.back"),
                callback_data=MenuCallback(action=MenuAction.SETTINGS).pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _context_keyboard(lang: str, current: int) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=f"{'✅ ' if count == current else ''}{count}",
            callback_data=SettingsCallback(action=SettingsAction.SET_CONTEXT, value=str(count)).pack(),
        )
        for count in CONTEXT_CHOICES
    ]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            buttons,
            [
                InlineKeyboardButton(
                    text=t(lang, "button.back"),
                    callback_data=MenuCallback(action=MenuAction.SETTINGS).pack(),
                )
            ],
        ]
    )


def _delete_confirm_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "button.confirm_delete_all"),
                    callback_data=SettingsCallback(action=SettingsAction.CONFIRM_DELETE_DATA).pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "button.cancel"),
                    callback_data=MenuCallback(action=MenuAction.SETTINGS).pack(),
                )
            ],
        ]
    )


def _profile_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "menu.settings"),
                    callback_data=MenuCallback(action=MenuAction.SETTINGS).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "menu.models"),
                    callback_data=MenuCallback(action=MenuAction.MODELS).pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "button.main_menu"),
                    callback_data=MenuCallback(action=MenuAction.MAIN).pack(),
                )
            ],
        ]
    )


async def _render_settings(
    event: Message | CallbackQuery,
    lang: str,
    user: User,
    db: AsyncSession,
    *,
    notice: str | None = None,
) -> None:
    user_settings = await UserRepository(db).get_settings(user.id)
    model_name = await _active_model_name(db, user)
    text = t(
        lang,
        "settings.title",
        language=SUPPORTED_LANGUAGES[lang],
        model=escape(model_name),
        style=escape(t(lang, f"settings.style.{user_settings.response_style.value}")),
        history=t(lang, "settings.on" if user_settings.save_history else "settings.off"),
        context=user_settings.context_messages,
    )
    await show_screen(event, text, _full_settings_keyboard(lang, user_settings), notice=notice)


# --- 👤 My Profile ------------------------------------------------------------


@router.callback_query(MenuCallback.filter(F.action == MenuAction.PROFILE))
async def show_profile(callback: CallbackQuery, lang: str, user: User, db: AsyncSession) -> None:
    repo = UserRepository(db)
    user_settings = await repo.get_settings(user.id)
    stats = await repo.get_profile_stats(user.id)
    model_name = await _active_model_name(db, user)

    full_name = " ".join(p for p in (user.first_name, user.last_name) if p) or user.username or "—"
    display_name = f"{escape(full_name)} (@{escape(user.username)})" if user.username else escape(full_name)

    text = t(
        lang,
        "profile.title",
        name=display_name,
        telegram_id=user.telegram_id,
        language=SUPPORTED_LANGUAGES[lang],
        model=escape(model_name),
        style=escape(t(lang, f"settings.style.{user_settings.response_style.value}")),
        history=t(lang, "settings.on" if user_settings.save_history else "settings.off"),
        conversations=stats.conversations,
        messages=stats.messages,
        documents=stats.documents,
        images=stats.images,
    )
    await show_screen(callback, text, _profile_keyboard(lang))


# --- ⚙️ Settings --------------------------------------------------------------


@router.callback_query(MenuCallback.filter(F.action == MenuAction.SETTINGS))
async def show_settings(callback: CallbackQuery, lang: str, user: User, db: AsyncSession) -> None:
    await _render_settings(callback, lang, user, db)


@router.message(Command("language"))
@router.callback_query(MenuCallback.filter(F.action == MenuAction.LANGUAGE))
async def choose_language(event: Message | CallbackQuery, lang: str) -> None:
    await show_screen(event, t(lang, "language.choose"), language_keyboard(lang))


@router.callback_query(LanguageCallback.filter())
async def set_language(
    callback: CallbackQuery, callback_data: LanguageCallback, user: User, db: AsyncSession
) -> None:
    code = callback_data.code
    if code not in SUPPORTED_LANGUAGES:
        # Callback data comes from the client and can be forged: never trust it.
        await callback.answer()
        return
    await UserRepository(db).set_language(user, code)
    await _render_settings(callback, code, user, db, notice=t(code, "language.changed"))


@router.callback_query(SettingsCallback.filter(F.action == SettingsAction.STYLE_MENU))
async def show_style_picker(callback: CallbackQuery, lang: str, user: User, db: AsyncSession) -> None:
    user_settings = await UserRepository(db).get_settings(user.id)
    await show_screen(
        callback,
        t(lang, "settings.style.choose"),
        _style_keyboard(lang, user_settings.response_style),
    )


@router.callback_query(SettingsCallback.filter(F.action == SettingsAction.SET_STYLE))
async def set_response_style(
    callback: CallbackQuery, callback_data: SettingsCallback, lang: str, user: User, db: AsyncSession
) -> None:
    try:
        style = ResponseStyle(callback_data.value)
    except ValueError:
        await callback.answer()
        return
    await UserRepository(db).set_response_style(user.id, style)
    style_label = t(lang, f"settings.style.{style.value}")
    await _render_settings(
        callback, lang, user, db, notice=t(lang, "settings.style.changed", style=style_label)
    )


@router.callback_query(SettingsCallback.filter(F.action == SettingsAction.TOGGLE_HISTORY))
async def toggle_save_history(callback: CallbackQuery, lang: str, user: User, db: AsyncSession) -> None:
    repo = UserRepository(db)
    user_settings = await repo.get_settings(user.id)
    new_value = not user_settings.save_history
    await repo.set_save_history(user.id, new_value)
    notice = t(lang, "settings.history.enabled" if new_value else "settings.history.disabled")
    await _render_settings(callback, lang, user, db, notice=notice)


@router.callback_query(SettingsCallback.filter(F.action == SettingsAction.CONTEXT_MENU))
async def show_context_picker(callback: CallbackQuery, lang: str, user: User, db: AsyncSession) -> None:
    user_settings = await UserRepository(db).get_settings(user.id)
    await show_screen(
        callback,
        t(lang, "settings.context.choose"),
        _context_keyboard(lang, user_settings.context_messages),
    )


@router.callback_query(SettingsCallback.filter(F.action == SettingsAction.SET_CONTEXT))
async def set_context_window(
    callback: CallbackQuery, callback_data: SettingsCallback, lang: str, user: User, db: AsyncSession
) -> None:
    try:
        count = int(callback_data.value)
    except ValueError:
        await callback.answer()
        return
    if count not in CONTEXT_CHOICES:
        await callback.answer()
        return
    await UserRepository(db).set_context_messages(user.id, count)
    await _render_settings(callback, lang, user, db, notice=t(lang, "settings.context.changed", count=count))


@router.callback_query(SettingsCallback.filter(F.action == SettingsAction.DELETE_DATA))
async def ask_delete_data(callback: CallbackQuery, lang: str, user: User, db: AsyncSession) -> None:
    stats = await UserRepository(db).get_profile_stats(user.id)
    await show_screen(
        callback,
        t(
            lang,
            "settings.delete.confirm",
            conversations=stats.conversations,
            documents=stats.documents,
            images=stats.images,
        ),
        _delete_confirm_keyboard(lang),
    )


@router.callback_query(SettingsCallback.filter(F.action == SettingsAction.CONFIRM_DELETE_DATA))
async def confirm_delete_data(
    callback: CallbackQuery, lang: str, user: User, db: AsyncSession, state: FSMContext
) -> None:
    await UserRepository(db).delete_user_data(user.id)
    await state.clear()
    await _render_settings(callback, lang, user, db, notice=t(lang, "settings.delete.done"))
