"""Русский комментарий: модуль `tests/test_stage7_4_analysis_catalog_docs.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.config import settings
from app.services.ai.base import AIGenerationResult, AIProvider
from app.services.analysis import AnalysisContext, MessageAnalysisService
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import get_catalog


class FakeAnalysisProvider(AIProvider):
    """Русский комментарий: тестовый provider не выполняет сеть и возвращает JSON."""

    provider_name = "fake-openai"

    async def generate_text(self, system_prompt, user_prompt, metadata=None):
        """Русский комментарий: функция `generate_text` в `tests/test_stage7_4_analysis_catalog_docs.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return AIGenerationResult(
            content_text=(
                '{"intent":"custom_question","response_key":"ai_generated",'
                '"answer_text":"AI-safe ответ без секретов",'
                '"confidence":0.77,"needs_human_support":false,'
                '"suggested_actions":["offer_support"]}'
            ),
            model="fake-model",
            provider=self.provider_name,
            input_tokens=12,
            output_tokens=8,
            cost_estimate=Decimal("0"),
            raw_response={"fake": True},
        )


@pytest.mark.asyncio
async def test_message_analysis_uses_local_catalog_before_ai(monkeypatch):
    """Русский комментарий: функция `test_message_analysis_uses_local_catalog_before_ai` в `tests/test_stage7_4_analysis_catalog_docs.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")

    result = await MessageAnalysisService(provider=FakeAnalysisProvider()).analyze_text(
        "Оплатил два раза, что делать?",
        context=AnalysisContext(bot_id=1, conversation_stage="support"),
        allow_external_ai=True,
    )

    assert result.intent == "payment_duplicate"
    assert result.source == "local_response_catalog"
    assert result.ai_used is False
    assert "open_my_orders" in result.suggested_actions


@pytest.mark.asyncio
async def test_message_analysis_blocks_external_ai_by_default(monkeypatch):
    """Русский комментарий: функция `test_message_analysis_blocks_external_ai_by_default` в `tests/test_stage7_4_analysis_catalog_docs.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    monkeypatch.setattr(settings, "allow_live_ai_calls", False)
    monkeypatch.setattr(settings, "ai_provider", "mock")

    result = await MessageAnalysisService(provider=FakeAnalysisProvider()).analyze_text(
        "Очень необычный вопрос, которого нет в базе",
        context=AnalysisContext(bot_id=1, user_id=2),
        allow_external_ai=False,
    )

    assert result.intent == "unknown"
    assert result.source == "local_unknown_fallback"
    assert result.ai_used is False
    assert result.ai_skipped_reason == "external_ai_not_requested"


@pytest.mark.asyncio
async def test_message_analysis_can_use_injected_ai_when_explicitly_allowed(monkeypatch):
    """Русский комментарий: функция `test_message_analysis_can_use_injected_ai_when_explicitly_allowed` в `tests/test_stage7_4_analysis_catalog_docs.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")

    result = await MessageAnalysisService(provider=FakeAnalysisProvider()).analyze_text(
        "Составь необычный ответ на редкий вопрос",
        context=AnalysisContext(bot_id=1, user_id=2, product_code="vip_all_reports"),
        allow_external_ai=True,
    )

    assert result.intent == "custom_question"
    assert result.source == "external_ai_analysis"
    assert result.ai_used is True
    assert result.safe_metadata["bot_id"] == 1
    assert "secret" not in str(result.safe_metadata).lower()


def test_response_catalog_expanded_for_offline_support():
    """Русский комментарий: функция `test_response_catalog_expanded_for_offline_support` в `tests/test_stage7_4_analysis_catalog_docs.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payload = get_catalog().export_payload()
    assert payload["message_count"] >= 400
    assert payload["intent_count"] >= 350
    assert payload["pattern_count"] >= 500


def test_response_catalog_has_zodiac_product_answers():
    """Русский комментарий: функция `test_response_catalog_has_zodiac_product_answers` в `tests/test_stage7_4_analysis_catalog_docs.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    catalog = get_catalog()
    assert "Овен" in catalog.get("zodiac_aries_finance")
    assert "Рыбы" in catalog.get("zodiac_pisces_relationship")
    assert "VIP" in catalog.get("zodiac_leo_vip")


def test_local_router_classifies_astrology_and_ai_cost_questions():
    """Русский комментарий: функция `test_local_router_classifies_astrology_and_ai_cost_questions` в `tests/test_stage7_4_analysis_catalog_docs.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    router = LocalIntentRouter()
    assert router.classify("Что такое асцендент в карте?").intent == "astrology_ascendant"
    assert router.classify("Как минимизировать расходы OpenAI и токены?").intent == "ai_cost"
    assert router.classify("Овен и финансы — что можно сказать?").intent == "zodiac_aries_finance"


def test_response_catalog_has_planets_houses_ops_and_limitations():
    """Русский комментарий: проверяет новые разделы расширенной локальной БД ответов Stage 7.5."""

    catalog = get_catalog()
    assert "Меркурий" in catalog.get("astro_planet_mercury")
    assert "7-й дом" in catalog.get("astro_house_7")
    assert "docker compose build" in catalog.get("ops_docker_build")
    assert "не ставит медицинские диагнозы" in catalog.get("limit_medical")


def test_local_router_classifies_stage7_5_expanded_knowledge():
    """Русский комментарий: проверяет локальные правила для справки, эксплуатации и ограничений."""

    router = LocalIntentRouter()
    assert router.classify("Что такое Меркурий в карте?").intent == "astro_planet_mercury"
    assert router.classify("Что значит 7 дом гороскопа?").intent == "astro_house_7"
    assert router.classify("как работает alembic upgrade head").intent == "ops_alembic_upgrade"
    assert router.classify("можно ли ставить медицинские диагнозы?").intent in {"limit_medical", "report_not_medical"}
