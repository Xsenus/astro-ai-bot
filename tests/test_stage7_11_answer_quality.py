"""Русский комментарий: тесты Stage 7.11 для расширенной базы ответов и golden-matrix."""

from __future__ import annotations

import asyncio
import json
import gc
from pathlib import Path

import pytest

from app.services.analysis.answer_matrix import AnswerMatrixService, DEFAULT_ANSWER_MATRIX_CASES
from app.services.analysis.scenario_matrix import AnswerScenarioMatrixService
from app.services.content.local_intent import LocalIntentRouter
from scripts.expand_response_database_stage7_11 import apply_expansion, build_stage711_entries


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _stage713_cleanup_large_analysis_caches():
    """Русский комментарий: очищает крупные локальные индексы после теста, чтобы sandbox не убивал процесс."""

    yield
    from app.services.analysis.cache_control import clear_analysis_runtime_caches
    from app.services.content.response_catalog import get_catalog

    clear_analysis_runtime_caches()
    get_catalog.cache_clear()
    gc.collect()


def test_stage711_catalog_has_large_local_answer_database() -> None:
    """Русский комментарий: каталог содержит расширенную локальную БД ответов без OpenAI."""

    payload = json.loads((ROOT / "docs/response_catalog.json").read_text(encoding="utf-8"))
    assert payload["message_count"] >= 12000
    assert payload["intent_count"] >= 12000
    assert payload["pattern_count"] >= 22000


def test_stage711_expansion_builder_is_large_and_deterministic() -> None:
    """Русский комментарий: генератор Stage 7.11 создаёт тысячи стабильных записей."""

    first_messages, first_intents = build_stage711_entries()
    second_messages, second_intents = build_stage711_entries()
    assert len(first_messages) >= 2500
    assert len(first_intents) >= 2500
    assert first_messages == second_messages
    assert first_intents == second_intents


def test_stage711_expansion_is_idempotent_on_existing_catalog(tmp_path: Path) -> None:
    """Русский комментарий: повторное расширение JSON не создаёт дублей ключей."""

    target = tmp_path / "response_catalog.json"
    payload = {
        "schema_version": 1,
        "default_unknown_response_key": "unknown_command",
        "messages": [
            {"key": "unknown_command", "text": "Локальный fallback."},
            {"key": "faq_report_resend", "text": "Повторная отправка PDF."},
            {"key": "stage711_payment_provider_state_prodamus_failed", "text": "Prodamus failed."},
        ],
        "intents": [],
        "message_count": 3,
        "intent_count": 0,
        "pattern_count": 0,
    }
    target.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    first = apply_expansion(target)
    second = apply_expansion(target)
    saved = json.loads(target.read_text(encoding="utf-8"))
    keys = [item["key"] for item in saved["messages"]]
    intents = [item["intent"] for item in saved["intents"]]
    assert first["message_count"] == second["message_count"]
    assert first["intent_count"] == second["intent_count"]
    assert len(keys) == len(set(keys))
    assert len(intents) == len(set(intents))


def test_stage711_priority_provider_patterns_win_before_generic_rules() -> None:
    """Русский комментарий: узкие provider/PDF правила не перебиваются общими ops-интентами."""

    router = LocalIntentRouter()
    prodamus = router.classify("Prodamus завершился ошибкой failed")
    pdf = router.classify("PDF не создаётся в storage/reports")
    assert "prodamus" in prodamus.intent
    assert "failed" in prodamus.intent or "failed" in prodamus.response_key
    assert "prodamus" in prodamus.response_key
    assert "pdf" in pdf.intent or "report" in pdf.intent
    assert pdf.response_key in {"faq_report_resend", "stage715_priority_pdf_storage_report"}


@pytest.mark.asyncio
async def test_stage711_answer_matrix_default_cases_pass_without_ai() -> None:
    """Русский комментарий: golden-matrix подтверждает локальные ответы без OpenAI."""

    summary = await AnswerMatrixService().run(DEFAULT_ANSWER_MATRIX_CASES)
    assert summary.ok
    assert summary.total >= 20
    assert all(not result.plan.ai_used for result in summary.results)


def test_stage711_scenario_matrix_routes_provider_intents_to_payment() -> None:
    """Русский комментарий: сценарная матрица относит Prodamus/YooKassa/Stars к платежам."""

    service = AnswerScenarioMatrixService()
    for intent in ("stage711_priority_prodamus_failed", "stage711_yookassa_pending", "telegram_stars_refund"):
        scenario = service.select_scenario(intent=intent, channel="telegram", payment_status="failed")
        assert scenario.intent_family in {"payment_pending", "refund"}
        assert "open_my_orders" in scenario.ui_actions
        assert "contact_support" in scenario.ui_actions


def test_stage711_quality_gate_functions_pass_without_subprocess_hang() -> None:
    """Русский комментарий: quality gates проверяются напрямую, без риска зависших дочерних процессов."""

    from scripts.analysis_eval_suite import ensure_eval_file, run_eval
    from scripts.build_answer_matrix import build_payload
    from scripts.catalog_quality_audit import audit_catalog

    summary = asyncio.run(AnswerMatrixService().run(DEFAULT_ANSWER_MATRIX_CASES))
    eval_results = asyncio.run(run_eval(ensure_eval_file()))
    matrix_payload = build_payload(sample_limit=4)
    catalog_result = audit_catalog(min_messages=12000, min_intents=12000)

    assert summary.ok
    assert all(item["ok"] for item in eval_results)
    assert matrix_payload["passed"] is True
    assert catalog_result.passed is True
