"""🧠 AI Models: users pick the text model the assistant uses for them.

Only models that are enabled, of type "text", and from an active provider are shown.
The choice is stored in user_settings.default_model_id; the AI Router uses it and falls
back automatically if the model is busy.
"""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import MenuAction, MenuCallback, ModelCallback
from app.bot.handlers.common import show_screen
from app.bot.i18n import t
from app.bot.keyboards.menus import back_to_chat_row
from app.models import AIModel, User
from app.models.enums import ModelCategory, ModelType
from app.repositories.ai import AIRepository, is_usable
from app.repositories.conversations import ConversationRepository

router = Router(name="models")

CATEGORY_ICONS = {
    ModelCategory.GENERAL: "💬",
    ModelCategory.REASONING: "🧠",
    ModelCategory.CODING: "💻",
    ModelCategory.FAST: "⚡",
    ModelCategory.IMAGE: "🎨",
    ModelCategory.OTHER: "🔹",
}


async def current_model(repo: AIRepository, user: User, usable: list[AIModel]) -> AIModel | None:
    """The model the router would try first for this user."""
    by_id = {m.id: m for m in usable}
    chosen = await repo.get_user_default_model_id(user.id)
    if chosen in by_id:
        return by_id[chosen]
    default = await repo.get_default_model(ModelType.TEXT)
    if is_usable(default, ModelType.TEXT):
        return default
    return usable[0] if usable else None


def models_keyboard(lang: str, models: list[AIModel], selected_id: int | None) -> InlineKeyboardMarkup:
    rows = []
    for m in models:
        mark = "✅ " if m.id == selected_id else ""
        label = (
            f"{mark}{CATEGORY_ICONS[m.category]} {m.display_name} · {t(lang, f'category.{m.category.value}')}"
        )
        rows.append([InlineKeyboardButton(text=label, callback_data=ModelCallback(model_id=m.id).pack())])
    rows.append(back_to_chat_row(lang))
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_models(
    event: Message | CallbackQuery,
    lang: str,
    user: User,
    db: AsyncSession,
    notice: str | None = None,
) -> None:
    repo = AIRepository(db)
    usable = await repo.list_usable_models(ModelType.TEXT)
    if not usable:
        await show_screen(
            event,
            t(lang, "models.none"),
            models_keyboard(lang, [], None),
            notice=notice,
        )
        return
    selected = await current_model(repo, user, usable)
    await show_screen(
        event,
        t(lang, "models.title", model=escape(selected.display_name) if selected else "—"),
        models_keyboard(lang, usable, selected.id if selected else None),
        notice=notice,
    )


@router.message(Command("model"))
async def cmd_models(message: Message, lang: str, user: User, db: AsyncSession) -> None:
    await render_models(message, lang, user, db)


@router.callback_query(MenuCallback.filter(F.action == MenuAction.MODELS))
async def show_models(callback: CallbackQuery, lang: str, user: User, db: AsyncSession) -> None:
    await render_models(callback, lang, user, db)


@router.callback_query(ModelCallback.filter())
async def select_model(
    callback: CallbackQuery,
    callback_data: ModelCallback,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
) -> None:
    repo = AIRepository(db)
    model = await repo.get_model(callback_data.model_id)
    # The id comes from the client: only accept models users are allowed to pick right now.
    if not is_usable(model, ModelType.TEXT):
        await render_models(callback, lang, user, db, notice=t(lang, "models.unavailable"))
        return
    await repo.set_user_default_model(user.id, model.id)
    data = await state.get_data()
    conv_id = data.get("conversation_id")
    if isinstance(conv_id, int):
        await ConversationRepository(db).set_model(user.id, conv_id, model.id)
    await render_models(callback, lang, user, db, notice=t(lang, "models.selected", model=model.display_name))
