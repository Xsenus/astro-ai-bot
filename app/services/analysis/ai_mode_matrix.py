"""Русский комментарий: offline матрица проверки режимов анализа с AI и без AI.

Матрица нужна, чтобы команда могла доказать: известные вопросы закрываются
локально, неизвестные вопросы не уходят в OpenAI автоматически, а внешний AI
появляется только при явной политике и разрешённых runtime-флагах.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.ai.decision import AIExecutionContext, AIExecutionDecisionService


@dataclass(frozen=True)
class AIModeMatrixCase:
    """Русский комментарий: один сценарий проверки AI/offline поведения."""

    case_id: str
    title: str
    product_code: str
    operation: str
    provider_name: str
    call_policy: str
    allow_live_ai_calls: bool
    expected_external_ai: bool
    expected_source: str
    cache_hit: bool = False
    existing_report_status: str | None = None
    quality_status: str | None = None
    manual_regenerate: bool = False


class AIModeMatrixService:
    """Русский комментарий: строит и проверяет матрицу AI-режимов без сетевых вызовов."""

    def __init__(self, decision_service: AIExecutionDecisionService | None = None) -> None:
        """Русский комментарий: внедрение decision service упрощает unit-тесты."""

        self.decision_service = decision_service or AIExecutionDecisionService()

    def default_cases(self) -> tuple[AIModeMatrixCase, ...]:
        """Русский комментарий: вернуть базовые сценарии, обязательные для CI/docs."""

        return (
            AIModeMatrixCase(
                case_id="offline_mock_finance",
                title="Mock provider: финансовый отчёт локально",
                product_code="finance_report",
                operation="generate",
                provider_name="mock",
                call_policy="hybrid",
                allow_live_ai_calls=False,
                expected_external_ai=False,
                expected_source="local_template",
            ),
            AIModeMatrixCase(
                case_id="live_disabled_vip",
                title="OpenAI выбран, но live-флаг выключен",
                product_code="vip_all_reports",
                operation="generate",
                provider_name="openai",
                call_policy="hybrid",
                allow_live_ai_calls=False,
                expected_external_ai=False,
                expected_source="local_template",
            ),
            AIModeMatrixCase(
                case_id="hybrid_non_allowlisted",
                title="Hybrid: обычный продукт не в allowlist",
                product_code="relationship_report",
                operation="generate",
                provider_name="openai",
                call_policy="hybrid",
                allow_live_ai_calls=True,
                expected_external_ai=False,
                expected_source="local_template",
            ),
            AIModeMatrixCase(
                case_id="hybrid_vip_allowlisted",
                title="Hybrid: VIP продукт может идти во внешний AI",
                product_code="vip_all_reports",
                operation="generate",
                provider_name="openai",
                call_policy="hybrid",
                allow_live_ai_calls=True,
                expected_external_ai=True,
                expected_source="external_provider",
            ),
            AIModeMatrixCase(
                case_id="cache_hit_zero_cost",
                title="Cache hit всегда без внешнего AI",
                product_code="vip_all_reports",
                operation="generate",
                provider_name="openai",
                call_policy="openai_only",
                allow_live_ai_calls=True,
                expected_external_ai=False,
                expected_source="application_cache",
                cache_hit=True,
            ),
            AIModeMatrixCase(
                case_id="ready_report_resend",
                title="Готовый отчёт отправляется повторно без AI",
                product_code="solar_year_report",
                operation="resend",
                provider_name="openai",
                call_policy="openai_only",
                allow_live_ai_calls=True,
                expected_external_ai=False,
                expected_source="existing_report",
                existing_report_status="ready",
            ),
            AIModeMatrixCase(
                case_id="pdf_failed_rerender_only",
                title="PDF failed пересобирает только PDF из текста",
                product_code="child_report",
                operation="pdf_rerender",
                provider_name="openai",
                call_policy="openai_only",
                allow_live_ai_calls=True,
                expected_external_ai=False,
                expected_source="pdf_rerender",
                existing_report_status="pdf_failed",
                quality_status="passed",
            ),
            AIModeMatrixCase(
                case_id="failed_quality_no_auto_retry",
                title="Failed quality check не запускает новый AI автоматически",
                product_code="finance_report",
                operation="generate",
                provider_name="openai",
                call_policy="openai_only",
                allow_live_ai_calls=True,
                expected_external_ai=False,
                expected_source="blocked",
                existing_report_status="failed_quality_check",
            ),
        )

    def evaluate_cases(self, cases: tuple[AIModeMatrixCase, ...] | None = None) -> list[dict[str, Any]]:
        """Русский комментарий: применить decision engine ко всем сценариям."""

        rows: list[dict[str, Any]] = []
        for case in cases or self.default_cases():
            decision = self.decision_service.decide(
                AIExecutionContext(
                    product_code=case.product_code,
                    operation=case.operation,
                    provider_name=case.provider_name,
                    call_policy=case.call_policy,
                    allow_live_ai_calls=case.allow_live_ai_calls,
                    external_product_codes=frozenset({"vip_all_reports"}),
                    cache_hit=case.cache_hit,
                    existing_report_status=case.existing_report_status,
                    quality_status=case.quality_status,
                    manual_regenerate=case.manual_regenerate,
                )
            )
            rows.append(
                {
                    "case_id": case.case_id,
                    "title": case.title,
                    "product_code": case.product_code,
                    "operation": case.operation,
                    "provider_name": case.provider_name,
                    "call_policy": case.call_policy,
                    "allow_live_ai_calls": case.allow_live_ai_calls,
                    "expected_external_ai": case.expected_external_ai,
                    "expected_source": case.expected_source,
                    "actual_external_ai": decision.should_call_external_ai,
                    "actual_source": decision.generation_source,
                    "passed": decision.should_call_external_ai == case.expected_external_ai and decision.generation_source == case.expected_source,
                    "decision": decision.to_dict(),
                }
            )
        return rows

    def assert_all_passed(self) -> list[dict[str, Any]]:
        """Русский комментарий: вернуть строки или бросить AssertionError при расхождении."""

        rows = self.evaluate_cases()
        failed = [row for row in rows if not row["passed"]]
        if failed:
            raise AssertionError(f"AI mode matrix failed: {failed}")
        return rows
