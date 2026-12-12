"""Русский комментарий: модуль `app/services/analysis/base.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AnalysisContext:
    """Русский комментарий: контекст анализа сообщения без персональных секретов.

    Объект передаётся в offline/online анализатор, чтобы он понимал, на каком шаге
    находится пользователь, но не получал платёжные токены, ключи или сырые webhook-данные.
    """

    bot_id: int | None = None
    user_id: int | None = None
    language: str = "ru"
    product_code: str | None = None
    conversation_stage: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AnalysisResult:
    """Русский комментарий: единый результат анализа с ИИ и без ИИ.

    `source` показывает, откуда пришёл ответ: локальный каталог, локальный fallback
    или внешний AI. Благодаря этому обработчики могут логировать решение и не гадать,
    был ли сетевой вызов.
    """

    intent: str
    response_key: str
    answer_text: str
    confidence: float
    source: str
    ai_used: bool = False
    ai_skipped_reason: str | None = None
    needs_human_support: bool = False
    suggested_actions: list[str] = field(default_factory=list)
    safe_metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_unknown(self) -> bool:
        """Русский комментарий: быстрый флаг, что локальные правила не нашли intent."""

        return self.intent == "unknown"


# Русский комментарий: совместимый alias нужен для старых модулей базы знаний,
# которые исторически называли результат анализа `MessageAnalysisResult`.
MessageAnalysisResult = AnalysisResult
