"""Русский комментарий: self-check готовности offline/online анализа ASTRO AI.

Модуль не вызывает OpenAI, Telegram или платёжные API. Он собирает безопасный
отчёт о том, что локальная база ответов, сценарная матрица, quality gate и
answer-orchestrator способны отвечать на ключевые пользовательские вопросы без
сетевых вызовов. Если когда-либо включается live AI, этот сервис всё равно
проверяет, что локальный слой остаётся первым и что AI не нужен для базовых
сценариев поддержки.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from app.config import settings
from app.services.analysis.answer_orchestrator import AnswerOrchestrator, AnswerRequest
from app.services.analysis.answer_quality import AnswerQualityService
from app.services.analysis.scenario_matrix import AnswerScenarioMatrixService
from app.services.content.response_catalog import ResponseCatalog, get_catalog


@dataclass(frozen=True)
class AnalysisReadinessCase:
    """Русский комментарий: один контрольный пример для offline-answer проверки."""

    name: str
    text: str
    expected_any_intent_fragments: tuple[str, ...] = ()
    context: dict[str, Any] = field(default_factory=dict)
    channel: str = "telegram"

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализует кейс без персональных данных."""

        return {
            "name": self.name,
            "text": self.text,
            "expected_any_intent_fragments": list(self.expected_any_intent_fragments),
            "context": dict(self.context),
            "channel": self.channel,
        }


@dataclass(frozen=True)
class AnalysisReadinessFinding:
    """Русский комментарий: одна проблема готовности анализа или локального каталога."""

    code: str
    severity: str
    message: str
    evidence: str = ""

    def to_dict(self) -> dict[str, str]:
        """Русский комментарий: вернуть finding в JSON-ready формате."""

        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class AnalysisReadinessReport:
    """Русский комментарий: итог self-check анализа для docs, CI и админской диагностики."""

    status: str
    passed: bool
    catalog_messages: int
    catalog_intents: int
    catalog_patterns: int
    scenario_count: int
    offline_cases_checked: int
    offline_cases_passed: int
    ai_runtime_enabled: bool
    openai_required_for_core_flows: bool
    findings: tuple[AnalysisReadinessFinding, ...]
    case_results: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализует отчёт без секретов и PII."""

        return {
            "status": self.status,
            "passed": self.passed,
            "catalog_messages": self.catalog_messages,
            "catalog_intents": self.catalog_intents,
            "catalog_patterns": self.catalog_patterns,
            "scenario_count": self.scenario_count,
            "offline_cases_checked": self.offline_cases_checked,
            "offline_cases_passed": self.offline_cases_passed,
            "ai_runtime_enabled": self.ai_runtime_enabled,
            "openai_required_for_core_flows": self.openai_required_for_core_flows,
            "findings": [finding.to_dict() for finding in self.findings],
            "case_results": list(self.case_results),
        }


class AnalysisReadinessService:
    """Русский комментарий: проверяет, что анализатор готов работать с AI и без AI.

    Главная цель — не заменить pytest, а дать короткий operational health report:
    достаточно ли локальных ответов, проходят ли они safety-audit, покрывают ли
    базовые сценарии оплаты/отчётов/privacy/AI-cost и не требуется ли OpenAI для
    стандартного пользовательского flow.
    """

    def __init__(
        self,
        *,
        catalog: ResponseCatalog | None = None,
        orchestrator: AnswerOrchestrator | None = None,
        quality_service: AnswerQualityService | None = None,
        matrix_service: AnswerScenarioMatrixService | None = None,
    ) -> None:
        """Русский комментарий: внедряет зависимости для быстрых unit-тестов без сети."""

        self.catalog = catalog or get_catalog()
        self.orchestrator = orchestrator or AnswerOrchestrator()
        self.quality_service = quality_service or AnswerQualityService()
        self.matrix_service = matrix_service or AnswerScenarioMatrixService()

    async def build_report(self, cases: Iterable[AnalysisReadinessCase] | None = None) -> AnalysisReadinessReport:
        """Русский комментарий: выполнить полный локальный self-check анализа."""

        findings: list[AnalysisReadinessFinding] = []
        payload = self.catalog.export_payload()
        self._check_catalog_counts(payload, findings)
        quality = self.quality_service.evaluate_catalog(self.catalog)
        if not quality.passed:
            findings.append(
                AnalysisReadinessFinding(
                    "answer_quality_failed",
                    "error",
                    "Каталог ответов не прошёл AnswerQualityService.",
                    f"issues={len(quality.issues)} score={quality.score}",
                )
            )
        scenario_count = self.matrix_service.audit_matrix().scenario_count
        if scenario_count < 100_000:
            findings.append(
                AnalysisReadinessFinding(
                    "scenario_matrix_too_small",
                    "warning",
                    "Сценарная матрица стала меньше ожидаемого MVP-порога.",
                    str(scenario_count),
                )
            )
        case_results = await self._run_cases(tuple(cases or default_readiness_cases()), findings)
        offline_passed = sum(1 for item in case_results if item["passed"])
        ai_runtime_enabled = bool(settings.allow_live_ai_calls and settings.ai_provider == "openai")
        openai_required = any(bool(item.get("ai_used")) or bool(item.get("openai_required")) for item in case_results)
        if openai_required:
            findings.append(
                AnalysisReadinessFinding(
                    "openai_required_for_core_flow",
                    "critical",
                    "Базовый offline/self-check сценарий потребовал OpenAI, что нарушает offline-first контракт.",
                )
            )
        if offline_passed != len(case_results):
            findings.append(
                AnalysisReadinessFinding(
                    "offline_cases_failed",
                    "error",
                    "Не все базовые пользовательские формулировки закрываются локально.",
                    f"passed={offline_passed}/{len(case_results)}",
                )
            )
        passed = not any(finding.severity in {"error", "critical"} for finding in findings)
        return AnalysisReadinessReport(
            status="passed" if passed else "failed",
            passed=passed,
            catalog_messages=int(payload["message_count"]),
            catalog_intents=int(payload["intent_count"]),
            catalog_patterns=int(payload["pattern_count"]),
            scenario_count=scenario_count,
            offline_cases_checked=len(case_results),
            offline_cases_passed=offline_passed,
            ai_runtime_enabled=ai_runtime_enabled,
            openai_required_for_core_flows=openai_required,
            findings=tuple(findings),
            case_results=tuple(case_results),
        )

    def _check_catalog_counts(self, payload: dict[str, Any], findings: list[AnalysisReadinessFinding]) -> None:
        """Русский комментарий: проверяет минимальный размер локального каталога ответов."""

        if int(payload.get("message_count") or 0) < 20_000:
            findings.append(AnalysisReadinessFinding("catalog_messages_low", "error", "Слишком мало prepared messages для Stage 7.13.", str(payload.get("message_count"))))
        if int(payload.get("intent_count") or 0) < 20_000:
            findings.append(AnalysisReadinessFinding("catalog_intents_low", "error", "Слишком мало intent rules для Stage 7.13.", str(payload.get("intent_count"))))
        if int(payload.get("pattern_count") or 0) < 40_000:
            findings.append(AnalysisReadinessFinding("catalog_patterns_low", "warning", "Regex pattern-count ниже ожидаемого Stage 7.13 порога 40k.", str(payload.get("pattern_count"))))

    async def _run_cases(
        self,
        cases: tuple[AnalysisReadinessCase, ...],
        findings: list[AnalysisReadinessFinding],
    ) -> list[dict[str, Any]]:
        """Русский комментарий: прогоняет контрольные фразы через AnswerOrchestrator без AI."""

        results: list[dict[str, Any]] = []
        for case in cases:
            plan = await self.orchestrator.build_plan(
                AnswerRequest(
                    text=case.text,
                    context=case.context,
                    channel=case.channel,
                    allow_external_ai=False,
                )
            )
            intent = plan.intent or ""
            matches_intent = not case.expected_any_intent_fragments or any(fragment in intent for fragment in case.expected_any_intent_fragments)
            passed = bool(plan.should_send and not plan.ai_used and matches_intent and plan.safe_metadata.get("openai_required") is False)
            if not passed:
                findings.append(
                    AnalysisReadinessFinding(
                        "offline_case_failed",
                        "error",
                        f"Offline case `{case.name}` не прошёл проверку.",
                        f"intent={intent} source={plan.source} ai_used={plan.ai_used}",
                    )
                )
            results.append(
                {
                    "name": case.name,
                    "passed": passed,
                    "intent": intent,
                    "source": plan.source,
                    "ai_used": plan.ai_used,
                    "response_key": plan.response_key,
                    "openai_required": bool(plan.safe_metadata.get("openai_required")),
                    "quality_status": (plan.safe_metadata.get("answer_quality") or {}).get("status"),
                    "ui_actions": list(plan.ui_actions),
                }
            )
        return results


def default_readiness_cases() -> tuple[AnalysisReadinessCase, ...]:
    """Русский комментарий: базовые фразы, которые система обязана закрывать без OpenAI."""

    return (
        AnalysisReadinessCase("payment_pending", "Я оплатил, но отчёт не пришёл", ("payment",), {"product_code": "finance_report"}),
        AnalysisReadinessCase("payment_duplicate", "Списали два раза, что делать?", ("payment", "duplicate"), {"product_code": "relationship_report"}),
        AnalysisReadinessCase("report_resend", "Пришли PDF ещё раз", ("report", "pdf"), {"report_status": "ready"}),
        AnalysisReadinessCase("privacy_delete", "Удалите мои данные", ("privacy", "delete", "data")),
        AnalysisReadinessCase("ai_cost", "Как вы экономите OpenAI и кэш?", ("ai", "cache", "cost")),
        AnalysisReadinessCase("astro_ascendant", "Что такое асцендент?", ("ascendant", "astro")),
        AnalysisReadinessCase("docker_health", "Почему docker health db падает?", ("docker", "health", "db")),
        AnalysisReadinessCase("unknown_safe", "Совсем непонятный вопрос 12345", ("unknown",)),
    )
