"""Main-menu features that are not built yet.

Each phase that implements a feature removes it from PENDING_FEATURES and adds its own
router. Until then the button tells the user plainly that the feature isn't available,
rather than pretending to work.
"""

from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery

from app.bot.callbacks import MenuAction, MenuCallback
from app.bot.handlers.common import show_screen
from app.bot.i18n import t
from app.bot.keyboards.menus import back_to_menu_keyboard

router = Router(name="features")

PENDING_FEATURES: frozenset[MenuAction] = frozenset()


@router.callback_query(MenuCallback.filter(F.action.in_(PENDING_FEATURES)))
async def feature_unavailable(callback: CallbackQuery, callback_data: MenuCallback, lang: str) -> None:
    feature = t(lang, f"menu.{callback_data.action.value}")
    await show_screen(callback, t(lang, "feature.unavailable", feature=feature), back_to_menu_keyboard(lang))
