from aiogram import Router

from app.bot.handlers import (
    academic,
    chat,
    documents,
    fallback,
    features,
    help,
    history,
    images,
    models,
    settings,
    start,
    tools,
    voice,
)


def get_routers() -> list[Router]:
    """All routers in the order they are checked.

    State-specific tool routers come before `chat` (which handles general plain text),
    and `fallback` must stay last.
    """
    return [
        start.router,
        help.router,
        settings.router,
        models.router,
        history.router,
        images.router,
        documents.router,
        academic.router,
        tools.router,
        voice.router,
        features.router,
        chat.router,
        fallback.router,
    ]
