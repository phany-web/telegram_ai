"""🎨 Image Generation: prompt -> AI Router -> Telegram photo."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import MenuAction, MenuCallback
from app.bot.handlers.common import send_typing_loop, show_screen
from app.bot.i18n import t
from app.bot.keyboards.menus import back_to_menu_keyboard
from app.bot.states import ImageStates
from app.models import User
from app.services.ai.registry import ProviderRegistry
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError
from app.services.images.service import ImageInputError, ImagePromptTooLongError, ImageService

router = Router(name="images")


@router.callback_query(MenuCallback.filter(F.action == MenuAction.IMAGE))
async def open_image_gen(callback: CallbackQuery, lang: str, db: AsyncSession, state: FSMContext) -> None:
    service = ImageService(db)
    if not await service.has_available_model():
        await show_screen(callback, t(lang, "image.no_model"), back_to_menu_keyboard(lang))
        return
    await state.set_state(ImageStates.waiting_prompt)
    await show_screen(callback, t(lang, "image.prompt_ask"), back_to_menu_keyboard(lang))


@router.message(ImageStates.waiting_prompt, F.text & ~F.text.startswith("/"))
async def handle_image_prompt(
    message: Message,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
    ai_registry: ProviderRegistry | None = None,
) -> None:
    service = ImageService(db, router=AIRouter(db, registry=ai_registry))
    try:
        async with send_typing_loop(message.bot, message.chat.id, action=ChatAction.UPLOAD_PHOTO):
            generated = await service.generate(user, message.text or "")
    except ImagePromptTooLongError as exc:
        await message.answer(t(lang, "image.too_long", limit=exc.max_chars))
        return
    except ImageInputError:
        await message.answer(t(lang, "image.prompt_ask"))
        return
    except AIContentBlockedError:
        await message.answer(t(lang, "image.blocked"), reply_markup=back_to_menu_keyboard(lang))
        return
    except AIUnavailableError:
        await message.answer(t(lang, "image.unavailable"), reply_markup=back_to_menu_keyboard(lang))
        return

    ext = "jpg" if "jpeg" in generated.mime_type else "png"
    photo = BufferedInputFile(generated.data, filename=f"generated.{ext}")
    caption = t(lang, "image.caption", model=escape(generated.model.display_name))
    sent = await message.answer_photo(
        photo=photo,
        caption=caption,
        reply_markup=back_to_menu_keyboard(lang),
    )
    if sent and sent.photo:
        await service.record_telegram_file_id(user.id, generated.record_id, sent.photo[-1].file_id)
