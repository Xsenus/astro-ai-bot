"""Русский комментарий: тесты Stage 7.11 для сценарной матрицы и offline-evaluation."""

from __future__ import annotations

import json

import pytest

from app.services.analysis import AnswerRequest, AnswerScenarioMatrixService, AnswerOrchestrator
from app.services.analysis.scenario_matrix import CHANNELS, INTENT_FAMILIES, PRODUCT_CODES
from scripts.analysis_eval_suite import ensure_eval_file, run_eval
from scripts.build_answer_matrix import build_payload, render_markdown
from scripts.catalog_quality_audit import audit_catalog
from scripts.expand_response_catalog_stage711 import expand_payload


@pytest.mark.asyncio
async def test_answer_orchestrator_attaches_scenario_metadata_without_ai():
    """Русский комментарий: оркестратор должен добавлять scenario_id и не требовать OpenAI."""

    plan = await AnswerOrchestrator().build_plan(
        AnswerRequest(
            text="Оплатил, но отчёт не пришёл",
            channel="telegram",
            context={"product_code": "finance_report", "order_status": "paid", "payment_status": "succeeded"},
            allow_external_ai=False,
        )
    )

    assert plan.ai_used is False
    assert plan.safe_metadata["openai_required"] is False
    assert "answer_scenario_id" in plan.safe_metadata
    assert "open_my_orders" in plan.ui_actions or "open_payment_detail" in plan.ui_actions


def test_answer_scenario_matrix_audit_is_complete():
    """Русский комментарий: матрица должна покрывать продукты, каналы и семьи intent."""

    service = AnswerScenarioMatrixService()
    report = service.audit_matrix()

    assert report.passed is True
    assert report.product_count == len(PRODUCT_CODES)
    assert report.channel_count == len(CHANNELS)
    assert report.intent_family_count == len(INTENT_FAMILIES)
    assert report.scenario_count >= 190_000
    assert all(scenario.safe_metadata["openai_required"] is False for scenario in report.sample_scenarios)


def test_answer_scenario_selection_handles_unknowns_safely():
    """Русский комментарий: неизвестные статусы нормализуются в безопасный локальный сценарий."""

    scenario = AnswerScenarioMatrixService().select_scenario(
        intent="unknown",
        channel="weird-channel",
        product_code="bad-product",
        order_status="strange",
        payment_status="broken",
        report_status="lost",
        ai_allowed=True,
    )

    assert scenario.channel == "telegram"
    assert scenario.product_code == "free_mini_report"
    assert scenario.human_required is True
    assert scenario.ai_policy == "hybrid_allowed"
    assert "ai:allowed_but_not_required" in scenario.audit_tags


def test_answer_matrix_docs_payload_and_markdown_are_stable():
    """Русский комментарий: генератор matrix docs должен отдавать JSON и Markdown без секретов."""

    payload = build_payload(sample_limit=5)
    markdown = render_markdown(payload)

    assert payload["scenario_count"] >= 190_000
    assert len(payload["sample_scenarios"]) == 5
    assert "Матрица готовых сценариев" in markdown
    assert "api_key" not in json.dumps(payload, ensure_ascii=False).lower()


@pytest.mark.asyncio
async def test_analysis_eval_suite_all_cases_pass_without_openai():
    """Русский комментарий: offline evaluation должен проходить без OpenAI-вызовов."""

    cases = ensure_eval_file()
    results = await run_eval(cases)

    assert len(results) >= 20
    assert all(item["ok"] for item in results)
    assert all(item["plan"]["ai_used"] is False for item in results)


def test_stage711_catalog_expansion_is_idempotent_and_large():
    """Русский комментарий: расширитель каталога идемпотентен без копирования огромного JSON."""

    payload = {
        "schema_version": 1,
        "default_unknown_response_key": "unknown_command",
        "messages": [{"key": "unknown_command", "text": "Локальный fallback."}],
        "intents": [],
        "message_count": 1,
        "intent_count": 0,
        "pattern_count": 0,
    }
    once = expand_payload(json.loads(json.dumps(payload, ensure_ascii=False)))
    twice = expand_payload(json.loads(json.dumps(once, ensure_ascii=False)))

    assert once["message_count"] == twice["message_count"]
    assert once["intent_count"] == twice["intent_count"]
    assert once["message_count"] >= 2_500
    assert once["intent_count"] >= 2_500


def test_catalog_quality_audit_uses_stage711_thresholds():
    """Русский комментарий: quality audit подтверждает новую расширенную базу ответов."""

    result = audit_catalog(min_messages=14_000, min_intents=14_000)

    assert result.passed is True
    assert result.invalid_patterns == ()
    assert result.missing_response_keys == ()
