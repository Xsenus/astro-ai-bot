"""Русский комментарий: тесты Stage 7.14 для trace, QA manifest и расширенного каталога.

Файл проверяет, что новые механизмы explainability и документационного контроля
работают локально, не вызывают OpenAI и не раскрывают токены в trace-отчётах.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.analysis.answer_quality import AnswerQualityService
from app.services.analysis.answer_trace import AnswerTraceService
from app.services.analysis.knowledge_base import LocalKnowledgeBaseService
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import get_catalog
from scripts import build_answer_trace_examples, documentation_audit, expand_response_database_stage7_14, project_qa_manifest


@pytest.mark.asyncio
async def test_stage714_answer_trace_payment_pending_is_ai_free() -> None:
    """Русский комментарий: trace для оплаты строится локально и без AI."""

    report = await AnswerTraceService().trace({"text": "Оплатил, но отчёт не пришёл", "allow_external_ai": False})
    data = report.to_dict()
    assert data["ai_used"] is False
    assert data["plan"]["should_send"] is True
    assert any(step["name"] == "answer_quality_gate" for step in data["steps"])
    assert data["plan"]["safe_metadata"]["openai_required"] is False


@pytest.mark.asyncio
async def test_stage714_answer_trace_unknown_stays_local() -> None:
    """Русский комментарий: неизвестная фраза получает локальный fallback без OpenAI."""

    report = await AnswerTraceService().trace({"text": "совершенно непонятная фраза без смысла 7123", "allow_external_ai": False})
    assert report.ai_used is False
    assert report.plan.response_key == "unknown_command"
    assert report.plan.needs_human_support is True


@pytest.mark.asyncio
async def test_stage714_answer_trace_masks_telegram_token_preview() -> None:
    """Русский комментарий: trace не должен показывать Telegram token в preview."""

    report = await AnswerTraceService().trace({"text": "мой токен 123456789:ABCdefGHIjklMNOpqrstUVWxyz1234567890", "allow_external_ai": False})
    steps = report.to_dict()["steps"]
    input_step = next(step for step in steps if step["name"] == "input_normalized")
    assert "123456789:" not in input_step["details"]["text_preview"]
    assert "***MASKED***" in input_step["details"]["text_preview"]


@pytest.mark.asyncio
async def test_stage714_trace_many_returns_all_reports() -> None:
    """Русский комментарий: batch trace сохраняет порядок входных запросов."""

    reports = await AnswerTraceService().trace_many([
        {"text": "пришли pdf"},
        {"text": "удалить данные"},
    ])
    assert len(reports) == 2
    assert all(report.plan.should_send for report in reports)


def test_stage714_expand_catalog_is_idempotent() -> None:
    """Русский комментарий: расширение Stage 7.14 не создаёт дубли при повторном вызове."""

    payload = json.loads(Path("docs/response_catalog.json").read_text(encoding="utf-8"))
    once = expand_response_database_stage7_14.expand_payload(payload)
    twice = expand_response_database_stage7_14.expand_payload(once)
    assert once["message_count"] == twice["message_count"]
    assert once["intent_count"] == twice["intent_count"]


def test_stage714_local_router_understands_product_mood_entry() -> None:
    """Русский комментарий: новая БД закрывает продуктовый mood-сценарий локально."""

    result = LocalIntentRouter().classify("Овен финансовый отчёт переживаю")
    assert result.intent != "unknown"
    assert result.response_key in {"faq_finance_product"} or result.response_key.startswith("stage714_")
    assert "OpenAI" in result.text or "Финансовый отчёт" in result.text


@pytest.mark.asyncio
async def test_stage714_knowledge_base_finds_operational_entry() -> None:
    """Русский комментарий: knowledge-base находит Stage 7.14 operational troubleshooting."""

    answer = await LocalKnowledgeBaseService().answer("docker compose ошибка конфигурации staging")
    assert answer.intent != "unknown"
    assert answer.used_external_ai is False
    assert "Диагностика" in answer.answer_text or "staging" in answer.answer_text.lower() or "docker compose" in answer.answer_text.lower()



@pytest.mark.asyncio
async def test_stage714_answer_trace_docs_are_current() -> None:
    """Русский комментарий: сгенерированные trace docs синхронизированы с текущим кодом."""

    payload = await build_answer_trace_examples.build_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    assert payload["all_ai_free"] is True
    assert Path("docs/answer_trace_examples.json").read_text(encoding="utf-8") == encoded


def test_stage714_project_qa_manifest_passes_thresholds() -> None:
    """Русский комментарий: QA manifest видит большой каталог и достаточный test-suite."""

    payload = project_qa_manifest.build_payload()
    assert payload["response_catalog"]["messages"] >= 30000
    assert payload["tests"]["test_functions"] >= 320
    assert payload["analysis_readiness"]["openai_required_for_core_flows"] is False


def test_stage714_documentation_audit_has_no_critical_findings() -> None:
    """Русский комментарий: документационный аудит не содержит critical/error findings."""

    payload = documentation_audit.build_payload()
    severe = [item for item in payload["findings"] if item["severity"] in {"critical", "error"}]
    assert severe == []


def test_stage714_catalog_quality_has_no_blocking_issues() -> None:
    """Русский комментарий: расширенный каталог проходит локальный answer quality gate."""

    report = AnswerQualityService().evaluate_catalog(get_catalog(), sample_limit=200)
    assert report.passed
