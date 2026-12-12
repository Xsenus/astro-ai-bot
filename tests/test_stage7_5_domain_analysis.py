"""Русский комментарий: тесты Stage 7.5 для offline/online анализа доменных сущностей."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.config import settings
from app.services.ai.base import AIGenerationResult, AIProvider
from app.services.analysis import DomainAnalysisInput, DomainAnalysisService


class FakeDomainAIProvider(AIProvider):
    """Русский комментарий: тестовый AI provider не ходит в сеть и возвращает краткое резюме."""

    provider_name = "fake-openai"

    async def generate_text(self, system_prompt, user_prompt, metadata=None):
        """Русский комментарий: имитирует внешний AI только для проверки opt-in ветки."""

        return AIGenerationResult(
            content_text="AI-резюме: локальные сигналы проверены, критические решения остаются за правилами.",
            model="fake-model",
            provider=self.provider_name,
            input_tokens=10,
            output_tokens=12,
            cost_estimate=Decimal("0"),
            raw_response={"fake": True},
        )


@pytest.mark.asyncio
async def test_domain_analyzer_order_detects_bot_mismatch_and_missing_report():
    """Русский комментарий: оплаченный заказ без отчёта и с чужим user_bot_id считается критичным."""

    result = await DomainAnalysisService().analyze(
        DomainAnalysisInput(
            entity_type="order",
            payload={
                "bot_id": 1,
                "user_id": 10,
                "user_bot_id": 2,
                "product_bot_id": 1,
                "birth_profile_bot_id": 1,
                "status": "paid",
                "amount": "990.00",
                "currency": "RUB",
                "report_count": 0,
            },
        )
    )

    assert result.status == "critical"
    assert result.ai_used is False
    codes = {signal.code for signal in result.signals}
    assert "paid_order_without_report" in codes
    assert "bot_id_mismatch" in codes
    assert result.health_score < 80


@pytest.mark.asyncio
async def test_domain_analyzer_payment_rejects_invalid_webhook_invariants():
    """Русский комментарий: платёж с плохой подписью и mismatch блокируется локально."""

    result = await DomainAnalysisService().analyze(
        {
            "entity_type": "payment",
            "bot_id": 1,
            "provider": "yookassa",
            "provider_payment_id": "pay_1",
            "status": "succeeded",
            "signature_valid": False,
            "amount_mismatch": True,
        }
    )

    assert result.status == "critical"
    assert {signal.code for signal in result.signals} >= {"invalid_webhook_signature", "payment_invariant_mismatch"}
    assert result.ai_skipped_reason == "external_ai_not_requested"


@pytest.mark.asyncio
async def test_domain_analyzer_report_finds_quality_and_forbidden_claims():
    """Русский комментарий: отчёт с failed quality и опасной формулировкой нельзя отправлять."""

    result = await DomainAnalysisService().analyze(
        {
            "entity_type": "report",
            "bot_id": 1,
            "report_id": 7,
            "product_code": "finance_report",
            "status": "failed_quality_check",
            "quality_status": "failed",
            "content_text": "Это гарантированная прибыль и 100% результат.",
            "pdf_file_exists": False,
        }
    )

    codes = {signal.code for signal in result.signals}
    assert result.status == "critical"
    assert "quality_failed" in codes
    assert "forbidden_report_claim" in codes


@pytest.mark.asyncio
async def test_domain_analyzer_ai_generation_detects_disabled_live_ai_and_cache_tokens(monkeypatch):
    """Русский комментарий: AI-событие проверяется без сетевого вызова и ловит cost/cache ошибки."""

    monkeypatch.setattr(settings, "allow_live_ai_calls", False)
    result = await DomainAnalysisService().analyze(
        {
            "entity_type": "ai_generation",
            "bot_id": 1,
            "ai_used": True,
            "allow_live_ai_calls": False,
            "generation_source": "cache_hit",
            "input_tokens": 25,
            "output_tokens": 2,
            "cost_estimate": "2.00",
        }
    )

    codes = {signal.code for signal in result.signals}
    assert result.status == "critical"
    assert "ai_used_while_disabled" in codes
    assert "cache_hit_has_tokens" in codes
    assert "high_ai_cost" in codes


@pytest.mark.asyncio
async def test_domain_analyzer_system_blocks_fake_staging_ready():
    """Русский комментарий: нельзя ставить staging-ready без успешного Docker validation."""

    result = await DomainAnalysisService().analyze(
        {
            "entity_type": "system",
            "health": True,
            "api_health": True,
            "db_health": True,
            "docker_validation_passed": False,
            "staging_ready": True,
        }
    )

    assert result.status == "critical"
    assert "staging_ready_without_docker" in {signal.code for signal in result.signals}


@pytest.mark.asyncio
async def test_domain_analyzer_unknown_entity_returns_warning_not_exception():
    """Русский комментарий: неизвестный тип сущности не ломает диагностику."""

    result = await DomainAnalysisService().analyze({"entity_type": "strange", "bot_id": 1})

    assert result.status == "warning"
    assert result.signals[0].code == "unknown_entity_type"


@pytest.mark.asyncio
async def test_domain_analyzer_uses_ai_summary_only_when_explicitly_allowed(monkeypatch):
    """Русский комментарий: AI-резюме включается только при allow_external_ai и runtime-разрешении."""

    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")

    result = await DomainAnalysisService(provider=FakeDomainAIProvider()).analyze(
        DomainAnalysisInput(entity_type="bot", payload={"bot_id": 1, "status": "active", "active_payment_provider": "mock"}),
        allow_external_ai=True,
    )

    assert result.ai_used is True
    assert result.source == "offline_rules_plus_ai_summary"
    assert result.ai_summary and "AI-резюме" in result.ai_summary
    assert result.safe_metadata["bot_id"] == 1


@pytest.mark.asyncio
async def test_domain_analyzer_blocks_ai_summary_by_default_even_with_provider(monkeypatch):
    """Русский комментарий: provider injection не делает сетевой/AI-вызов без явного разрешения."""

    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")

    result = await DomainAnalysisService(provider=FakeDomainAIProvider()).analyze(
        DomainAnalysisInput(entity_type="bot", payload={"bot_id": 1, "status": "active", "active_payment_provider": "mock"}),
        allow_external_ai=False,
    )

    assert result.ai_used is False
    assert result.ai_skipped_reason == "external_ai_not_requested"
