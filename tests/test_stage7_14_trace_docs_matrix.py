"""Русский комментарий: тесты трассировки анализа, матрицы покрытия и документации.

Файл закрепляет Stage 7.14 quality continuation: пользовательские сообщения
объясняются локально без OpenAI, документация синхронизирована, а каждый app-модуль
имеет test evidence в отдельной матрице.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.analysis import AnalysisContext
from app.services.analysis.analysis_trace import AnalysisTraceService
from scripts.analysis_trace_demo import build_payload as build_trace_examples_payload
from scripts.build_test_coverage_matrix import build_matrix
from scripts.documentation_completeness_audit import build_audit
from scripts.project_qa_manifest import build_payload as build_project_qa_payload


@pytest.mark.asyncio
async def test_analysis_trace_service_explains_payment_without_openai() -> None:
    """Русский комментарий: трассировка payment pending не требует внешнего AI."""

    report = await AnalysisTraceService().trace_message(
        "Я оплатил, но отчёт не пришёл",
        context=AnalysisContext(bot_id=1, user_id=10, product_code="finance_report"),
        allow_external_ai=False,
    )

    assert report.ai_used is False
    assert report.openai_required is False
    assert report.should_send is True
    assert report.intent not in {None, "unknown"}
    assert {step.name for step in report.steps} >= {
        "input_normalization",
        "local_intent_router",
        "local_knowledge_base",
        "external_ai_guard",
        "answer_orchestrator",
        "answer_quality_gate",
    }
    assert report.to_dict()["safe_metadata"]["step_count"] == len(report.steps)


@pytest.mark.asyncio
async def test_analysis_trace_demo_payload_is_ai_free() -> None:
    """Русский комментарий: generated trace examples остаются offline-only."""

    payload = await build_trace_examples_payload()

    assert payload["case_count"] == 5
    assert payload["ai_used_count"] == 0
    assert payload["openai_required_count"] == 0
    assert all(trace["should_send"] for trace in payload["traces"])


def test_test_coverage_matrix_has_no_unmapped_app_modules() -> None:
    """Русский комментарий: матрица evidence не оставляет app-модули без проверки."""

    matrix = build_matrix()
    summary = matrix["summary"]

    assert summary["source_module_count"] >= 150
    assert summary["test_file_count"] >= 40
    assert summary["unmapped_count"] == 0
    assert summary["direct_count"] + summary["domain_count"] + summary["global_quality_gate_count"] == summary["source_module_count"]


def test_documentation_completeness_audit_has_no_errors_or_warnings() -> None:
    """Русский комментарий: документационный audit проходит без gaps."""

    audit = build_audit()
    summary = audit["summary"]

    assert summary["markdown_count"] >= 45
    assert summary["json_count"] >= 10
    assert summary["error_count"] == 0
    assert summary["warning_count"] == 0


def test_project_qa_manifest_declares_quality_artifacts_present() -> None:
    """Русский комментарий: QA manifest подтверждает наличие локальных quality artifacts."""

    payload = build_project_qa_payload()

    assert payload["passed"] is True
    assert payload["response_catalog"]["messages"] >= 38000
    assert payload["response_catalog"]["intents"] >= 38000
    assert payload["status"]["docker_validation_passed"] is False
    assert payload["status"]["staging_ready"] is False
    assert payload["status"]["production_ready"] is False


def test_generated_stage714_docs_are_present_and_synced() -> None:
    """Русский комментарий: ключевые generated docs Stage 7.14 присутствуют в архиве."""

    required_paths = [
        "docs/TEST_COVERAGE_MATRIX.md",
        "docs/test_coverage_matrix.json",
        "docs/ANALYSIS_TRACE_EXAMPLES.md",
        "docs/analysis_trace_examples.json",
        "docs/DOCUMENTATION_COMPLETENESS_AUDIT.md",
        "docs/documentation_completeness_audit.json",
        "docs/PROJECT_QA_MANIFEST.md",
        "docs/project_qa_manifest.json",
    ]
    for path in required_paths:
        assert Path(path).exists(), path
    trace_payload = json.loads(Path("docs/analysis_trace_examples.json").read_text(encoding="utf-8"))
    assert trace_payload["ai_used_count"] == 0
