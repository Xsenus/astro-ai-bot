"""Выбор официального сервера Telegram для Bot API."""

from app.config import settings


def telegram_session_options() -> dict:
    """Подключает отдельную сессию только при выборе Telegram Test Environment."""
    if not settings.telegram_api_test_environment:
        return {}
    from aiogram.client.session.aiohttp import AiohttpSession
    from aiogram.client.telegram import TEST

    return {"session": AiohttpSession(api=TEST)}
