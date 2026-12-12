"""Русский комментарий: аудит полноты локального каталога ответов ASTRO AI.

Модуль не вызывает OpenAI и не меняет бизнес-логику. Он нужен как
машиночитаемая проверка, что большая база ответов действительно покрывает
ключевые темы MVP: продукты, платежи, приватность, AI-режимы, астрологические
термины и server/staging troubleshooting. Проверка используется в тестах,
локальной валидации и документации.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.content.response_catalog import ResponseCatalog, get_catalog, invalid_catalog_patterns


@dataclass(frozen=True)
class CatalogTopicRequirement:
    """Русский комментарий: одно требование к покрытию темы в каталоге ответов."""

    code: str
    title: str
    keywords: tuple[str, ...]
    minimum_hits: int = 1


@dataclass(frozen=True)
class CatalogAuditFinding:
    """Русский комментарий: диагностическое замечание аудита каталога."""

    code: str
    severity: str
    message: str
    recommendation: str


@dataclass(frozen=True)
class ResponseCatalogAuditReport:
    """Русский комментарий: итог аудита локальной базы ответов без секретов."""

    message_count: int
    intent_count: int
    pattern_count: int
    covered_topics: dict[str, int]
    missing_topics: tuple[str, ...]
    duplicate_message_keys: tuple[str, ...]
    duplicate_intents: tuple[str, ...]
    invalid_patterns: tuple[str, ...]
    findings: tuple[CatalogAuditFinding, ...] = field(default_factory=tuple)

    @property
    def is_ready(self) -> bool:
        """Русский комментарий: флаг готовности каталога для MVP quality gate."""

        return not self.missing_topics and not self.duplicate_message_keys and not self.invalid_patterns

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть JSON-ready отчёт для CLI, тестов и админки."""

        return {
            "message_count": self.message_count,
            "intent_count": self.intent_count,
            "pattern_count": self.pattern_count,
            "covered_topics": dict(self.covered_topics),
            "missing_topics": list(self.missing_topics),
            "duplicate_message_keys": list(self.duplicate_message_keys),
            "duplicate_intents": list(self.duplicate_intents),
            "invalid_patterns": list(self.invalid_patterns),
            "findings": [finding.__dict__ for finding in self.findings],
            "is_ready": self.is_ready,
        }


class ResponseCatalogAuditService:
    """Русский комментарий: проверяет полноту и техническую целостность базы ответов.

    Аудит специально устроен проще, чем поисковый анализ: он не классифицирует
    пользователя, а подтверждает, что каталог содержит обязательные темы и regex
    паттерны компилируются. Это снижает риск случайно выпустить неполную базу
    после массового расширения JSON.
    """

    DEFAULT_REQUIREMENTS: tuple[CatalogTopicRequirement, ...] = (
        CatalogTopicRequirement("onboarding", "Онбординг", ("/start", "профиль", "знакомство"), 2),
        CatalogTopicRequirement("birth_profile", "Профиль рождения", ("дата рождения", "время рождения", "город рождения"), 3),
        CatalogTopicRequirement("products", "Продукты", ("free_mini_report", "finance_report", "relationship_report", "vip_all_reports"), 4),
        CatalogTopicRequirement("payments", "Оплаты", ("оплата", "платеж", "платёж", "возврат", "чек"), 5),
        CatalogTopicRequirement("providers", "Провайдеры оплат", ("yookassa", "prodamus", "telegram stars", "mock"), 4),
        CatalogTopicRequirement("reports", "Отчёты", ("pdf", "отчёт", "отчет", "повторная отправка"), 4),
        CatalogTopicRequirement("privacy", "Приватность", ("удалить данные", "анонимизация", "персональные данные"), 3),
        CatalogTopicRequirement("ai_cost", "ИИ и расходы", ("openai", "кэш", "cache", "без ии", "без ai"), 4),
        CatalogTopicRequirement("staging", "Staging/Docker", ("docker", "staging", "healthcheck", "alembic", "smoke"), 5),
        CatalogTopicRequirement("astrology", "Астрология", ("асцендент", "луна", "меркурий", "дом гороскопа", "аспект"), 5),
    )

    def __init__(self, catalog: ResponseCatalog | None = None) -> None:
        """Русский комментарий: принимает каталог для тестов или загружает production JSON."""

        self.catalog = catalog or get_catalog()

    def audit(self, requirements: tuple[CatalogTopicRequirement, ...] | None = None) -> ResponseCatalogAuditReport:
        """Русский комментарий: выполнить полный offline-аудит каталога."""

        requirements = requirements or self.DEFAULT_REQUIREMENTS
        searchable_text = self._searchable_text()
        covered_topics: dict[str, int] = {}
        missing_topics: list[str] = []
        for requirement in requirements:
            hits = self._count_hits(searchable_text, requirement.keywords)
            covered_topics[requirement.code] = hits
            if hits < requirement.minimum_hits:
                missing_topics.append(requirement.code)

        duplicate_message_keys = self._duplicates(self.catalog.messages.keys())
        duplicate_intents = self._duplicates(rule.intent for rule in self.catalog.intents)
        invalid_patterns = self._invalid_patterns()
        findings = self._findings(
            missing_topics=tuple(missing_topics),
            duplicate_message_keys=duplicate_message_keys,
            invalid_patterns=invalid_patterns,
        )
        return ResponseCatalogAuditReport(
            message_count=len(self.catalog.messages),
            intent_count=len(self.catalog.intents),
            pattern_count=sum(len(rule.patterns) for rule in self.catalog.intents),
            covered_topics=covered_topics,
            missing_topics=tuple(missing_topics),
            duplicate_message_keys=duplicate_message_keys,
            duplicate_intents=duplicate_intents,
            invalid_patterns=invalid_patterns,
            findings=findings,
        )

    def _searchable_text(self) -> str:
        """Русский комментарий: объединяет тексты, ключи, intent names и regex в один индекс."""

        chunks: list[str] = []
        for key, text in self.catalog.messages.items():
            chunks.append(f"{key} {text}")
        for rule in self.catalog.intents:
            chunks.append(f"{rule.intent} {rule.response_key} {' '.join(rule.patterns)}")
        return "\n".join(chunks).lower().replace("ё", "е")

    @staticmethod
    def _count_hits(searchable_text: str, keywords: tuple[str, ...]) -> int:
        """Русский комментарий: считает, сколько обязательных слов темы найдено в каталоге."""

        return sum(1 for keyword in keywords if keyword.lower().replace("ё", "е") in searchable_text)

    @staticmethod
    def _duplicates(values: object) -> tuple[str, ...]:
        """Русский комментарий: возвращает повторяющиеся значения в стабильном порядке."""

        seen: set[str] = set()
        duplicated: set[str] = set()
        for value in values:  # type: ignore[assignment]
            item = str(value)
            if item in seen:
                duplicated.add(item)
            seen.add(item)
        return tuple(sorted(duplicated))

    def _invalid_patterns(self) -> tuple[str, ...]:
        """Русский комментарий: проверяет компиляцию всех regex-паттернов каталога."""

        entries = ((rule.intent, pattern) for rule in self.catalog.intents for pattern in rule.patterns)
        return tuple(f"{intent}: {pattern} ({error})" for intent, pattern, error in invalid_catalog_patterns(entries))

    @staticmethod
    def _findings(
        *,
        missing_topics: tuple[str, ...],
        duplicate_message_keys: tuple[str, ...],
        invalid_patterns: tuple[str, ...],
    ) -> tuple[CatalogAuditFinding, ...]:
        """Русский комментарий: превращает технические ошибки в понятные рекомендации."""

        findings: list[CatalogAuditFinding] = []
        if missing_topics:
            findings.append(
                CatalogAuditFinding(
                    code="missing_required_topics",
                    severity="error",
                    message="В каталоге не хватает обязательных тем: " + ", ".join(missing_topics),
                    recommendation="Добавьте prepared messages и intent patterns по указанным темам.",
                )
            )
        if duplicate_message_keys:
            findings.append(
                CatalogAuditFinding(
                    code="duplicate_message_keys",
                    severity="error",
                    message="Найдены повторяющиеся ключи сообщений.",
                    recommendation="Сделайте ключи уникальными до экспорта JSON.",
                )
            )
        if invalid_patterns:
            findings.append(
                CatalogAuditFinding(
                    code="invalid_regex_patterns",
                    severity="error",
                    message="Часть regex-паттернов не компилируется.",
                    recommendation="Исправьте regex перед выпуском, иначе локальный router может падать.",
                )
            )
        if not findings:
            findings.append(
                CatalogAuditFinding(
                    code="catalog_ready",
                    severity="info",
                    message="Каталог покрывает обязательные MVP-темы и regex-паттерны валидны.",
                    recommendation="Продолжайте расширять long-tail формулировки через staged JSON export.",
                )
            )
        return tuple(findings)
