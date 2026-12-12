"""Русский комментарий: тесты Stage 7.15 для AI toggle, API docs и полноты базы ответов."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.analysis.ai_toggle_comparison import AIToggleComparisonService
from app.services.analysis.response_database_completeness import ResponseDatabaseCompletenessService
from scripts import build_api_reference, build_response_database_completeness
from scripts.expand_response_database_stage7_15 import expand_payload


@pytest.mark.asyncio
async def test_ai_toggle_comparison_answers_core_cases_without_openai() -> None:
    """Русский комментарий: проверяет, что базовые кейсы закрываются без OpenAI."""

    results = await AIToggleComparisonService().compare_default_cases()
    assert len(results) >= 8
    assert all(result.passed for result in results)
    assert all(not result.offline_ai_used for result in results)
    assert all(not result.offline_openai_required for result in results)
    assert {result.case_id for result in results} >= {"payment_pending", "report_resend", "ai_cost", "unknown_safe"}


def test_response_database_completeness_has_required_topics() -> None:
    """Русский комментарий: проверяет полноту локальной базы по ключевым темам."""

    report = ResponseDatabaseCompletenessService().evaluate()
    assert report.passed
    assert report.message_count >= 50000
    assert report.intent_count >= 50000
    topics = {topic.topic: topic for topic in report.topic_results}
    assert topics["products"].passed
    assert topics["zodiac_signs"].passed
    assert topics["payments"].passed
    assert topics["ops_staging"].passed


def test_response_database_completeness_docs_payload_matches_service() -> None:
    """Русский комментарий: проверяет JSON payload completeness-документации."""

    payload = build_response_database_completeness.build_payload()
    assert payload["passed"] is True
    assert payload["covered_topics"] == payload["topic_count"]
    assert Path("docs/RESPONSE_DATABASE_COMPLETENESS.md").exists()
    assert Path("docs/response_database_completeness.json").exists()


def test_api_reference_static_parser_finds_admin_and_api_routes() -> None:
    """Русский комментарий: проверяет статический API справочник без импорта FastAPI app."""

    payload = build_api_reference.build_payload()
    assert payload["route_count"] >= 80
    paths = {route["path"] for route in payload["routes"]}
    functions = {route["function"] for route in payload["routes"]}
    assert "/" in paths
    assert any("mock" in path for path in paths)
    assert any("webhook" in path for path in paths)
    assert "admin_dashboard" in functions or "dashboard" in functions


def test_stage7_15_expansion_is_idempotent() -> None:
    """Русский комментарий: повторное расширение Stage 7.15 не создаёт дубли."""

    payload = json.loads(Path("docs/response_catalog.json").read_text(encoding="utf-8"))
    once = expand_payload(json.loads(json.dumps(payload, ensure_ascii=False)))
    twice = expand_payload(json.loads(json.dumps(once, ensure_ascii=False)))
    assert once["message_count"] == twice["message_count"]
    assert once["intent_count"] == twice["intent_count"]
    assert once["pattern_count"] == twice["pattern_count"]


def test_stage7_15_docs_exist_and_reference_new_quality_gates() -> None:
    """Русский комментарий: проверяет наличие новых документов Stage 7.15."""

    docs = [
        Path("docs/AI_TOGGLE_COMPARISON.md"),
        Path("docs/ai_toggle_comparison.json"),
        Path("docs/RESPONSE_DATABASE_COMPLETENESS.md"),
        Path("docs/response_database_completeness.json"),
        Path("docs/API_REFERENCE.md"),
        Path("docs/api_reference.json"),
        Path("docs/STAGE7_15_VALIDATION_REPORT.md"),
    ]
    for path in docs:
        assert path.exists(), path
        assert path.stat().st_size > 80, path
    validate_script = Path("scripts/validate_local.sh").read_text(encoding="utf-8")
    assert "build_ai_toggle_comparison.py --check" in validate_script
    assert "build_response_database_completeness.py --check" in validate_script
    assert "build_api_reference.py --check" in validate_script
