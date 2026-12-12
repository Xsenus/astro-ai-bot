"""Русский комментарий: Stage 7.8 проверяет единый composite-анализатор.

Тесты подтверждают, что сообщения, база знаний и доменные сущности анализируются
одинаково безопасно: локальные правила первичны, внешний AI используется только
при явном разрешении и включённых runtime-флагах.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.config import settings
from app.services.ai.base import AIGenerationResult
from app.services.analysis import CompositeAnalysisRequest, CompositeAnalysisService


class FakeAIProvider:
    """Русский комментарий: fake AI provider для проверки gating без сетевых вызовов."""

    def __init__(self) -> None:
        """Русский комментарий: сохраняет число попыток внешнего AI."""

        self.calls: list[dict[str, Any]] = []

    async def generate_text(self, system_prompt: str, user_prompt: str, **kwargs: Any) -> AIGenerationResult:
        """Русский комментарий: возвращает JSON, похожий на безопасную AI-классификацию."""

        self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt, "kwargs": kwargs})
        return AIGenerationResult(
            provider="fake-openai",
            model="fake-model",
            content_text=(
                '{"intent":"ai_help", "response_key":"ai_generated", '
                '"answer_text":"AI-резюме разрешено и выполнено безопасно.", "confidence":0.7}'
            ),
            raw_response={"ok": True},
        )


class FakeSummaryProvider:
    """Русский комментарий: fake summary provider для KnowledgeBase external summary ветки."""

    def __init__(self) -> None:
        """Русский комментарий: фиксирует входы без сети."""

        self.calls: list[tuple[str, str, int]] = []

    async def summarize(self, question: str, local_answer: str, hits: list[Any]) -> str:
        """Русский комментарий: возвращает краткое уточнение поверх локального ответа."""

        self.calls.append((question, local_answer, len(hits)))
        return f"AI summary: {local_answer[:80]}"


@pytest.mark.asyncio
async def test_composite_message_uses_local_catalog_before_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: известный intent не должен вызывать внешний AI даже при allow_external_ai."""

    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    provider = FakeAIProvider()
    service = CompositeAnalysisService(ai_provider=provider)

    result = await service.analyze(
        CompositeAnalysisRequest(kind="message", text="Оплатил два раза, что делать?", allow_external_ai=True)
    )

    assert result.kind == "message"
    assert result.ai_used is False
    assert provider.calls == []
    assert result.intent in {"payment_duplicate", "faq_payment_duplicate", "payment_problem_duplicate"}
    assert "оплат" in result.answer_text.lower() or "заказ" in result.answer_text.lower()
    assert result.to_dict()["source"] == "local_response_catalog"


@pytest.mark.asyncio
async def test_composite_unknown_message_blocks_ai_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: unknown-сообщение не уходит во внешний AI без явного разрешения."""

    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    provider = FakeAIProvider()
    service = CompositeAnalysisService(ai_provider=provider)

    result = await service.analyze({"kind": "message", "text": "qwertyuiop zzzzz blorb snorf"})

    assert result.status == "unknown"
    assert result.ai_used is False
    assert provider.calls == []
    assert result.source == "local_unknown_fallback"


@pytest.mark.asyncio
async def test_composite_unknown_message_can_use_ai_when_all_gates_open(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: внешний AI используется только при трёх разрешениях сразу."""

    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    provider = FakeAIProvider()
    service = CompositeAnalysisService(ai_provider=provider)

    result = await service.analyze(
        {"kind": "message", "text": "qwertyuiop zzzzz blorb snorf", "allow_external_ai": True}
    )

    assert result.ai_used is True
    assert result.source == "external_ai_analysis"
    assert provider.calls and "message_analysis" in str(provider.calls[0])
    assert "AI-резюме" in result.answer_text


@pytest.mark.asyncio
async def test_composite_knowledge_search_and_optional_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: база знаний отвечает локально и может добавить разрешённое AI-резюме."""

    summary_provider = FakeSummaryProvider()
    service = CompositeAnalysisService(external_summary_provider=summary_provider)

    local = await service.analyze(CompositeAnalysisRequest(kind="knowledge", text="Что такое асцендент?"))
    assert local.kind == "knowledge"
    assert local.ai_used is False
    assert local.hits
    assert local.status == "ok"

    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    hybrid = await service.analyze(
        CompositeAnalysisRequest(kind="knowledge", text="Что такое асцендент?", allow_external_ai=True)
    )
    assert hybrid.ai_used is True
    assert hybrid.source == "local_knowledge_base_with_ai_summary"
    assert summary_provider.calls
    assert hybrid.answer_text.startswith("AI summary:")


@pytest.mark.asyncio
async def test_composite_domain_auto_mode_detects_payment_problem(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: auto-mode выбирает доменный анализ по entity_type и не требует OpenAI."""

    monkeypatch.setattr(settings, "allow_live_ai_calls", False)
    service = CompositeAnalysisService(ai_provider=FakeAIProvider())

    result = await service.analyze(
        {
            "kind": "auto",
            "payload": {
                "entity_type": "payment",
                "provider": "yookassa",
                "status": "succeeded",
                "signature_valid": False,
                "amount_mismatch": True,
            },
            "context": {"source": "unit-test", "bot_id": 1},
            "allow_external_ai": True,
        }
    )

    assert result.kind == "domain"
    assert result.status == "critical"
    assert result.ai_used is False
    assert {signal["code"] for signal in result.signals} >= {"invalid_webhook_signature", "payment_invariant_mismatch"}
    assert result.safe_metadata.get("source") == "unit-test"


@pytest.mark.asyncio
async def test_composite_auto_mode_routes_question_to_knowledge() -> None:
    """Русский комментарий: auto-mode отправляет справочные вопросы в базу знаний."""

    service = CompositeAnalysisService()
    result = await service.analyze({"kind": "auto", "text": "Почему docker compose config падает?"})

    assert result.kind == "knowledge"
    assert result.status == "ok"
    assert result.ai_used is False
    assert result.intent != "unknown"
    assert "docker" in (result.answer_text + result.summary).lower()


@pytest.mark.asyncio
async def test_composite_result_is_json_ready() -> None:
    """Русский комментарий: to_dict не должен содержать dataclass/ORM-объекты."""

    service = CompositeAnalysisService()
    result = await service.analyze(
        CompositeAnalysisRequest(kind="domain", entity_type="system", payload={"health": True, "docker_validation_passed": False})
    )

    payload = result.to_dict()
    assert isinstance(payload, dict)
    assert isinstance(payload["signals"], list)
    assert payload["kind"] == "domain"
    assert payload["status"] in {"ok", "warning", "critical"}
