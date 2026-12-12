"""Русский комментарий: матрицы готовых сценариев ответа ASTRO AI.

Модуль содержит два слоя проверки: `AnswerMatrixService` прогоняет golden-cases
через фактический планировщик, а `AnswerScenarioMatrixService` сохраняет компактную
матрицу для старых вызовов. Основная матрица находится в scenario_matrix. Внешних
API здесь нет: все решения детерминированы и безопасны для offline-режима.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from app.services.content.response_catalog import DEFAULT_UNKNOWN_RESPONSE_KEY, get_catalog


@dataclass(frozen=True)
class AnswerScenario:
    """Русский комментарий: один готовый сценарий ответа для канала/intent/status."""

    scenario_id: str
    channel: str
    product_code: str
    intent_family: str
    order_status: str
    payment_status: str
    report_status: str
    ai_policy: str
    response_key: str
    text: str
    ui_actions: tuple[str, ...]
    human_required: bool = False
    audit_tags: tuple[str, ...] = ()
    openai_required: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализовать сценарий без ORM-объектов и секретов."""

        return {
            "scenario_id": self.scenario_id,
            "channel": self.channel,
            "product_code": self.product_code,
            "intent_family": self.intent_family,
            "order_status": self.order_status,
            "payment_status": self.payment_status,
            "report_status": self.report_status,
            "ai_policy": self.ai_policy,
            "response_key": self.response_key,
            "text": self.text,
            "ui_actions": list(self.ui_actions),
            "human_required": self.human_required,
            "audit_tags": list(self.audit_tags),
            "openai_required": self.openai_required,
        }


@dataclass(frozen=True)
class AnswerMatrixReport:
    """Русский комментарий: сводка большой сценарной матрицы для документации."""

    scenario_count: int
    product_count: int
    channel_count: int
    intent_family_count: int
    ai_policy_count: int
    passed: bool
    missing_axes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть JSON-ready отчёт о покрытии матрицы."""

        return {
            "scenario_count": self.scenario_count,
            "product_count": self.product_count,
            "channel_count": self.channel_count,
            "intent_family_count": self.intent_family_count,
            "ai_policy_count": self.ai_policy_count,
            "passed": self.passed,
            "missing_axes": list(self.missing_axes),
        }


class AnswerScenarioMatrixService:
    """Русский комментарий: локальная матрица сценариев ответа без OpenAI.

    Оркестратор использует `select_scenario`, чтобы добавить понятные UI-actions и
    audit-tags к результату анализа. Матрица не принимает критических платежных
    решений, а только подсказывает безопасный следующий шаг.
    """

    products = ("free_mini_report", "finance_report", "relationship_report", "child_report", "solar_year_report", "vip_all_reports")
    channels = ("telegram", "admin", "api")
    intent_families = ("payment", "report", "privacy", "ai", "astrology", "ops", "profile", "product", "unknown", "generic")
    ai_policies = ("offline_only", "hybrid_allowed")

    def __init__(self) -> None:
        """Русский комментарий: подключить каталог ответов для текстов сценариев."""

        self.catalog = get_catalog()

    def select_scenario(
        self,
        *,
        intent: str | None,
        channel: str = "telegram",
        product_code: str = "",
        order_status: str = "",
        payment_status: str = "",
        report_status: str = "",
        ai_allowed: bool = False,
    ) -> AnswerScenario:
        """Русский комментарий: выбрать безопасный сценарий по intent и статусам."""

        family = self._family_from_intent(intent)
        normalized_product = product_code if product_code in self.products else "generic"
        ai_policy = "hybrid_allowed" if ai_allowed else "offline_only"
        response_key = self._response_key_for_family(family, report_status=report_status, payment_status=payment_status)
        ui_actions = self._actions_for_family(family, payment_status=payment_status, report_status=report_status)
        human_required = family == "unknown" or payment_status in {"failed", "cancelled", "refunded"} or report_status in {"failed", "failed_quality_check", "pdf_failed"}
        scenario_id = "scenario_{channel}_{product}_{family}_{ai}".format(
            channel=self._slug(channel), product=self._slug(normalized_product), family=self._slug(family), ai=self._slug(ai_policy)
        )
        audit_tags = tuple(
            dict.fromkeys(
                [
                    f"matrix:{family}",
                    f"scenario:{scenario_id}",
                    f"ai_policy:{ai_policy}",
                    f"payment_status:{payment_status}" if payment_status else "payment_status:none",
                    f"report_status:{report_status}" if report_status else "report_status:none",
                    f"order_status:{order_status}" if order_status else "order_status:none",
                ]
            )
        )
        return AnswerScenario(
            scenario_id=scenario_id,
            channel=channel or "telegram",
            product_code=normalized_product,
            intent_family=family,
            order_status=order_status or "none",
            payment_status=payment_status or "none",
            report_status=report_status or "none",
            ai_policy=ai_policy,
            response_key=response_key,
            text=self.catalog.get(response_key),
            ui_actions=ui_actions,
            human_required=human_required,
            audit_tags=audit_tags,
            openai_required=False,
        )

    def build_matrix(self, *, limit: int | None = None) -> tuple[AnswerScenario, ...]:
        """Русский комментарий: построить репрезентативную матрицу сценариев для docs/CI."""

        scenarios: list[AnswerScenario] = []
        for channel in self.channels:
            for product in self.products:
                for family in self.intent_families:
                    for ai_allowed in (False, True):
                        scenarios.append(
                            self.select_scenario(
                                intent=family,
                                channel=channel,
                                product_code=product,
                                ai_allowed=ai_allowed,
                            )
                        )
                        if limit is not None and len(scenarios) >= limit:
                            return tuple(scenarios)
        return tuple(scenarios)

    def audit_matrix(self) -> AnswerMatrixReport:
        """Русский комментарий: проверить, что все оси матрицы непустые и представлены."""

        scenarios = self.build_matrix()
        missing_axes: list[str] = []
        if not self.products:
            missing_axes.append("products")
        if not self.channels:
            missing_axes.append("channels")
        if not self.intent_families:
            missing_axes.append("intent_families")
        if not self.ai_policies:
            missing_axes.append("ai_policies")
        if not scenarios:
            missing_axes.append("scenarios")
        return AnswerMatrixReport(
            scenario_count=len(scenarios),
            product_count=len(self.products),
            channel_count=len(self.channels),
            intent_family_count=len(self.intent_families),
            ai_policy_count=len(self.ai_policies),
            passed=not missing_axes,
            missing_axes=tuple(missing_axes),
        )

    @staticmethod
    def _family_from_intent(intent: str | None) -> str:
        """Русский комментарий: свести конкретный intent к семейству сценариев."""

        value = (intent or "").lower()
        if not value or value == "unknown":
            return "unknown"
        if any(marker in value for marker in ("payment", "refund", "receipt", "yookassa", "prodamus", "stars")):
            return "payment"
        if any(marker in value for marker in ("report", "pdf", "download", "resend")):
            return "report"
        if any(marker in value for marker in ("privacy", "delete", "data", "anonym")):
            return "privacy"
        if any(marker in value for marker in ("ai", "openai", "cache", "prompt", "quality")):
            return "ai"
        if any(marker in value for marker in ("astro", "zodiac", "planet", "house", "aspect", "ascendant")):
            return "astrology"
        if value == "ops" or any(
            marker in value for marker in (
                "docker", "alembic", "health", "webhook", "staging", "production", "backup", "restore"
            )
        ):
            return "ops"
        if any(marker in value for marker in ("profile", "birth", "city", "time", "date")):
            return "profile"
        if any(marker in value for marker in ("product", "price", "finance", "relationship", "child", "solar", "vip")):
            return "product"
        return "generic"

    @staticmethod
    def _response_key_for_family(family: str, *, report_status: str, payment_status: str) -> str:
        """Русский комментарий: подобрать существующий ключ ответа под семейство."""

        if family == "payment":
            return "faq_payment_pending"
        if family == "report":
            return "stage711_report_pdf_where"
        if family == "privacy":
            return "faq_ai_privacy"
        if family == "ai":
            return "faq_ai_privacy"
        if family == "unknown":
            return DEFAULT_UNKNOWN_RESPONSE_KEY
        if family == "ops":
            return "stage711_support_unknown_safe"
        if family == "astrology":
            return "astro_ascendant" if get_catalog().messages.get("astro_ascendant") else DEFAULT_UNKNOWN_RESPONSE_KEY
        return DEFAULT_UNKNOWN_RESPONSE_KEY

    @staticmethod
    def _actions_for_family(family: str, *, payment_status: str, report_status: str) -> tuple[str, ...]:
        """Русский комментарий: задать безопасные UI-actions для семейства intent."""

        if family == "payment":
            return ("open_my_orders", "contact_support")
        if family == "report":
            return ("open_my_reports", "resend_report")
        if family == "privacy":
            return ("show_privacy", "contact_support")
        if family == "unknown":
            return ("human_support", "show_main_menu")
        return ("show_main_menu",)

    @staticmethod
    def _slug(value: str) -> str:
        """Русский комментарий: безопасно нормализовать строку для scenario_id."""

        return "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in (value or "none").lower()).strip("_") or "none"


@dataclass(frozen=True)
class AnswerMatrixCase:
    """Русский комментарий: один golden-сценарий для проверки локального анализа."""

    code: str
    text: str
    expected_intent_part: str | None = None
    expected_actions: tuple[str, ...] = ()
    must_not_use_ai: bool = True
    expect_human_support: bool | None = None
    allow_external_ai: bool = False
    context: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AnswerMatrixCaseResult:
    """Русский комментарий: результат одного golden-сценария без секретов."""

    case: AnswerMatrixCase
    ok: bool
    failure_reasons: tuple[str, ...]
    plan: Any

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализовать результат для CLI и JSON-отчёта."""

        return {
            "case": {
                "code": self.case.code,
                "text": self.case.text,
                "expected_intent_part": self.case.expected_intent_part,
                "expected_actions": list(self.case.expected_actions),
                "must_not_use_ai": self.case.must_not_use_ai,
                "expect_human_support": self.case.expect_human_support,
                "allow_external_ai": self.case.allow_external_ai,
            },
            "ok": self.ok,
            "failure_reasons": list(self.failure_reasons),
            "plan": self.plan.to_dict(),
        }


@dataclass(frozen=True)
class AnswerMatrixSummary:
    """Русский комментарий: сводка golden-matrix проверки всего набора кейсов."""

    total: int
    passed: int
    failed: int
    results: tuple[AnswerMatrixCaseResult, ...]

    @property
    def ok(self) -> bool:
        """Русский комментарий: true, если все golden-сценарии прошли."""

        return self.failed == 0

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть JSON-ready структуру для scripts и docs."""

        return {
            "total": self.total,
            "passed": self.passed,
            "failed": self.failed,
            "ok": self.ok,
            "results": [item.to_dict() for item in self.results],
        }


class PlannerProtocol(Protocol):
    """Русский комментарий: минимальный контракт планировщика для тестов без Telegram."""

    async def plan_for_request(self, request: Any) -> Any:
        """Русский комментарий: построить сценарный план для одного запроса."""


DEFAULT_ANSWER_MATRIX_CASES: tuple[AnswerMatrixCase, ...] = (
    AnswerMatrixCase("payment_pending", "Оплатил, но отчёт не пришёл", "payment", ("open_my_orders", "contact_support")),
    AnswerMatrixCase("payment_duplicate", "Деньги списали два раза", "payment", ("open_my_orders", "contact_support")),
    AnswerMatrixCase("report_resend", "Пришли мой PDF ещё раз", "report", ("open_my_reports", "resend_report")),
    AnswerMatrixCase("privacy_delete", "Удалите мои персональные данные", "privacy", ("show_privacy", "contact_support")),
    AnswerMatrixCase("openai_cost", "Как минимизировать расходы OpenAI?", "ai", ("show_main_menu",)),
    AnswerMatrixCase("ai_disabled", "Система работает без ИИ?", "ai", ("show_main_menu",)),
    AnswerMatrixCase("yookassa_pending", "YooKassa ожидает оплаты pending", "payment", ("open_my_orders", "contact_support")),
    AnswerMatrixCase("prodamus_failed", "Prodamus завершился ошибкой failed", "payment", ("open_my_orders", "contact_support")),
    AnswerMatrixCase("telegram_stars_refund", "Telegram Stars возврат refunded", "payment", ("open_my_orders", "contact_support")),
    AnswerMatrixCase("docker_health", "health/db не отвечает после docker compose up", None, ("show_main_menu",)),
    AnswerMatrixCase("alembic_failure", "Alembic migrations ошибка подключения", None, ("show_main_menu",)),
    AnswerMatrixCase("pdf_storage", "PDF не создаётся в storage/reports", "report", ("open_my_reports", "resend_report")),
    AnswerMatrixCase("astro_ascendant", "Что такое асцендент?", None, ("show_main_menu",)),
    AnswerMatrixCase("zodiac_money", "Овен деньги", None, ("show_main_menu",)),
    AnswerMatrixCase("planet_house", "Марс в 5 доме квадрат", None, ("show_main_menu",)),
    AnswerMatrixCase("child_safety", "Детский отчёт навредит ребёнку?", None, ("show_main_menu",)),
    AnswerMatrixCase("backup_restore", "Как проверить backup restore?", None, ("show_main_menu",)),
    AnswerMatrixCase("staging_ready", "Когда можно ставить staging-ready?", None, ("show_main_menu",)),
    AnswerMatrixCase("webhook_403", "Webhook 403 invalid signature", None, ("show_main_menu",)),
    AnswerMatrixCase("unknown_safe", "абракадабра без смысла 12345", "unknown", ("human_support",), expect_human_support=True),
)


class AnswerMatrixService:
    """Русский комментарий: выполняет golden-matrix проверку offline/online анализа."""

    def __init__(self, planner: PlannerProtocol | None = None) -> None:
        """Русский комментарий: внедряем планировщик для тестов и CLI без сети."""

        self.planner = planner

    async def run(self, cases: tuple[AnswerMatrixCase, ...] = DEFAULT_ANSWER_MATRIX_CASES) -> AnswerMatrixSummary:
        """Русский комментарий: выполнить все golden-сценарии и вернуть сводку."""

        from app.services.analysis.answer_orchestrator import AnswerRequest
        from app.services.analysis.scenario_planner import ScenarioPlanner

        planner = self.planner or ScenarioPlanner()
        results: list[AnswerMatrixCaseResult] = []
        for case in cases:
            request = AnswerRequest(
                text=case.text,
                context={"conversation_stage": "answer_matrix", **case.context},
                allow_external_ai=case.allow_external_ai,
            )
            plan = await planner.plan_for_request(request)
            failures = self._failure_reasons(case, plan)
            results.append(AnswerMatrixCaseResult(case=case, ok=not failures, failure_reasons=tuple(failures), plan=plan))
        passed = sum(1 for item in results if item.ok)
        return AnswerMatrixSummary(total=len(results), passed=passed, failed=len(results) - passed, results=tuple(results))

    @staticmethod
    def _failure_reasons(case: AnswerMatrixCase, plan: Any) -> list[str]:
        """Русский комментарий: проверить один сценарий против ожидаемых инвариантов."""

        failures: list[str] = []
        payload = plan.to_dict()
        audit_text = " ".join(str(item) for item in payload.get("audit_tags", []))
        metadata_text = " ".join(str(value) for value in payload.get("safe_metadata", {}).values())
        next_code = str(payload.get("next_step", {}).get("code") or "")
        step_codes = {str(step.get("code")) for step in payload.get("steps", [])}
        if case.must_not_use_ai and plan.ai_used:
            failures.append("unexpected_ai_used")
        if not str(plan.primary_text or "").strip():
            failures.append("empty_answer_text")
        if case.expected_intent_part:
            expected = case.expected_intent_part
            if expected not in audit_text and expected not in metadata_text and expected not in next_code:
                failures.append(f"expected_intent_part_missing:{expected}")
        missing_actions = [action for action in case.expected_actions if action not in step_codes]
        if missing_actions:
            failures.append("missing_actions:" + ",".join(missing_actions))
        if case.expect_human_support is not None and plan.needs_human_support != case.expect_human_support:
            failures.append("human_support_mismatch")
        return failures
