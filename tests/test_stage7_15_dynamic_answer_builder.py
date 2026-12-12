"""Русский комментарий: Stage 7.15 тестирует динамические offline-ответы без OpenAI.

Тесты закрепляют новый слой между большим JSON-каталогом и unknown fallback: если
точного intent нет, но текст содержит понятные сущности проекта, система должна
собрать безопасный локальный ответ и не обращаться к внешнему AI.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from app.services.ai.base import AIGenerationResult
from app.services.analysis.base import AnalysisContext
from app.services.analysis.dynamic_answer_builder import DynamicAnswerBuilder
from app.services.analysis.knowledge_base import KnowledgeBaseAnswer
from app.services.analysis.message_analyzer import MessageAnalysisService
from app.services.content.local_intent import LocalIntent
from app.services.content.response_catalog import DEFAULT_UNKNOWN_RESPONSE_KEY, get_catalog
from scripts.dynamic_answer_demo import build_payload as build_dynamic_demo_payload
from scripts.expand_response_database_stage7_15 import expand_payload


@dataclass
class UnknownRouter:
    """Русский комментарий: тестовый router, который всегда возвращает unknown."""

    def classify(self, text: str | None) -> LocalIntent:
        """Русский комментарий: имитировать отсутствие точного regex-intent."""

        catalog = get_catalog()
        return LocalIntent("unknown", DEFAULT_UNKNOWN_RESPONSE_KEY, catalog.get(DEFAULT_UNKNOWN_RESPONSE_KEY))


class EmptyKnowledgeBase:
    """Русский комментарий: тестовая база знаний без уверенных совпадений."""

    async def answer(self, question: str | None, *, allow_external_ai: bool = False, external_summary_provider=None):
        """Русский комментарий: вернуть unknown, чтобы проверить dynamic builder ветку."""

        catalog = get_catalog()
        return KnowledgeBaseAnswer(
            question=question or "",
            answer_text=catalog.get(DEFAULT_UNKNOWN_RESPONSE_KEY),
            intent="unknown",
            response_key=DEFAULT_UNKNOWN_RESPONSE_KEY,
            confidence=0.0,
            used_external_ai=False,
            hits=(),
        )


class CountingAIProvider:
    """Русский комментарий: fake AI provider считает вызовы и не ходит в сеть."""

    def __init__(self) -> None:
        """Русский комментарий: подготовить счётчик сетевых вызовов."""

        self.calls = 0

    async def generate_text(self, **kwargs) -> AIGenerationResult:
        """Русский комментарий: вернуть fake ответ, если код ошибочно дойдёт до AI."""

        self.calls += 1
        return AIGenerationResult(
            provider="fake",
            model="fake",
            content_text='{"intent":"fake","answer_text":"fake"}',
            raw_response={},
        )


def test_dynamic_answer_builder_payment_operations() -> None:
    """Русский комментарий: provider + mismatch + duplicate дают payment_operations ответ."""

    answer = DynamicAnswerBuilder().build("Prodamus webhook дважды пришёл, amount mismatch и подпись странная")
    assert answer is not None
    assert answer.topic == "payment_operations"
    assert "OpenAI" in answer.answer_text
    assert answer.entities["provider"] == "Prodamus"
    assert "open_my_orders" in answer.suggested_actions


def test_dynamic_answer_builder_runtime_operations() -> None:
    """Русский комментарий: Docker/Alembic/health формулировка закрывается локально."""

    answer = DynamicAnswerBuilder().build("docker compose build прошёл, но health/db падает после alembic")
    assert answer is not None
    assert answer.topic == "runtime_operations"
    assert "staging-ready" in answer.answer_text
    assert "run_healthchecks" in answer.suggested_actions


def test_dynamic_answer_builder_astro_explanation() -> None:
    """Русский комментарий: астрологическая комбинация получает безопасный disclaimer."""

    answer = DynamicAnswerBuilder().build("Овен Луна 7 дом для отношений что значит")
    assert answer is not None
    assert answer.topic == "astro_explanation"
    assert "символический контекст" in answer.answer_text
    assert "диагноз" in answer.answer_text


@pytest.mark.asyncio
async def test_message_analysis_uses_dynamic_builder_before_ai(monkeypatch) -> None:
    """Русский комментарий: dynamic builder срабатывает до optional AI provider."""

    monkeypatch.setattr("app.services.analysis.message_analyzer.settings.allow_live_ai_calls", True)
    monkeypatch.setattr("app.services.analysis.message_analyzer.settings.ai_provider", "openai")
    provider = CountingAIProvider()
    service = MessageAnalysisService(
        router=UnknownRouter(),
        knowledge_base=EmptyKnowledgeBase(),
        provider=provider,
        dynamic_builder=DynamicAnswerBuilder(),
    )
    result = await service.analyze_text(
        "YooKassa 403 signature mismatch после оплаты",
        context=AnalysisContext(product_code="finance_report"),
        allow_external_ai=True,
    )
    assert result.source == "local_dynamic_answer_builder"
    assert result.ai_used is False
    assert provider.calls == 0
    assert result.safe_metadata["dynamic_answer"]["topic"] == "payment_operations"


@pytest.mark.asyncio
async def test_message_analysis_unknown_stays_fallback_when_no_entities() -> None:
    """Русский комментарий: если сущностей нет, dynamic builder не выдумывает ответ."""

    service = MessageAnalysisService(
        router=UnknownRouter(),
        knowledge_base=EmptyKnowledgeBase(),
        dynamic_builder=DynamicAnswerBuilder(),
    )
    result = await service.analyze_text("бла бла неопределенное сообщение", allow_external_ai=False)
    assert result.source == "local_unknown_fallback"
    assert result.ai_used is False
    assert result.ai_skipped_reason == "external_ai_not_requested"


def test_stage715_catalog_expansion_is_idempotent() -> None:
    """Русский комментарий: повторное расширение Stage 7.15 не создаёт дубли."""

    payload = get_catalog().export_payload()
    first = expand_payload(payload)
    second = expand_payload(first)
    assert first["message_count"] == second["message_count"]
    assert first["intent_count"] == second["intent_count"]
    assert first["message_count"] >= 50000
    assert first["intent_count"] >= 50000


def test_dynamic_answer_demo_documents_core_cases() -> None:
    """Русский комментарий: demo-документация показывает только offline dynamic ответы."""

    payload = build_dynamic_demo_payload()
    assert payload["case_count"] == 6
    assert payload["matched_count"] == 6
    assert payload["openai_used"] is False
    assert {case["topic"] for case in payload["cases"] if case.get("matched")} >= {
        "payment_operations",
        "runtime_operations",
        "ai_cost",
        "astro_explanation",
    }
