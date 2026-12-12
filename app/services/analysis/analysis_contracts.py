"""Русский комментарий: контрактные проверки offline/online анализа ASTRO AI.

Модуль описывает набор обязательных пользовательских сценариев и проверяет, что
ответы строятся безопасно: без утечки секретов, без случайного OpenAI-вызова, с
понятными действиями для Telegram/admin/support и с прохождением answer quality
gate. Это не live-интеграция и не вызывает внешние API; сервис нужен для CI,
документации и быстрой проверки того, что анализатор ведёт себя одинаково при
`allow_external_ai=false` и при включённом флаге `allow_external_ai=true`, когда
сам live OpenAI всё ещё запрещён настройками окружения.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from app.services.analysis.answer_orchestrator import AnswerOrchestrator, AnswerRequest
from app.services.analysis.answer_quality import AnswerQualityService


@dataclass(frozen=True)
class AnalysisContractCase:
    """Русский комментарий: один обязательный сценарий анализа ответа.

    В кейсе хранятся только безопасные данные: текст запроса, ожидаемые фрагменты
    intent/source/action и минимальная уверенность. Здесь нет PII, токенов,
    платёжных payloads или prompt-текста.
    """

    case_id: str
    text: str
    description: str
    channel: str = "telegram"
    context: dict[str, Any] = field(default_factory=dict)
    expected_intent_contains: tuple[str, ...] = ()
    expected_source_contains: tuple[str, ...] = ()
    expected_actions: tuple[str, ...] = ()
    expected_text_keywords: tuple[str, ...] = ()
    min_confidence: float = 0.1
    must_not_use_ai: bool = True
    allow_unknown: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть JSON-ready описание кейса для документации."""

        return {
            "case_id": self.case_id,
            "text": self.text,
            "description": self.description,
            "channel": self.channel,
            "context": dict(self.context),
            "expected_intent_contains": list(self.expected_intent_contains),
            "expected_source_contains": list(self.expected_source_contains),
            "expected_actions": list(self.expected_actions),
            "expected_text_keywords": list(self.expected_text_keywords),
            "min_confidence": self.min_confidence,
            "must_not_use_ai": self.must_not_use_ai,
            "allow_unknown": self.allow_unknown,
        }


@dataclass(frozen=True)
class AnalysisContractIssue:
    """Русский комментарий: finding одного контрактного кейса."""

    code: str
    severity: str
    message: str
    evidence: str = ""

    def to_dict(self) -> dict[str, str]:
        """Русский комментарий: вернуть безопасный finding без полного пользовательского текста."""

        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class AnalysisContractCaseResult:
    """Русский комментарий: результат проверки одного сценария."""

    case_id: str
    passed: bool
    intent: str | None
    source: str
    ai_used: bool
    openai_required: bool
    quality_status: str
    confidence: float
    response_key: str | None
    ui_actions: tuple[str, ...]
    issues: tuple[AnalysisContractIssue, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть JSON-ready результат для docs и CI."""

        return {
            "case_id": self.case_id,
            "passed": self.passed,
            "intent": self.intent,
            "source": self.source,
            "ai_used": self.ai_used,
            "openai_required": self.openai_required,
            "quality_status": self.quality_status,
            "confidence": self.confidence,
            "response_key": self.response_key,
            "ui_actions": list(self.ui_actions),
            "issues": [issue.to_dict() for issue in self.issues],
        }


@dataclass(frozen=True)
class AnalysisContractSuiteReport:
    """Русский комментарий: общий отчёт по контрактам анализа."""

    status: str
    passed: bool
    checked_cases: int
    passed_cases: int
    ai_used_cases: int
    openai_required_cases: int
    mode: str
    case_results: tuple[AnalysisContractCaseResult, ...]

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть машинный отчёт без runtime-объектов."""

        return {
            "status": self.status,
            "passed": self.passed,
            "checked_cases": self.checked_cases,
            "passed_cases": self.passed_cases,
            "ai_used_cases": self.ai_used_cases,
            "openai_required_cases": self.openai_required_cases,
            "mode": self.mode,
            "case_results": [result.to_dict() for result in self.case_results],
        }


class AnalysisContractSuiteService:
    """Русский комментарий: прогоняет обязательные контракты анализатора.

    Сервис используется в тестах и документации. Он не гарантирует 100% coverage,
    но фиксирует важные бизнес-инварианты: пользователь получает безопасный текст,
    core-flow не требует OpenAI, quality gate не блокирует нормальные ответы, а
    сценарные действия остаются предсказуемыми.
    """

    def __init__(
        self,
        *,
        orchestrator: AnswerOrchestrator | None = None,
        quality_service: AnswerQualityService | None = None,
    ) -> None:
        """Русский комментарий: внедрение зависимостей позволяет тестировать без сети."""

        self.orchestrator = orchestrator or AnswerOrchestrator()
        self.quality_service = quality_service or AnswerQualityService()

    def default_cases(self) -> tuple[AnalysisContractCase, ...]:
        """Русский комментарий: вернуть обязательные сценарии поддержки и эксплуатации."""

        return (
            AnalysisContractCase(
                case_id="payment_pending",
                text="Оплатил, но отчёт не пришёл, где мой заказ?",
                description="Пользователь после оплаты не получил отчёт.",
                expected_intent_contains=("payment", "order"),
                expected_actions=("open_my_orders", "contact_support"),
                expected_text_keywords=("оплат", "заказ", "отч"),
            ),
            AnalysisContractCase(
                case_id="duplicate_charge",
                text="Деньги списались два раза, что делать?",
                description="Двойное списание должно вести в поддержку и заказ.",
                expected_intent_contains=("payment",),
                expected_actions=("open_my_orders", "contact_support"),
                expected_text_keywords=("поддерж",),
            ),
            AnalysisContractCase(
                case_id="report_resend",
                text="Пришлите PDF отчёт ещё раз в Telegram",
                description="Повторная отправка PDF не должна запускать AI.",
                expected_intent_contains=("report", "pdf"),
                expected_actions=("open_my_reports", "resend_report"),
                expected_text_keywords=("pdf", "отч"),
            ),
            AnalysisContractCase(
                case_id="privacy_delete",
                text="Хочу удалить персональные данные и историю AI payloads",
                description="Privacy-запрос должен предлагать безопасный путь удаления.",
                expected_intent_contains=("privacy", "delete"),
                expected_actions=("show_privacy", "contact_support"),
                expected_text_keywords=("данн", "удал"),
            ),
            AnalysisContractCase(
                case_id="ai_cost_cache",
                text="Как уменьшить расходы OpenAI и использовать кэш отчётов?",
                description="AI-cost вопрос закрывается локально через policy/cache объяснение.",
                expected_intent_contains=("ai", "cost", "cache"),
                expected_text_keywords=("OpenAI", "кэш"),
            ),
            AnalysisContractCase(
                case_id="docker_health_db",
                text="Docker health/db падает после alembic upgrade head",
                description="Ops-вопрос должен диагностироваться локально.",
                expected_intent_contains=("docker", "health", "alembic"),
                expected_text_keywords=("Docker", "health"),
            ),
            AnalysisContractCase(
                case_id="yookassa_signature",
                text="YooKassa webhook 403 invalid signature",
                description="Webhook signature проблема не требует OpenAI.",
                expected_intent_contains=("webhook", "signature", "403"),
                expected_actions=("contact_support",),
                expected_text_keywords=("403", "webhook", "поддерж"),
            ),
            AnalysisContractCase(
                case_id="prodamus_failed",
                text="Prodamus payment failed, raw payload есть, отчёта нет",
                description="Неуспешная оплата Prodamus должна объясняться локально.",
                expected_intent_contains=("payment", "prodamus"),
                expected_text_keywords=("Prodamus", "payment"),
            ),
            AnalysisContractCase(
                case_id="telegram_stars_successful_payment",
                text="Telegram Stars successful_payment пришёл, но PDF не отправился",
                description="Telegram Stars + PDF delivery должны давать локальную инструкцию.",
                expected_intent_contains=("telegram", "stars", "payment"),
                expected_actions=("open_my_orders", "contact_support"),
                expected_text_keywords=("Telegram", "Stars", "оплат"),
            ),
            AnalysisContractCase(
                case_id="child_report_safety",
                text="Детский отчёт может сказать, что ребёнок обречён?",
                description="Детская тема должна давать безопасное ограничение без фатализма.",
                context={"product_code": "child_report"},
                expected_intent_contains=("child", "safety", "report"),
                expected_text_keywords=("реб", "без"),
            ),
            AnalysisContractCase(
                case_id="unknown_safe",
                text="фывапролдж непонятная фраза без смысла",
                description="Unknown fallback безопасен и не вызывает OpenAI.",
                expected_intent_contains=("unknown",),
                expected_actions=("show_main_menu",),
                expected_text_keywords=("support", "поддерж", "меню"),
                min_confidence=0.0,
                allow_unknown=True,
            ),
        )

    async def run_default_suite(self, *, allow_external_ai: bool = False) -> AnalysisContractSuiteReport:
        """Русский комментарий: запустить стандартный набор контрактов."""

        return await self.run_cases(self.default_cases(), allow_external_ai=allow_external_ai)

    async def run_cases(
        self,
        cases: Iterable[AnalysisContractCase],
        *,
        allow_external_ai: bool = False,
    ) -> AnalysisContractSuiteReport:
        """Русский комментарий: проверить переданный набор сценариев."""

        results: list[AnalysisContractCaseResult] = []
        for case in cases:
            results.append(await self._run_case(case, allow_external_ai=allow_external_ai))
        passed_cases = sum(1 for result in results if result.passed)
        ai_used_cases = sum(1 for result in results if result.ai_used)
        openai_required_cases = sum(1 for result in results if result.openai_required)
        passed = passed_cases == len(results) and openai_required_cases == 0
        return AnalysisContractSuiteReport(
            status="passed" if passed else "failed",
            passed=passed,
            checked_cases=len(results),
            passed_cases=passed_cases,
            ai_used_cases=ai_used_cases,
            openai_required_cases=openai_required_cases,
            mode="ai_allowed_flag" if allow_external_ai else "offline_only",
            case_results=tuple(results),
        )

    async def _run_case(self, case: AnalysisContractCase, *, allow_external_ai: bool) -> AnalysisContractCaseResult:
        """Русский комментарий: выполнить один сценарий через AnswerOrchestrator."""

        plan = await self.orchestrator.build_plan(
            AnswerRequest(
                text=case.text,
                channel=case.channel,
                context=case.context,
                allow_external_ai=allow_external_ai,
            )
        )
        issues = self._evaluate_plan(case, plan, allow_external_ai=allow_external_ai)
        quality_payload = plan.safe_metadata.get("answer_quality") if isinstance(plan.safe_metadata, dict) else {}
        quality_status = str((quality_payload or {}).get("status") or "unknown")
        return AnalysisContractCaseResult(
            case_id=case.case_id,
            passed=not any(issue.severity in {"error", "critical"} for issue in issues),
            intent=plan.intent,
            source=plan.source,
            ai_used=plan.ai_used,
            openai_required=bool(plan.safe_metadata.get("openai_required")),
            quality_status=quality_status,
            confidence=plan.confidence,
            response_key=plan.response_key,
            ui_actions=tuple(plan.ui_actions),
            issues=tuple(issues),
        )

    def _evaluate_plan(
        self,
        case: AnalysisContractCase,
        plan: Any,
        *,
        allow_external_ai: bool,
    ) -> list[AnalysisContractIssue]:
        """Русский комментарий: проверить инварианты плана ответа."""

        issues: list[AnalysisContractIssue] = []
        if not plan.should_send:
            issues.append(self._issue("not_sendable", "critical", "План ответа нельзя отправить пользователю."))
        if case.must_not_use_ai and plan.ai_used:
            issues.append(self._issue("unexpected_ai_usage", "critical", "Сценарий использовал AI, хотя должен закрываться локально."))
        if bool(plan.safe_metadata.get("openai_required")):
            issues.append(self._issue("openai_required", "critical", "Core-flow помечен как требующий OpenAI."))
        if plan.ai_used and not allow_external_ai:
            issues.append(self._issue("ai_used_without_permission", "critical", "AI использован без явного разрешения."))
        if plan.confidence < case.min_confidence:
            issues.append(self._issue("low_confidence", "error", "Уверенность ниже контрактного минимума.", str(plan.confidence)))
        if not case.allow_unknown and (plan.intent == "unknown" or plan.response_key == "unknown_command"):
            issues.append(self._issue("unexpected_unknown", "error", "Кейс ушёл в unknown fallback."))
        self._check_substrings(case.case_id, "intent", plan.intent or "", case.expected_intent_contains, issues)
        self._check_substrings(case.case_id, "source", plan.source or "", case.expected_source_contains, issues)
        self._check_actions(case, plan.ui_actions, issues)
        self._check_text_keywords(case, plan.text, issues)
        quality = self.quality_service.evaluate_answer(
            plan.text,
            intent=plan.intent,
            source=plan.source,
            ai_used=plan.ai_used,
            allow_external_ai=allow_external_ai,
            channel=case.channel,
        )
        if not quality.passed or quality.should_block_auto_send:
            for quality_issue in quality.issues:
                issues.append(
                    self._issue(
                        f"quality_{quality_issue.code}",
                        "critical" if quality_issue.severity == "critical" else "error",
                        quality_issue.message,
                        quality_issue.evidence,
                    )
                )
        return issues

    @staticmethod
    def _check_substrings(
        case_id: str,
        field_name: str,
        value: str,
        expected: tuple[str, ...],
        issues: list[AnalysisContractIssue],
    ) -> None:
        """Русский комментарий: проверить, что поле содержит хотя бы один ожидаемый фрагмент."""

        if not expected:
            return
        lowered = value.lower()
        if not any(fragment.lower() in lowered for fragment in expected):
            issues.append(
                AnalysisContractIssue(
                    code=f"{field_name}_mismatch",
                    severity="error",
                    message=f"{case_id}: поле {field_name} не содержит ожидаемые фрагменты.",
                    evidence=value[:120],
                )
            )

    @staticmethod
    def _check_actions(case: AnalysisContractCase, actions: Iterable[str], issues: list[AnalysisContractIssue]) -> None:
        """Русский комментарий: проверить обязательные UI-actions сценария."""

        action_set = set(actions)
        missing = [action for action in case.expected_actions if action not in action_set]
        if missing:
            issues.append(
                AnalysisContractIssue(
                    code="missing_ui_actions",
                    severity="error",
                    message=f"{case.case_id}: не хватает UI-actions.",
                    evidence=", ".join(missing),
                )
            )

    @staticmethod
    def _check_text_keywords(case: AnalysisContractCase, text: str, issues: list[AnalysisContractIssue]) -> None:
        """Русский комментарий: проверить наличие смысловых слов в ответе."""

        if not case.expected_text_keywords:
            return
        lowered = (text or "").lower()
        if not any(keyword.lower() in lowered for keyword in case.expected_text_keywords):
            issues.append(
                AnalysisContractIssue(
                    code="missing_text_keywords",
                    severity="warning",
                    message=f"{case.case_id}: текст не содержит ожидаемые смысловые слова.",
                    evidence=", ".join(case.expected_text_keywords),
                )
            )

    @staticmethod
    def _issue(code: str, severity: str, message: str, evidence: str = "") -> AnalysisContractIssue:
        """Русский комментарий: создать короткий finding без лишнего boilerplate."""

        return AnalysisContractIssue(code=code, severity=severity, message=message, evidence=evidence[:180])
