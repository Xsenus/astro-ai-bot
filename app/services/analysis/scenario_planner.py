"""Русский комментарий: сценарный планировщик ответов ASTRO AI.

Этот модуль превращает результат анализа в понятный следующий шаг: что показать
пользователю, какие безопасные кнопки предложить, когда подключать оператора и
когда не трогать внешний AI. Планировщик не вызывает сеть, Telegram, OpenAI или
платёжные API; он только формирует offline-first план работы с обращением.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.analysis.answer_orchestrator import AnswerDeliveryPlan, AnswerOrchestrator, AnswerRequest
from app.services.analysis.domain_analyzer import DomainAnalysisReport, DomainSignal


@dataclass(frozen=True)
class ScenarioStep:
    """Русский комментарий: один следующий шаг для UI, Telegram или оператора."""

    code: str
    title: str
    instruction: str
    priority: int = 50
    channel: str = "telegram"
    requires_human: bool = False
    safe_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть шаг в JSON-ready формате без секретов."""

        return {
            "code": self.code,
            "title": self.title,
            "instruction": self.instruction,
            "priority": self.priority,
            "channel": self.channel,
            "requires_human": self.requires_human,
            "safe_metadata": dict(self.safe_metadata),
        }


@dataclass(frozen=True)
class ScenarioPlan:
    """Русский комментарий: полный план обработки одного обращения."""

    status: str
    primary_text: str
    source: str
    ai_used: bool
    steps: tuple[ScenarioStep, ...]
    audit_tags: tuple[str, ...]
    safe_metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def next_step(self) -> ScenarioStep:
        """Русский комментарий: главный шаг с минимальным priority."""

        return sorted(self.steps, key=lambda step: step.priority)[0]

    @property
    def needs_human_support(self) -> bool:
        """Русский комментарий: true, если хотя бы один шаг требует оператора."""

        return any(step.requires_human for step in self.steps)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализовать план для API, smoke scripts и тестов."""

        return {
            "status": self.status,
            "primary_text": self.primary_text,
            "source": self.source,
            "ai_used": self.ai_used,
            "next_step": self.next_step.to_dict(),
            "needs_human_support": self.needs_human_support,
            "steps": [step.to_dict() for step in self.steps],
            "audit_tags": list(self.audit_tags),
            "safe_metadata": dict(self.safe_metadata),
        }


class ScenarioPlanner:
    """Русский комментарий: строит операционный сценарий после анализа обращения.

    Сервис закрывает разрыв между «мы поняли intent» и «что делать дальше». Он
    полезен для Telegram handlers, admin-support интерфейса и будущих API: все
    получают одинаковую логику escalation, retry, resend, privacy и payment steps.
    """

    def __init__(self, orchestrator: AnswerOrchestrator | None = None) -> None:
        """Русский комментарий: внедрение оркестратора позволяет тестировать без сети."""

        self.orchestrator = orchestrator or AnswerOrchestrator()

    async def plan_for_request(self, request: AnswerRequest | dict[str, Any]) -> ScenarioPlan:
        """Русский комментарий: выполнить анализ и сразу построить сценарный план."""

        delivery_plan = await self.orchestrator.build_plan(request)
        return self.plan_from_delivery(delivery_plan)

    def plan_from_delivery(self, delivery_plan: AnswerDeliveryPlan) -> ScenarioPlan:
        """Русский комментарий: построить сценарий из готового плана ответа."""

        steps = self._steps_from_delivery(delivery_plan)
        status = "needs_support" if any(step.requires_human for step in steps) else "ready_to_send"
        if not delivery_plan.should_send:
            status = "blocked"
        return ScenarioPlan(
            status=status,
            primary_text=delivery_plan.text,
            source=delivery_plan.source,
            ai_used=delivery_plan.ai_used,
            steps=tuple(sorted(steps, key=lambda step: step.priority)),
            audit_tags=delivery_plan.audit_tags,
            safe_metadata=delivery_plan.safe_metadata,
        )

    def plan_from_domain_report(self, report: DomainAnalysisReport, *, channel: str = "admin") -> ScenarioPlan:
        """Русский комментарий: построить сценарий исправления по доменному отчёту."""

        steps = [self._step_for_signal(signal, channel=channel) for signal in report.signals]
        if not steps:
            steps = [
                ScenarioStep(
                    code="no_action_required",
                    title="Действия не требуются",
                    instruction="Локальный анализ не нашёл ошибок; можно продолжать стандартный flow.",
                    priority=80,
                    channel=channel,
                )
            ]
        status = "needs_support" if any(step.requires_human for step in steps) else report.status
        return ScenarioPlan(
            status=status,
            primary_text=report.summary,
            source=report.source,
            ai_used=report.ai_used,
            steps=tuple(sorted(steps, key=lambda step: step.priority)),
            audit_tags=(f"domain:{report.entity_type}", f"status:{report.status}", "ai:used" if report.ai_used else "ai:not_used"),
            safe_metadata=report.safe_metadata,
        )

    def _steps_from_delivery(self, plan: AnswerDeliveryPlan) -> list[ScenarioStep]:
        """Русский комментарий: перевести UI-actions и intent в конкретные шаги."""

        steps: list[ScenarioStep] = []
        for action in plan.ui_actions:
            steps.append(self._step_for_action(action, channel=plan.channel, intent=plan.intent))
        if plan.needs_human_support:
            steps.append(
                ScenarioStep(
                    code="human_support",
                    title="Передать оператору",
                    instruction="Покажите пользователю контакт поддержки и сохраните audit-tags обращения.",
                    priority=10,
                    channel=plan.channel,
                    requires_human=True,
                    safe_metadata={"intent": plan.intent or "unknown"},
                )
            )
        if not steps:
            steps.append(self._step_for_action("show_main_menu", channel=plan.channel, intent=plan.intent))
        return list({step.code: step for step in sorted(steps, key=lambda item: item.priority)}.values())

    @staticmethod
    def _step_for_action(action: str, *, channel: str, intent: str | None) -> ScenarioStep:
        """Русский комментарий: локальная таблица action -> понятный следующий шаг."""

        mapping = {
            "open_my_orders": ScenarioStep(
                code="open_my_orders",
                title="Открыть заказы",
                instruction="Предложите пользователю раздел заказов и проверьте последний order status.",
                priority=30,
                channel=channel,
            ),
            "open_payment_detail": ScenarioStep(
                code="open_payment_detail",
                title="Проверить платёж",
                instruction="Откройте детали платежа, сверку amount/currency/bot_id и webhook status.",
                priority=20,
                channel=channel,
            ),
            "open_my_reports": ScenarioStep(
                code="open_my_reports",
                title="Открыть отчёты",
                instruction="Предложите /my_reports и проверьте наличие ready PDF без новой AI-генерации.",
                priority=30,
                channel=channel,
            ),
            "resend_report": ScenarioStep(
                code="resend_report",
                title="Повторно отправить PDF",
                instruction="Переотправьте существующий PDF; не запускайте повторный OpenAI-запрос.",
                priority=25,
                channel=channel,
            ),
            "open_report_detail": ScenarioStep(
                code="open_report_detail",
                title="Проверить отчёт",
                instruction="Откройте карточку отчёта, quality status, PDF path и историю AI generation.",
                priority=20,
                channel=channel,
            ),
            "show_privacy": ScenarioStep(
                code="show_privacy",
                title="Показать приватность",
                instruction="Дайте краткий privacy-ответ и предложите подтверждённый запрос на удаление данных.",
                priority=25,
                channel=channel,
            ),
            "contact_support": ScenarioStep(
                code="contact_support",
                title="Связаться с поддержкой",
                instruction="Покажите поддержку; не просите карту, токены, webhook secrets или API keys.",
                priority=15,
                channel=channel,
                requires_human=True,
                safe_metadata={"intent": intent or "unknown"},
            ),
            "show_main_menu": ScenarioStep(
                code="show_main_menu",
                title="Показать главное меню",
                instruction="Верните пользователя к /start, /profile, /reports, /my_reports и /support.",
                priority=70,
                channel=channel,
            ),
        }
        return mapping.get(
            action,
            ScenarioStep(
                code=action,
                title="Выполнить локальное действие",
                instruction="Проверьте действие по audit-tags и не включайте live API без явного флага.",
                priority=60,
                channel=channel,
            ),
        )

    @staticmethod
    def _step_for_signal(signal: DomainSignal, *, channel: str) -> ScenarioStep:
        """Русский комментарий: переводит локальный diagnostic signal в remediation step."""

        priority_by_severity = {"critical": 5, "error": 10, "warning": 35, "info": 70}
        return ScenarioStep(
            code=f"fix_{signal.code}",
            title=signal.message,
            instruction=signal.recommendation,
            priority=priority_by_severity.get(signal.severity, 50),
            channel=channel,
            requires_human=signal.severity in {"critical", "error"},
            safe_metadata={"signal_code": signal.code, "severity": signal.severity},
        )
