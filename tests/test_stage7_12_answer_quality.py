"""Русский комментарий: тесты Stage 7.12 для quality audit и расширенной базы ответов."""

from __future__ import annotations

import copy

import pytest

from app.services.analysis.answer_orchestrator import AnswerOrchestrator, AnswerRequest
from app.services.analysis.answer_quality import AnswerQualityService
from app.services.analysis.composite import CompositeAnalysisResult
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import ResponseCatalog
from scripts.answer_quality_audit import build_payload
from scripts.expand_response_database_stage7_12 import apply_entries, build_entries


class UnsafeCompositeService:
    """Русский комментарий: fake composite service возвращает небезопасный ответ для проверки блокировки."""

    async def analyze(self, request):
        """Русский комментарий: имитирует ошибочный внешний текст с секретом без сетевых вызовов."""

        return CompositeAnalysisResult(
            kind="message",
            status="ok",
            summary="unsafe fake",
            answer_text="Ваш ключ sk-test_123456789012345678901234567890 нельзя отправлять пользователю",
            source="external_ai_analysis",
            ai_used=True,
            confidence=0.9,
            intent="unknown",
            response_key="unsafe_fake",
            safe_metadata={},
        )


def test_answer_quality_accepts_safe_local_response():
    """Русский комментарий: безопасный локальный ответ проходит quality gate."""

    report = AnswerQualityService().evaluate_answer(
        "Готовый PDF можно повторно получить через /my_reports. Это не запускает новую AI-генерацию.",
        intent="report_resend",
        source="local_response_catalog",
        ai_used=False,
    )

    assert report.passed is True
    assert report.status == "passed"
    assert report.score == 1.0


def test_answer_quality_blocks_secret_and_unsafe_claims():
    """Русский комментарий: валидатор блокирует секреты и опасные обещания."""

    report = AnswerQualityService().evaluate_answer(
        "SECRET_KEY=super-secret-value и 100% прибыль без риска заработаете завтра",
        intent="finance_report",
        source="external_ai_analysis",
        ai_used=True,
        allow_external_ai=False,
    )

    assert report.should_block_auto_send is True
    codes = {issue.code for issue in report.issues}
    assert "ai_used_without_permission" in codes
    assert any(code.startswith("secret_") for code in codes)
    assert "financial_guarantee" in codes


def test_response_catalog_quality_audit_passes_for_full_catalog():
    """Русский комментарий: весь локальный каталог проходит новый quality audit."""

    payload = build_payload()

    assert payload["passed"] is True
    assert payload["message_count"] >= 15000
    assert payload["intent_count"] >= 15000
    assert payload["issues_by_severity"] == {}


@pytest.mark.asyncio
async def test_answer_orchestrator_replaces_blocked_text_with_safe_fallback():
    """Русский комментарий: оркестратор не отправляет unsafe AI-текст пользователю."""

    plan = await AnswerOrchestrator(composite_service=UnsafeCompositeService()).build_plan(
        AnswerRequest(text="проверь мой ответ", allow_external_ai=False)
    )

    assert plan.response_key == "unknown_command"
    assert "sk-test" not in plan.text
    assert plan.needs_human_support is True
    assert "quality:blocked" in plan.audit_tags
    assert plan.safe_metadata["answer_quality"]["should_block_auto_send"] is True


def test_stage712_catalog_expansion_is_idempotent_on_copy():
    """Русский комментарий: генератор Stage 7.12 не создаёт дубли при повторном применении."""

    catalog = ResponseCatalog.load()
    payload = catalog.export_payload()
    messages, intents = build_entries()
    first = apply_entries(payload, messages, intents)
    count_after_first = (payload["message_count"], payload["intent_count"], payload["pattern_count"])
    second_payload = copy.deepcopy(payload)
    second = apply_entries(second_payload, messages, intents)

    assert first is False  # Русский комментарий: текущий docs JSON уже содержит Stage 7.12 entries.
    assert second is False
    assert count_after_first == (
        second_payload["message_count"],
        second_payload["intent_count"],
        second_payload["pattern_count"],
    )


def test_local_router_finds_quality_and_ops_answers_without_openai():
    """Русский комментарий: router закрывает quality/ops вопросы локально без OpenAI."""

    router = LocalIntentRouter()
    catalog = ResponseCatalog.load()
    quality = router.classify("финансовый отчёт pdf Telegram quality")
    ops = router.classify("docker compose build ошибка зависимости")

    assert quality.intent != "unknown"
    assert ops.intent != "unknown"
    assert "openai" not in quality.text.lower() or "не" in quality.text.lower()
    assert "docker" in ops.text.lower()
    assert any(key.startswith("stage712_quality_") for key in catalog.messages)
    assert any(key.startswith("stage712_ops_") for key in catalog.messages)
