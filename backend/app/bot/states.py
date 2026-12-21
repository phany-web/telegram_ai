"""FSM states for multi-step bot flows."""

from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class ChatStates(StatesGroup):
    chatting = State()


class ImageStates(StatesGroup):
    waiting_prompt = State()


class DocumentStates(StatesGroup):
    waiting_file = State()
    asking = State()


class TranslateStates(StatesGroup):
    waiting_text = State()


class CodingStates(StatesGroup):
    waiting_prompt = State()


class AcademicStates(StatesGroup):
    waiting_text = State()


class VoiceStates(StatesGroup):
    waiting_audio = State()
