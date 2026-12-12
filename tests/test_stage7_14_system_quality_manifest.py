"""Русский комментарий: Stage 7.14 тестирует quality manifest и расширенную базу ответов.

Проверки доказывают, что новый слой отчётности, локальный каталог и offline-first
анализ работают без live OpenAI, Telegram и платёжных API.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.analysis.base import AnalysisContext
from app.services.analysis.message_analyzer import MessageAnalysisService
from app.services.analysis.system_quality_manifest import SystemQualityManifestService
from app.services.content.response_catalog import ResponseCatalog
from scripts.build_system_quality_manifest import build_markdown, build_payload
from scripts.expand_response_database_stage7_14 import expand_payload


@pytest.mark.asyncio
async def test_system_quality_manifest_is_safe_and_conservative() -> None:
    """Русский комментарий: manifest показывает качество, но не ставит staging-ready без Docker."""

    manifest = await SystemQualityManifestService().build_manifest()
    payload = manifest.to_dict()

    assert payload["stage"] == "7.16"
    assert payload["catalog_messages"] >= 70000
    assert payload["catalog_intents"] >= 70000
    assert payload["analysis_readiness_passed"] is True
    assert payload["openai_required_for_core_flows"] is False
    assert payload["live_openai_enabled"] is False
    assert payload["live_telegram_enabled"] is False
    assert payload["live_payments_enabled"] is False
    assert payload["docker_validation_passed"] is False
    assert payload["staging_ready"] is False
    assert payload["production_ready"] is False
    assert any(gate["code"] == "manifest" for gate in payload["quality_gates"])
    assert any(trace["requirement"] == "максимальная локальная база ответов" for trace in payload["requirement_traces"])


@pytest.mark.asyncio
async def test_system_quality_manifest_docs_payload_and_markdown_are_consistent() -> None:
    """Русский комментарий: docs generator создаёт JSON/Markdown без секретов."""

    payload = await build_payload()
    markdown = build_markdown(payload)

    assert payload["catalog_messages"] >= 70000
    assert "System Quality Manifest" in markdown
    assert "staging_ready: `False`" in markdown
    assert "sk-" not in markdown
    assert "TOKEN_ENCRYPTION_KEY=" not in markdown


def test_stage714_catalog_expansion_is_idempotent_and_large() -> None:
    """Русский комментарий: повторное расширение Stage 7.14 не создаёт дубли."""

    catalog = ResponseCatalog.load(Path("docs/response_catalog.json"))
    first = expand_payload(catalog.export_payload())
    second = expand_payload(first)

    assert first["message_count"] == second["message_count"]
    assert first["intent_count"] == second["intent_count"]
    assert first["message_count"] >= 50000
    assert first["pattern_count"] >= 100000
    assert any(item["intent"].startswith("stage714_life_") for item in first["intents"])
    assert any(item["intent"].startswith("stage714_ops_") for item in first["intents"])
    assert any(item["intent"].startswith("stage714_astro_") for item in first["intents"])


@pytest.mark.asyncio
async def test_stage714_life_question_is_answered_locally_without_ai() -> None:
    """Русский комментарий: жизненный вопрос закрывается локальной базой, а не OpenAI."""

    result = await MessageAnalysisService().analyze_text(
        "Мне нужен финансовый отчёт про карьеру, ответь подробно",
        context=AnalysisContext(product_code="finance_report"),
        allow_external_ai=False,
    )

    assert result.ai_used is False
    assert result.intent != "unknown"
    assert result.source in {"local_response_catalog", "local_knowledge_base", "local_dynamic_answer_builder"}
    assert "OpenAI" not in result.answer_text or "не требует OpenAI" in result.answer_text or "локаль" in result.answer_text.lower()


@pytest.mark.asyncio
async def test_stage714_ops_question_is_answered_locally_without_ai() -> None:
    """Русский комментарий: операционный вопрос по Docker/healthcheck не уходит во внешний AI."""

    result = await MessageAnalysisService().analyze_text(
        "Docker Compose healthcheck падает, нужна проверка логов",
        allow_external_ai=False,
    )

    assert result.ai_used is False
    assert result.intent != "unknown"
    assert result.source in {"local_response_catalog", "local_knowledge_base"}
    assert "healthcheck" in result.answer_text or "Docker" in result.answer_text or "DATABASE_URL" in result.answer_text


def test_validate_local_requires_system_manifest_gate() -> None:
    """Русский комментарий: локальная валидация теперь проверяет Stage 7.14 manifest."""

    script = Path("scripts/validate_local.sh").read_text(encoding="utf-8")

    assert "build_system_quality_manifest.py --check" in script
    assert "--min-messages 70000" in script
    assert "answer_quality_audit.py --check" in script
