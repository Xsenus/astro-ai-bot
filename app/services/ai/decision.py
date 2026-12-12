"""Русский комментарий: локальный decision engine для выбора AI-режима.

Модуль собирает все правила «можно ли звать внешний OpenAI-compatible provider»
в одном месте. Это снижает риск случайного live-вызова: отчёты, админские
инструменты, тесты и документация могут проверить одно и то же решение без
сетевых запросов и без доступа к секретам.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from app.config import settings


ZERO_COST_REASONS: tuple[str, ...] = (
    "cache_hit",
    "existing_ready_report",
    "resend_or_status_check",
    "pdf_rerender_only",
    "template_policy",
    "provider_not_openai",
    "live_ai_disabled",
    "hybrid_product_not_allowlisted",
)


@dataclass(frozen=True)
class AIExecutionContext:
    """Русский комментарий: входные признаки для решения о внешнем AI-вызове."""

    product_code: str
    operation: str = "generate"
    provider_name: str = ""
    call_policy: str = ""
    allow_live_ai_calls: bool | None = None
    external_product_codes: frozenset[str] = field(default_factory=frozenset)
    cache_hit: bool = False
    existing_report_status: str | None = None
    quality_status: str | None = None
    prompt_ready: bool = True
    manual_regenerate: bool = False

    @classmethod
    def from_settings(
        cls,
        *,
        product_code: str,
        operation: str = "generate",
        cache_hit: bool = False,
        existing_report_status: str | None = None,
        quality_status: str | None = None,
        prompt_ready: bool = True,
        manual_regenerate: bool = False,
    ) -> "AIExecutionContext":
        """Русский комментарий: собрать контекст из runtime settings без секретов."""

        return cls(
            product_code=product_code,
            operation=operation,
            provider_name=settings.ai_provider,
            call_policy=settings.ai_call_policy,
            allow_live_ai_calls=settings.allow_live_ai_calls,
            external_product_codes=frozenset(settings.ai_external_product_code_set),
            cache_hit=cache_hit,
            existing_report_status=existing_report_status,
            quality_status=quality_status,
            prompt_ready=prompt_ready,
            manual_regenerate=manual_regenerate,
        )


@dataclass(frozen=True)
class AIExecutionDecision:
    """Русский комментарий: безопасное решение о том, использовать ли внешний AI."""

    should_call_external_ai: bool
    generation_source: str
    provider_kind: str
    reason_codes: tuple[str, ...]
    cost_risk: str
    recommended_action: str

    def to_dict(self) -> dict[str, object]:
        """Русский комментарий: вернуть JSON-ready metadata без секретов и prompt-текста."""

        return {
            "should_call_external_ai": self.should_call_external_ai,
            "generation_source": self.generation_source,
            "provider_kind": self.provider_kind,
            "reason_codes": list(self.reason_codes),
            "cost_risk": self.cost_risk,
            "recommended_action": self.recommended_action,
        }


class AIExecutionDecisionService:
    """Русский комментарий: применяет fail-closed правила AI-cost минимизации.

    Сервис не знает API-key и не вызывает сеть. Он только отвечает на вопрос:
    «нужно ли сейчас делать внешний запрос или безопаснее использовать кэш,
    существующий отчёт, PDF rerender либо локальный шаблон». Любое сомнение
    трактуется в пользу локального режима.
    """

    TERMINAL_LOCAL_OPERATIONS: tuple[str, ...] = ("resend", "status_check", "support_lookup", "preview")
    PDF_ONLY_OPERATIONS: tuple[str, ...] = ("pdf_rerender", "pdf_resend")
    BUSY_STATUSES: tuple[str, ...] = ("generating", "regenerating", "processing")

    def decide(self, context: AIExecutionContext) -> AIExecutionDecision:
        """Русский комментарий: вернуть итоговое решение с explainable reason codes."""

        reasons: list[str] = []
        product_code = (context.product_code or "").strip()
        operation = (context.operation or "generate").strip().lower()
        provider_name = (context.provider_name or settings.ai_provider or "mock").lower().strip()
        call_policy = (context.call_policy or settings.ai_call_policy or "hybrid").lower().strip()
        allow_live = settings.allow_live_ai_calls if context.allow_live_ai_calls is None else bool(context.allow_live_ai_calls)
        external_products = set(context.external_product_codes or settings.ai_external_product_code_set)
        report_status = (context.existing_report_status or "").lower().strip()
        quality_status = (context.quality_status or "").lower().strip()

        if context.cache_hit:
            return self._local("application_cache", "application_cache", ["cache_hit"], "reuse_cached_quality_checked_report")
        if report_status == "ready" and not context.manual_regenerate:
            return self._local("existing_report", "existing_report", ["existing_ready_report"], "send_existing_report_without_ai")
        if report_status in self.BUSY_STATUSES:
            return self._blocked(["report_generation_already_in_progress"], "wait_for_current_generation")
        if operation in self.TERMINAL_LOCAL_OPERATIONS:
            return self._local("existing_report", "local_status_flow", ["resend_or_status_check"], "answer_from_database_or_catalog")
        if operation in self.PDF_ONLY_OPERATIONS or (report_status == "pdf_failed" and quality_status == "passed"):
            return self._local("pdf_rerender", "pdf_rerender", ["pdf_rerender_only"], "rerender_pdf_from_saved_text")
        if report_status == "failed_quality_check" and not context.manual_regenerate:
            return self._blocked(["quality_failed_no_auto_retry"], "require_admin_regenerate_or_support_review")
        if not context.prompt_ready:
            return self._local("local_template", "local_template", ["prompt_not_ready"], "use_safe_local_template")
        if call_policy == "template_only":
            return self._local("local_template", "local_template", ["template_policy"], "use_safe_local_template")
        if provider_name != "openai":
            return self._local("local_template", "local_template", ["provider_not_openai"], "use_safe_local_template")
        if not allow_live:
            return self._local("local_template", "local_template", ["live_ai_disabled"], "use_safe_local_template")
        if call_policy == "hybrid" and product_code not in external_products:
            return self._local(
                "local_template",
                "local_template",
                ["hybrid_product_not_allowlisted"],
                "use_local_template_for_non_premium_product",
            )
        if call_policy not in {"hybrid", "openai_only"}:
            return self._blocked(["unknown_ai_call_policy"], "fix_ai_call_policy")

        reasons.append("external_ai_allowed_by_policy")
        if context.manual_regenerate:
            reasons.append("manual_regenerate")
        return AIExecutionDecision(
            should_call_external_ai=True,
            generation_source="external_provider",
            provider_kind="openai",
            reason_codes=tuple(reasons),
            cost_risk="bounded_external_request",
            recommended_action="call_openai_compatible_provider_once_then_quality_check",
        )

    def summarize_matrix(self, contexts: Iterable[AIExecutionContext]) -> list[dict[str, object]]:
        """Русский комментарий: построить компактную матрицу решений для docs/CI."""

        rows: list[dict[str, object]] = []
        for context in contexts:
            decision = self.decide(context)
            rows.append(
                {
                    "product_code": context.product_code,
                    "operation": context.operation,
                    "provider_name": context.provider_name or settings.ai_provider,
                    "call_policy": context.call_policy or settings.ai_call_policy,
                    "allow_live_ai_calls": settings.allow_live_ai_calls if context.allow_live_ai_calls is None else context.allow_live_ai_calls,
                    "cache_hit": context.cache_hit,
                    "existing_report_status": context.existing_report_status,
                    "quality_status": context.quality_status,
                    "manual_regenerate": context.manual_regenerate,
                    **decision.to_dict(),
                }
            )
        return rows

    @staticmethod
    def _local(provider_kind: str, generation_source: str, reason_codes: list[str], action: str) -> AIExecutionDecision:
        """Русский комментарий: собрать zero-cost локальное решение."""

        return AIExecutionDecision(
            should_call_external_ai=False,
            generation_source=generation_source,
            provider_kind=provider_kind,
            reason_codes=tuple(reason_codes),
            cost_risk="zero_external_cost" if any(code in ZERO_COST_REASONS for code in reason_codes) else "local_only",
            recommended_action=action,
        )

    @staticmethod
    def _blocked(reason_codes: list[str], action: str) -> AIExecutionDecision:
        """Русский комментарий: собрать fail-closed решение, где AI нельзя запускать."""

        return AIExecutionDecision(
            should_call_external_ai=False,
            generation_source="blocked",
            provider_kind="blocked",
            reason_codes=tuple(reason_codes),
            cost_risk="blocked",
            recommended_action=action,
        )
