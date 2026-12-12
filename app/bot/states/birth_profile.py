"""Русский комментарий: модуль `app/bot/states/birth_profile.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from aiogram.fsm.state import State, StatesGroup


class BirthProfileStates(StatesGroup):
    """Русский комментарий: класс `BirthProfileStates` в `app/bot/states/birth_profile.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    name = State()
    birth_date = State()
    birth_time = State()
    birth_city = State()
    birth_offset = State()
