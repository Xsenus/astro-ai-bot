"""Русский комментарий: полная матрица готовых сценариев ответа ASTRO AI.

Модуль нужен для ситуации, когда пользователь пишет свободным текстом или когда
оператор/админ хочет понять, что именно система должна ответить на конкретном
этапе заказа. В отличие от генеративного AI, матрица полностью локальная: она
строит сценарии из фиксированных осей продукта, статуса заказа, статуса платежа,
статуса отчёта, канала доставки и политики AI. Это снижает количество вызовов
OpenAI и делает поддержку воспроизводимой.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from app.services.content.response_catalog import ResponseCatalog, get_catalog

PRODUCT_CODES: tuple[str, ...] = (
    "free_mini_report",
    "finance_report",
    "relationship_report",
    "child_report",
    "solar_year_report",
    "vip_all_reports",
)
ORDER_STATUSES: tuple[str, ...] = ("draft", "pending_payment", "paid", "generating", "completed", "failed", "cancelled")
PAYMENT_STATUSES: tuple[str, ...] = ("none", "pending", "succeeded", "failed", "cancelled", "refunded")
REPORT_STATUSES: tuple[str, ...] = ("none", "queued", "generating", "ready", "pdf_failed", "failed_quality_check", "failed")
CHANNELS: tuple[str, ...] = ("telegram", "admin", "support")
AI_POLICIES: tuple[str, ...] = ("offline_only", "hybrid_allowed", "ai_disabled")
INTENT_FAMILIES: tuple[str, ...] = (
    "onboarding",
    "birth_profile",
    "product_question",
    "payment_pending",
    "payment_duplicate",
    "refund",
    "report_resend",
    "report_not_ready",
    "privacy",
    "ai_cost",
    "staging_ops",
    "unknown",
)


@dataclass(frozen=True)
class AnswerScenario:
    """Русский комментарий: один готовый сценарий ответа без секретов и PII."""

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
    audit_tags: tuple[str, ...]
    human_required: bool = False
    safe_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализует сценарий для JSON-документации и тестов."""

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
            "audit_tags": list(self.audit_tags),
            "human_required": self.human_required,
            "safe_metadata": dict(self.safe_metadata),
        }


@dataclass(frozen=True)
class AnswerScenarioMatrixReport:
    """Русский комментарий: агрегированный отчёт по полноте сценарной матрицы."""

    scenario_count: int
    product_count: int
    channel_count: int
    intent_family_count: int
    ai_policy_count: int
    missing_required_axes: tuple[str, ...]
    sample_scenarios: tuple[AnswerScenario, ...]

    @property
    def passed(self) -> bool:
        """Русский комментарий: true, если обязательные оси сценариев присутствуют."""

        return not self.missing_required_axes and self.scenario_count > 0

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть JSON-ready отчёт без ORM и секретов."""

        return {
            "scenario_count": self.scenario_count,
            "product_count": self.product_count,
            "channel_count": self.channel_count,
            "intent_family_count": self.intent_family_count,
            "ai_policy_count": self.ai_policy_count,
            "missing_required_axes": list(self.missing_required_axes),
            "passed": self.passed,
            "sample_scenarios": [scenario.to_dict() for scenario in self.sample_scenarios],
        }


class AnswerScenarioMatrixService:
    """Русский комментарий: строит и выбирает локальные сценарии ответов.

    Сервис намеренно не вызывает OpenAI, Telegram или платежные API. Его задача —
    дать проверяемую матрицу: что отвечать при типовых сочетаниях статусов и как
    маршрутизировать пользователя дальше.
    """

    def __init__(self, catalog: ResponseCatalog | None = None) -> None:
        """Русский комментарий: подключает каталог ответов, чтобы брать готовые тексты."""

        self.catalog = catalog or get_catalog()

    def build_matrix(self, *, limit: int | None = None) -> tuple[AnswerScenario, ...]:
        """Русский комментарий: построить полную локальную матрицу сценариев."""

        scenarios: list[AnswerScenario] = []
        for scenario in self._iter_matrix():
            scenarios.append(scenario)
            if limit is not None and len(scenarios) >= limit:
                break
        return tuple(scenarios)

    def select_scenario(
        self,
        *,
        intent: str | None,
        channel: str = "telegram",
        product_code: str | None = None,
        order_status: str | None = None,
        payment_status: str | None = None,
        report_status: str | None = None,
        ai_allowed: bool = False,
    ) -> AnswerScenario:
        """Русский комментарий: выбрать наиболее подходящий сценарий без генеративного AI."""

        intent_family = self._intent_family(intent)
        product = product_code if product_code in PRODUCT_CODES else "free_mini_report"
        order = order_status if order_status in ORDER_STATUSES else "pending_payment"
        payment = payment_status if payment_status in PAYMENT_STATUSES else "none"
        report = report_status if report_status in REPORT_STATUSES else "none"
        normalized_channel = channel if channel in CHANNELS else "telegram"
        ai_policy = "hybrid_allowed" if ai_allowed else "offline_only"
        return self._make_scenario(normalized_channel, product, intent_family, order, payment, report, ai_policy)

    def audit_matrix(self) -> AnswerScenarioMatrixReport:
        """Русский комментарий: проверить наличие всех обязательных осей сценариев."""

        sample = self.build_matrix(limit=12)
        full_count = len(PRODUCT_CODES) * len(CHANNELS) * len(INTENT_FAMILIES) * len(ORDER_STATUSES) * len(PAYMENT_STATUSES) * len(REPORT_STATUSES) * len(AI_POLICIES)
        missing = tuple(
            axis
            for axis, values in {
                "products": PRODUCT_CODES,
                "channels": CHANNELS,
                "intent_families": INTENT_FAMILIES,
                "order_statuses": ORDER_STATUSES,
                "payment_statuses": PAYMENT_STATUSES,
                "report_statuses": REPORT_STATUSES,
                "ai_policies": AI_POLICIES,
            }.items()
            if not values
        )
        return AnswerScenarioMatrixReport(
            scenario_count=full_count,
            product_count=len(PRODUCT_CODES),
            channel_count=len(CHANNELS),
            intent_family_count=len(INTENT_FAMILIES),
            ai_policy_count=len(AI_POLICIES),
            missing_required_axes=missing,
            sample_scenarios=sample,
        )

    def _iter_matrix(self) -> Iterable[AnswerScenario]:
        """Русский комментарий: лениво перебирает все комбинации сценарной матрицы."""

        for channel in CHANNELS:
            for product in PRODUCT_CODES:
                for intent_family in INTENT_FAMILIES:
                    for order_status in ORDER_STATUSES:
                        for payment_status in PAYMENT_STATUSES:
                            for report_status in REPORT_STATUSES:
                                for ai_policy in AI_POLICIES:
                                    yield self._make_scenario(channel, product, intent_family, order_status, payment_status, report_status, ai_policy)

    def _make_scenario(
        self,
        channel: str,
        product_code: str,
        intent_family: str,
        order_status: str,
        payment_status: str,
        report_status: str,
        ai_policy: str,
    ) -> AnswerScenario:
        """Русский комментарий: создать один сценарий из осей и безопасных правил."""

        response_key = self._response_key(intent_family, product_code, order_status, payment_status, report_status)
        text = self.catalog.get(response_key)
        if response_key not in self.catalog.messages:
            text = self._fallback_text(intent_family, product_code, order_status, payment_status, report_status, ai_policy)
        actions = self._actions_for(intent_family, order_status, payment_status, report_status)
        scenario_id = "::".join((channel, product_code, intent_family, order_status, payment_status, report_status, ai_policy))
        human_required = intent_family in {"payment_duplicate", "refund", "privacy", "unknown"} or payment_status in {"failed", "refunded"} or report_status in {"failed_quality_check", "failed"}
        return AnswerScenario(
            scenario_id=scenario_id,
            channel=channel,
            product_code=product_code,
            intent_family=intent_family,
            order_status=order_status,
            payment_status=payment_status,
            report_status=report_status,
            ai_policy=ai_policy,
            response_key=response_key,
            text=text,
            ui_actions=actions,
            audit_tags=(
                f"channel:{channel}",
                f"product:{product_code}",
                f"intent_family:{intent_family}",
                f"ai_policy:{ai_policy}",
                "ai:not_used" if ai_policy != "hybrid_allowed" else "ai:allowed_but_not_required",
            ),
            human_required=human_required,
            safe_metadata={
                "order_status": order_status,
                "payment_status": payment_status,
                "report_status": report_status,
                "openai_required": False,
            },
        )

    @staticmethod
    def _intent_family(intent: str | None) -> str:
        """Русский комментарий: свести конкретный intent к устойчивой семье сценариев."""

        value = (intent or "unknown").lower()
        if "refund" in value or "возврат" in value:
            return "refund"
        if any(marker in value for marker in ("payment", "оплат", "платеж", "платёж", "yookassa", "prodamus", "telegram_stars", "telegram stars", "stars")):
            # Русский комментарий: provider-specific intents должны попадать в
            # payment-сценарий даже если содержат английский статус вроде failed.
            if "duplicate" in value or "double" in value or "два" in value:
                return "payment_duplicate"
            return "payment_pending"
        if "report" in value or "pdf" in value or "отчет" in value or "отчёт" in value:
            return "report_resend"
        if "privacy" in value or "delete" in value or "аноним" in value:
            return "privacy"
        if "ai" in value or "openai" in value or "cost" in value:
            return "ai_cost"
        if "birth" in value or "profile" in value or "рожден" in value:
            return "birth_profile"
        if "staging" in value or "docker" in value or "deploy" in value:
            return "staging_ops"
        if "product" in value or "finance" in value or "relationship" in value or "solar" in value:
            return "product_question"
        if "start" in value or "onboarding" in value:
            return "onboarding"
        return value if value in INTENT_FAMILIES else "unknown"

    @staticmethod
    def _response_key(intent_family: str, product_code: str, order_status: str, payment_status: str, report_status: str) -> str:
        """Русский комментарий: подобрать ключ каталога от частного к общему."""

        if intent_family == "payment_pending":
            return "faq_payment_pending"
        if intent_family == "payment_duplicate":
            return "faq_payment_duplicate"
        if intent_family == "report_resend":
            return "faq_report_resend"
        if intent_family == "privacy":
            return "faq_privacy_delete"
        if intent_family == "ai_cost":
            return "faq_ai_cost_minimization"
        if intent_family == "staging_ops":
            return "ops_staging_ready"
        if intent_family == "birth_profile":
            return "faq_birth_profile"
        if intent_family == "refund":
            return "faq_refund"
        if report_status == "failed_quality_check":
            return "scenario_report_failed_quality_check"
        if report_status == "pdf_failed":
            return "scenario_report_pdf_failed"
        if payment_status == "failed":
            return "scenario_payment_failed"
        if product_code:
            return f"product_{product_code}"
        return "unknown_command"

    @staticmethod
    def _fallback_text(intent_family: str, product_code: str, order_status: str, payment_status: str, report_status: str, ai_policy: str) -> str:
        """Русский комментарий: локальный fallback, если точного ключа нет в JSON-каталоге."""

        return (
            f"Локальный сценарий: тема {intent_family}, продукт {product_code}, "
            f"заказ {order_status}, платёж {payment_status}, отчёт {report_status}. "
            "Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: "
            f"политика AI = {ai_policy}."
        )

    @staticmethod
    def _actions_for(intent_family: str, order_status: str, payment_status: str, report_status: str) -> tuple[str, ...]:
        """Русский комментарий: выбрать действия UI без изменения состояния системы."""

        actions: list[str] = []
        if intent_family in {"payment_pending", "payment_duplicate", "refund"} or payment_status in {"pending", "failed", "refunded"}:
            actions.extend(["open_my_orders", "open_payment_detail", "contact_support"])
        if intent_family in {"report_resend", "report_not_ready"} or report_status in {"ready", "pdf_failed", "failed_quality_check", "failed"}:
            actions.extend(["open_my_reports", "open_report_detail"])
            if report_status == "ready":
                actions.append("resend_report")
        if intent_family == "privacy":
            actions.extend(["show_privacy", "contact_support"])
        if not actions:
            actions.append("show_main_menu")
        return tuple(dict.fromkeys(actions))
