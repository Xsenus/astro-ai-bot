"""Русский комментарий: тесты Stage 7.13 для устойчивости storage и readiness-анализа.

Файл проверяет новые защитные ветки без live Telegram, live payments и live
OpenAI. Основная цель — доказать, что локальный анализ, quality-gate и runtime
директории работают воспроизводимо даже в ограниченной sandbox/CI среде.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.main import PROJECT_ROOT, ensure_runtime_directory
from app.services.analysis.readiness import AnalysisReadinessCase, AnalysisReadinessService, default_readiness_cases
from app.services.content.response_catalog import ResponseCatalog
from scripts.analysis_readiness_report import build_markdown, build_payload
from scripts.expand_response_database_stage7_13 import expand_payload


@pytest.mark.asyncio
async def test_analysis_readiness_report_passes_without_openai():
    """Русский комментарий: readiness self-check закрывает базовые кейсы локально и без AI."""

    report = await AnalysisReadinessService().build_report()
    assert report.passed is True
    assert report.openai_required_for_core_flows is False
    assert report.offline_cases_passed == report.offline_cases_checked
    assert report.catalog_messages >= 17000
    assert report.catalog_intents >= 17000
    assert report.scenario_count >= 100000
    assert all(not item["ai_used"] for item in report.case_results)


@pytest.mark.asyncio
async def test_analysis_readiness_detects_offline_case_failure():
    """Русский комментарий: readiness service честно фиксирует несовпадение ожидаемого intent."""

    failing_case = AnalysisReadinessCase(
        name="forced_failure",
        text="Оплатил, но отчёт не пришёл",
        expected_any_intent_fragments=("definitely_missing_intent",),
    )
    report = await AnalysisReadinessService().build_report(cases=(failing_case,))
    assert report.passed is False
    assert report.offline_cases_passed == 0
    assert any(finding.code == "offline_case_failed" for finding in report.findings)


@pytest.mark.asyncio
async def test_analysis_readiness_cli_payload_and_markdown_are_safe():
    """Русский комментарий: CLI readiness payload/markdown не требуют сети и содержат ключевые счётчики."""

    payload = await build_payload()
    markdown = build_markdown(payload)
    assert payload["passed"] is True
    assert payload["openai_required_for_core_flows"] is False
    assert "OpenAI" in markdown
    assert "offline_cases" in markdown
    assert "sk-" not in markdown


def test_stage713_catalog_expansion_is_idempotent():
    """Русский комментарий: повторное расширение каталога Stage 7.13 не создаёт дубли."""

    catalog = ResponseCatalog.load(Path("docs/response_catalog.json"))
    first = expand_payload(catalog.export_payload())
    second = expand_payload(first)
    assert first["message_count"] == second["message_count"]
    assert first["intent_count"] == second["intent_count"]
    assert first["message_count"] >= 17000
    assert first["pattern_count"] >= 30000


def test_default_readiness_cases_cover_core_flows():
    """Русский комментарий: набор readiness-кейсов содержит оплату, отчёты, privacy, AI-cost и ops."""

    names = {case.name for case in default_readiness_cases()}
    assert {"payment_pending", "report_resend", "privacy_delete", "ai_cost", "docker_health", "unknown_safe"}.issubset(names)


def test_ensure_runtime_directory_falls_back_to_project_root(monkeypatch, tmp_path):
    """Русский комментарий: storage-директория создаётся даже при FileNotFoundError от относительного пути."""

    target = Path("storage/stage713_resilience")
    fallback = PROJECT_ROOT / target
    if fallback.exists():
        import shutil

        shutil.rmtree(fallback)
    calls: list[Path] = []
    original_mkdir = Path.mkdir

    def fake_mkdir(self: Path, *args, **kwargs):
        """Русский комментарий: имитирует сбой относительного mkdir и пропускает абсолютный fallback."""

        calls.append(self)
        if self == target:
            raise FileNotFoundError("simulated missing cwd")
        return original_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fake_mkdir)
    result = ensure_runtime_directory(target)
    assert result == fallback
    assert fallback.exists()
    assert target in calls
    assert fallback in calls
