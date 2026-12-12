"""Русский комментарий: файл `app/services/content/__init__.py` описывает часть проекта ASTRO AI.

Local content and intent routing helpers.

This package is deliberately network-free. It is used before any AI provider so
Telegram FAQ/support/menu text never needs an OpenAI request.
"""

from app.services.content.local_intent import LocalIntent, LocalIntentRouter
from app.services.content.response_catalog import ResponseCatalog, get_response

__all__ = ["LocalIntent", "LocalIntentRouter", "ResponseCatalog", "get_response"]
