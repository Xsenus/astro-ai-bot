"""Русский комментарий: модуль `app/bot/keyboards/main.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

BTN_MINI = "✨ Получить мини-отчёт"
BTN_MINI_REPORT = BTN_MINI
BTN_PRODUCTS = "🪐 Купить отчёт"
BTN_BUY_REPORT = BTN_PRODUCTS
BTN_MY_REPORTS = "📄 Мои отчёты"
BTN_SKY = "🌙 Небо сегодня"
BTN_PERSONAL_MONTH = "🧭 Личный месяц"
BTN_REVIEWS = "🗓 Сверки"
BTN_SUPPORT = "💬 Поддержка"


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    """Русский комментарий: функция `main_menu_keyboard` в `app/bot/keyboards/main.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_MINI)],
            [KeyboardButton(text=BTN_PRODUCTS), KeyboardButton(text=BTN_MY_REPORTS)],
            [KeyboardButton(text=BTN_SKY), KeyboardButton(text=BTN_PERSONAL_MONTH)],
            [KeyboardButton(text=BTN_REVIEWS), KeyboardButton(text=BTN_SUPPORT)],
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите действие",
    )
