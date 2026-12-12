"""Русский комментарий: тесты Stage 7.16 для контрактов анализа и локальной БД ответов."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.analysis.analysis_contracts import AnalysisContractSuiteService
from app.services.analysis.answer_orchestrator import AnswerOrchestrator, AnswerRequest
from scripts import analysis_contract_suite
from scripts.expand_response_database_stage7_16 import expand_payload


@pytest.mark.asyncio
async def test_analysis_contract_suite_passes_offline_without_openai() -> None:
    """Русский комментарий: базовые сценарии поддержки проходят без OpenAI."""

    report = await AnalysisContractSuiteService().run_default_suite(allow_external_ai=False)
    assert report.passed
    assert report.checked_cases >= 10
    assert report.ai_used_cases == 0
    assert report.openai_required_cases == 0
    assert {case.case_id for case in report.case_results} >= {"payment_pending", "report_resend", "unknown_safe"}


@pytest.mark.asyncio
async def test_analysis_contract_suite_ai_allowed_flag_still_local_when_live_disabled() -> None:
    """Русский комментарий: флаг allow_external_ai не включает сеть без env-разрешения."""

    report = await AnalysisContractSuiteService().run_default_suite(allow_external_ai=True)
    assert report.passed
    assert report.ai_used_cases == 0
    assert report.openai_required_cases == 0


@pytest.mark.asyncio
async def test_analysis_contract_docs_payload_matches_service() -> None:
    """Русский комментарий: JSON/Markdown contract-suite синхронизированы с сервисом."""

    payload = await analysis_contract_suite.build_payload()
    assert payload["passed"] is True
    assert payload["core_openai_required"] is False
    assert payload["offline"]["passed_cases"] == payload["offline"]["checked_cases"]
    assert Path("docs/ANALYSIS_CONTRACT_SUITE.md").exists()
    assert Path("docs/analysis_contract_suite.json").exists()


@pytest.mark.asyncio
async def test_orchestrator_adds_helpful_actions_for_order_and_webhook_text() -> None:
    """Русский комментарий: broad knowledge intents всё равно получают полезные кнопки."""

    orchestrator = AnswerOrchestrator()
    order_plan = await orchestrator.build_plan(AnswerRequest(text="Оплатил, но отчёт не пришёл"))
    assert "open_my_orders" in order_plan.ui_actions
    assert order_plan.ai_used is False

    webhook_plan = await orchestrator.build_plan(AnswerRequest(text="YooKassa webhook 403 invalid signature"))
    assert "contact_support" in webhook_plan.ui_actions
    assert webhook_plan.safe_metadata["answer_quality"]["passed"] is True


def test_stage7_16_response_database_expansion_is_idempotent() -> None:
    """Русский комментарий: повторное расширение Stage 7.16 не создаёт дубли."""

    payload = json.loads(Path("docs/response_catalog.json").read_text(encoding="utf-8"))
    once = expand_payload(json.loads(json.dumps(payload, ensure_ascii=False)))
    twice = expand_payload(json.loads(json.dumps(once, ensure_ascii=False)))
    assert once["message_count"] == twice["message_count"]
    assert once["intent_count"] == twice["intent_count"]
    assert once["pattern_count"] == twice["pattern_count"]
    assert once["message_count"] >= 70000
    assert once["intent_count"] >= 70000


def test_stage7_16_validation_script_contains_new_quality_gates() -> None:
    """Русский комментарий: локальный validation запускает новые Stage 7.16 проверки."""

    script = Path("scripts/validate_local.sh").read_text(encoding="utf-8")
    assert "analysis_contract_suite.py --check" in script
    assert "--min-messages 70000 --min-intents 70000" in script
