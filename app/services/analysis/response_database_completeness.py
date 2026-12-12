"""Русский комментарий: аудит полноты локальной базы ответов ASTRO AI.

Сервис проверяет, что каталог содержит ключевые темы продукта: продукты, знаки,
планеты, дома, аспекты, платежи, privacy, Docker/staging и AI-cost. Это не
означает «абсолютно все возможные фразы мира», но даёт измеримый контроль, что
база ответов остаётся широкой и пригодной для offline-first поддержки.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from app.services.content.response_catalog import ResponseCatalog, get_catalog


@dataclass(frozen=True)
class CompletenessTopicResult:
    """Русский комментарий: результат проверки одной группы терминов каталога."""

    topic: str
    required_count: int
    covered_count: int
    missing_items: tuple[str, ...]

    @property
    def passed(self) -> bool:
        """Русский комментарий: тема считается покрытой, если нет пропусков."""

        return not self.missing_items

    def to_dict(self) -> dict[str, object]:
        """Русский комментарий: сериализовать тему для JSON-документации."""

        return {
            "topic": self.topic,
            "required_count": self.required_count,
            "covered_count": self.covered_count,
            "missing_items": list(self.missing_items),
            "passed": self.passed,
        }


@dataclass(frozen=True)
class ResponseDatabaseCompletenessReport:
    """Русский комментарий: итоговый отчёт полноты локального каталога."""

    message_count: int
    intent_count: int
    pattern_count: int
    topic_results: tuple[CompletenessTopicResult, ...]

    @property
    def passed(self) -> bool:
        """Русский комментарий: общий статус аудита полноты."""

        return all(topic.passed for topic in self.topic_results)

    @property
    def covered_topics(self) -> int:
        """Русский комментарий: количество полностью покрытых тематических групп."""

        return sum(1 for topic in self.topic_results if topic.passed)

    def to_dict(self) -> dict[str, object]:
        """Русский комментарий: вернуть JSON-ready payload отчёта."""

        return {
            "message_count": self.message_count,
            "intent_count": self.intent_count,
            "pattern_count": self.pattern_count,
            "topic_count": len(self.topic_results),
            "covered_topics": self.covered_topics,
            "passed": self.passed,
            "topics": [topic.to_dict() for topic in self.topic_results],
        }


class ResponseDatabaseCompletenessService:
    """Русский комментарий: измеряет практическую широту response catalog.

    Проверка работает по нормализованному текстовому индексу сообщений, ключей,
    intent names и regex-patterns. Она не вызывает сеть и не читает персональные
    данные пользователей.
    """

    TOPICS: dict[str, tuple[str, ...]] = {
        "products": (
            "мини-отчёт",
            "финансовый отчёт",
            "отчёт про отношения",
            "детский отчёт",
            "соляр",
            "vip",
        ),
        "zodiac_signs": (
            "овен",
            "телец",
            "близнецы",
            "рак",
            "лев",
            "дева",
            "весы",
            "скорпион",
            "стрелец",
            "козерог",
            "водолей",
            "рыбы",
        ),
        "planets": (
            "солнце",
            "луна",
            "меркурий",
            "венера",
            "марс",
            "юпитер",
            "сатурн",
            "уран",
            "нептун",
            "плутон",
        ),
        "houses_aspects": (
            "1 дом",
            "2 дом",
            "3 дом",
            "4 дом",
            "5 дом",
            "6 дом",
            "7 дом",
            "8 дом",
            "9 дом",
            "10 дом",
            "11 дом",
            "12 дом",
            "соединение",
            "квадрат",
            "трин",
            "оппозиция",
            "секстиль",
        ),
        "payments": (
            "оплата",
            "двойное списание",
            "возврат",
            "чек",
            "yookassa",
            "prodamus",
            "telegram stars",
            "webhook",
        ),
        "reports_pdf": (
            "pdf",
            "отчёт не пришёл",
            "повторная отправка",
            "storage",
            "playwright",
            "quality gate",
        ),
        "ai_cost_privacy": (
            "openai",
            "ai cache",
            "кэш",
            "стоимость",
            "персональные данные",
            "анонимизация",
            "удаление данных",
        ),
        "ops_staging": (
            "docker",
            "postgresql",
            "redis",
            "alembic",
            "healthcheck",
            "smoke",
            "staging-ready",
            "backup",
            "restore",
            "rollback",
        ),
    }

    def __init__(self, catalog: ResponseCatalog | None = None) -> None:
        """Русский комментарий: каталог можно внедрить для unit-тестов."""

        self.catalog = catalog or get_catalog()

    def evaluate(self) -> ResponseDatabaseCompletenessReport:
        """Русский комментарий: проверить все обязательные тематические группы."""

        index = self._catalog_index()
        topic_results = tuple(
            self._evaluate_topic(topic, required_items, index)
            for topic, required_items in self.TOPICS.items()
        )
        return ResponseDatabaseCompletenessReport(
            message_count=len(self.catalog.messages),
            intent_count=len(self.catalog.intents),
            pattern_count=sum(len(rule.patterns) for rule in self.catalog.intents),
            topic_results=topic_results,
        )

    def _catalog_index(self) -> str:
        """Русский комментарий: собрать один нормализованный текстовый индекс каталога."""

        chunks: list[str] = []
        chunks.extend(self.catalog.messages.keys())
        chunks.extend(self.catalog.messages.values())
        for rule in self.catalog.intents:
            chunks.append(rule.intent)
            chunks.append(rule.response_key)
            chunks.extend(rule.patterns)
        return "\n".join(chunks).lower().replace("ё", "е")

    def _evaluate_topic(self, topic: str, required_items: Iterable[str], index: str) -> CompletenessTopicResult:
        """Русский комментарий: проверить одну тему через substring-поиск."""

        normalized_items = tuple(str(item).lower().replace("ё", "е") for item in required_items)
        missing = tuple(item for item in normalized_items if item not in index)
        return CompletenessTopicResult(
            topic=topic,
            required_count=len(normalized_items),
            covered_count=len(normalized_items) - len(missing),
            missing_items=missing,
        )
