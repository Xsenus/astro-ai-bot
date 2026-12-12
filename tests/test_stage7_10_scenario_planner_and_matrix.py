"""Русский комментарий: тесты Stage 7.10 для сценарного планировщика и smoke-matrix."""

from __future__ import annotations

import asyncio
import json
import gc

import pytest

from app.services.analysis import AnswerRequest, ScenarioPlanner
from app.services.analysis.scenario_planner import ScenarioPlan, ScenarioStep
from app.services.analysis.domain_analyzer import DomainAnalysisInput, DomainAnalysisService

_SMOKE_MATRIX_CACHE = None


def _cached_smoke_matrix():
    """Русский комментарий: переиспользует дорогой smoke-matrix payload внутри файла тестов."""

    global _SMOKE_MATRIX_CACHE
    if _SMOKE_MATRIX_CACHE is None:
        from scripts.analysis_smoke_matrix import DEFAULT_CASES, run_matrix

        _SMOKE_MATRIX_CACHE = asyncio.run(run_matrix(DEFAULT_CASES[:2]))
    return _SMOKE_MATRIX_CACHE


@pytest.fixture(autouse=True)
def _stage713_cleanup_large_analysis_caches():
    """Русский комментарий: очищает крупные локальные индексы после теста, чтобы sandbox не убивал процесс."""

    yield
    from app.services.analysis.cache_control import clear_analysis_runtime_caches
    from app.services.content.response_catalog import get_catalog

    clear_analysis_runtime_caches()
    get_catalog.cache_clear()
    gc.collect()


@pytest.mark.asyncio
async def test_scenario_planner_builds_local_payment_plan_without_ai():
    """Русский комментарий: платёжный вопрос должен закрываться локально и предлагать заказ/поддержку."""

    plan = await ScenarioPlanner().plan_for_request(AnswerRequest(text="Оплатил, но отчёт не пришёл", allow_external_ai=False))

    assert plan.ai_used is False
    assert plan.status in {"ready_to_send", "needs_support"}
    assert any(step.code in {"open_my_orders", "contact_support", "open_payment_detail"} for step in plan.steps)
    assert "ai:not_used" in plan.audit_tags


@pytest.mark.asyncio
async def test_scenario_planner_unknown_text_is_safe_and_escalates():
    """Русский комментарий: бессмысленный текст не должен случайно совпадать с коротким астрологическим словом."""

    plan = await ScenarioPlanner().plan_for_request(AnswerRequest(text="абракадабра без смысла 12345", allow_external_ai=False))

    assert plan.ai_used is False
    assert plan.needs_human_support is True
    assert plan.next_step.code == "human_support"
    assert any(tag == "intent:unknown" for tag in plan.audit_tags)


@pytest.mark.asyncio
async def test_scenario_planner_domain_payment_mismatch_step():
    """Русский комментарий: доменный payment mismatch превращается в remediation-step для админки."""

    report = await DomainAnalysisService().analyze(
        DomainAnalysisInput(
            entity_type="payment",
            payload={
                "status": "succeeded",
                "provider": "mock",
                "amount": "100.00",
                "expected_amount": "990.00",
                "currency": "RUB",
                "expected_currency": "RUB",
            },
        )
    )
    plan = ScenarioPlanner().plan_from_domain_report(report)

    assert plan.needs_human_support is True
    assert plan.next_step.priority <= 10
    assert any("mismatch" in step.code or "invariant" in step.code for step in plan.steps)


def test_analysis_smoke_matrix_check_passes():
    """Русский комментарий: smoke-matrix подтверждает offline-first ответы без subprocess-hang риска."""

    payload = _cached_smoke_matrix()

    assert all(item["ok"] for item in payload)
    assert all(item["ai_used"] is False for item in payload)


def test_analysis_smoke_matrix_json_contains_cases():
    """Русский комментарий: результат smoke-matrix остаётся JSON-сериализуемым для CI."""

    payload = _cached_smoke_matrix()
    encoded = json.dumps(payload, ensure_ascii=False)
    decoded = json.loads(encoded)

    assert len(decoded) == 2
    assert all(item["ok"] for item in decoded)
    assert all(item["ai_used"] is False for item in decoded)


def test_scenario_plan_to_dict_is_json_ready():
    """Русский комментарий: plan.to_dict не должен возвращать ORM-объекты или несериализуемые поля."""

    plan = ScenarioPlan(
        status="ready_to_send",
        primary_text="PDF готов и может быть отправлен повторно.",
        source="unit_test",
        ai_used=False,
        steps=(
            ScenarioStep(
                code="resend_report",
                title="Повторно отправить PDF",
                instruction="Используй существующий PDF без нового AI-запроса.",
                priority=10,
            ),
        ),
        audit_tags=("ai:not_used",),
    )
    encoded = json.dumps(plan.to_dict(), ensure_ascii=False)

    assert "PDF" in encoded or "pdf" in encoded.lower()
    assert "api_key" not in encoded.lower()
