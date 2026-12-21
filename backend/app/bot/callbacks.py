"""Typed callback data for inline buttons (max 64 bytes each when packed)."""

from __future__ import annotations

from enum import StrEnum

from aiogram.filters.callback_data import CallbackData

from app.services.academic.prompts import AcademicMode


class MenuAction(StrEnum):
    MAIN = "main"
    CHAT = "chat"
    ACADEMIC = "academic"
    MODELS = "models"
    IMAGE = "image"
    DOCUMENT = "document"
    TRANSLATE = "translate"
    CODING = "coding"
    VOICE = "voice"
    HISTORY = "history"
    PROFILE = "profile"
    SETTINGS = "settings"
    HELP = "help"
    LANGUAGE = "language"


class MenuCallback(CallbackData, prefix="m"):
    action: MenuAction


class LanguageCallback(CallbackData, prefix="lang"):
    code: str


class ModelCallback(CallbackData, prefix="model"):
    model_id: int


class ChatAction(StrEnum):
    NEW = "new"


class ChatCallback(CallbackData, prefix="chat"):
    action: ChatAction


class HistoryAction(StrEnum):
    LIST = "list"
    VIEW = "view"
    CONTINUE = "continue"
    DELETE = "delete"
    CONFIRM_DELETE = "confirm_delete"


class HistoryCallback(CallbackData, prefix="hist"):
    action: HistoryAction
    conversation_id: int = 0
    page: int = 1


class DocumentAction(StrEnum):
    LIST = "list"
    SELECT = "select"
    SUMMARIZE = "summarize"
    DELETE = "delete"
    UPLOAD = "upload"


class DocumentCallback(CallbackData, prefix="doc"):
    action: DocumentAction
    document_id: int = 0


class TranslateCallback(CallbackData, prefix="tr"):
    target: str  # e.g. "km", "en", "fr", "ja", "zh", "ko", "auto"


class CodingMode(StrEnum):
    WRITE = "write"
    EXPLAIN = "explain"
    DEBUG = "debug"
    REVIEW = "review"


class CodingCallback(CallbackData, prefix="code"):
    mode: CodingMode


class AcademicCallback(CallbackData, prefix="acad"):
    mode: AcademicMode


class VoiceCallback(CallbackData, prefix="voice"):
    action: str  # "toggle_tts"


class SettingsAction(StrEnum):
    STYLE_MENU = "style_menu"
    SET_STYLE = "set_style"
    TOGGLE_HISTORY = "toggle_history"
    CONTEXT_MENU = "context_menu"
    SET_CONTEXT = "set_context"
    DELETE_DATA = "delete_data"
    CONFIRM_DELETE_DATA = "confirm_delete"


class SettingsCallback(CallbackData, prefix="set"):
    action: SettingsAction
    value: str = ""
