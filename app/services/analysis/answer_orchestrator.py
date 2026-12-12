"""Русский комментарий: оркестратор ответа ASTRO AI поверх анализа и базы знаний.

Модуль превращает результат offline/online анализа в практический план доставки:
какой текст отправить, какие кнопки показать, нужен ли оператор, почему AI не
использовался и какие безопасные audit-tags записать. Он не вызывает Telegram,
OpenAI или платёжные API сам — только формирует детерминированное решение.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.analysis.composite import CompositeAnalysisRequest, CompositeAnalysisResult, CompositeAnalysisService
from app.services.analysis.scenario_matrix import AnswerScenarioMatrixService
from app.services.analysis.answer_quality import AnswerQualityService
from app.services.content.response_catalog import DEFAULT_UNKNOWN_RESPONSE_KEY, get_catalog


@dataclass(frozen=True)
class AnswerRequest:
    """Русский комментарий: вход для построения ответа пользователю или оператору."""

    text: str | None = None
    kind: str = "auto"
    entity_type: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    context: dict[str, Any] = field(default_factory=dict)
    channel: str = "telegram"
    allow_external_ai: bool = False


@dataclass(frozen=True)
class AnswerDeliveryPlan:
    """Русский комментарий: безопасный план ответа без секретов и ORM-объектов."""

    channel: str
    text: str
    source: str
    ai_used: bool
    should_send: bool
    needs_human_support: bool
    confidence: float
    intent: str | None
    response_key: str | None
    ui_actions: tuple[str, ...]
    audit_tags: tuple[str, ...]
    safe_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть JSON-ready структуру для API, тестов и логов."""

        return {
            "channel": self.channel,
            "text": self.text,
            "source": self.source,
            "ai_used": self.ai_used,
            "should_send": self.should_send,
            "needs_human_support": self.needs_human_support,
            "confidence": self.confidence,
            "intent": self.intent,
            "response_key": self.response_key,
            "ui_actions": list(self.ui_actions),
            "audit_tags": list(self.audit_tags),
            "safe_metadata": dict(self.safe_metadata),
        }


class AnswerOrchestrator:
    """Русский комментарий: строит финальный ответ после локального/AI анализа.

    Оркестратор нужен, чтобы Telegram, admin tools и будущие API работали одинаково:
    сначала analysis pipeline, затем единые правила UI-actions и escalation. Если AI
    не разрешён, план всё равно формируется локально.
    """

    def __init__(
        self,
        composite_service: CompositeAnalysisService | None = None,
        matrix_service: AnswerScenarioMatrixService | None = None,
        quality_service: AnswerQualityService | None = None,
    ) -> None:
        """Русский комментарий: внедрение сервисов упрощает тестирование без сети."""

        self.composite_service = composite_service or CompositeAnalysisService()
        self.matrix_service = matrix_service or AnswerScenarioMatrixService()
        self.quality_service = quality_service or AnswerQualityService()

    async def build_plan(self, request: AnswerRequest | dict[str, Any]) -> AnswerDeliveryPlan:
        """Русский комментарий: построить безопасный план доставки ответа."""

        normalized = self._normalize_request(request)
        analysis = await self.composite_service.analyze(
            CompositeAnalysisRequest(
                kind=normalized.kind,
                text=normalized.text,
                entity_type=normalized.entity_type,
                payload=normalized.payload,
                context=normalized.context,
                allow_external_ai=normalized.allow_external_ai,
            )
        )
        scenario = self.matrix_service.select_scenario(
            intent=analysis.intent,
            channel=normalized.channel,
            product_code=str(normalized.context.get("product_code") or analysis.safe_metadata.get("product_code") or ""),
            order_status=str(normalized.context.get("order_status") or analysis.safe_metadata.get("order_status") or ""),
            payment_status=str(normalized.context.get("payment_status") or analysis.safe_metadata.get("payment_status") or ""),
            report_status=str(normalized.context.get("report_status") or analysis.safe_metadata.get("report_status") or ""),
            ai_allowed=normalized.allow_external_ai,
        )
        ui_actions = tuple(dict.fromkeys([*self._ui_actions(analysis), *scenario.ui_actions]))
        audit_tags = tuple(dict.fromkeys([*self._audit_tags(analysis, normalized), *scenario.audit_tags]))
        quality = self.quality_service.evaluate_answer(
            analysis.answer_text,
            intent=analysis.intent,
            source=analysis.source,
            ai_used=analysis.ai_used,
            allow_external_ai=normalized.allow_external_ai,
            channel=normalized.channel,
        )
        text_to_send = analysis.answer_text
        response_key = analysis.response_key
        if quality.should_block_auto_send:
            # Русский комментарий: если текст небезопасен, не отправляем его пользователю,
            # а заменяем на локальный fallback без секретов и просим оператора проверить кейс.
            text_to_send = get_catalog().get(DEFAULT_UNKNOWN_RESPONSE_KEY)
            response_key = DEFAULT_UNKNOWN_RESPONSE_KEY
            ui_actions = tuple(dict.fromkeys([*ui_actions, "contact_support"]))
            audit_tags = tuple(dict.fromkeys([*audit_tags, "quality:blocked"]))
        elif quality.status != "passed":
            audit_tags = tuple(dict.fromkeys([*audit_tags, f"quality:{quality.status}"]))
        needs_support = self._needs_support(analysis) or scenario.human_required or quality.should_block_auto_send
        should_send = bool(text_to_send.strip()) and analysis.status not in {"critical_blocked"}
        safe_metadata = {
            **analysis.safe_metadata,
            "analysis_kind": analysis.kind,
            "analysis_status": analysis.status,
            "answer_scenario_id": scenario.scenario_id,
            "answer_scenario_response_key": scenario.response_key,
            "openai_required": False,
            "answer_quality": quality.to_dict(),
        }
        return AnswerDeliveryPlan(
            channel=normalized.channel,
            text=text_to_send,
            source=analysis.source,
            ai_used=analysis.ai_used,
            should_send=should_send,
            needs_human_support=needs_support,
            confidence=analysis.confidence,
            intent=analysis.intent,
            response_key=response_key,
            ui_actions=ui_actions,
            audit_tags=audit_tags,
            safe_metadata=safe_metadata,
        )

    def _normalize_request(self, request: AnswerRequest | dict[str, Any]) -> AnswerRequest:
        """Русский комментарий: принимает dataclass или dict и отбрасывает небезопасные поля."""

        if isinstance(request, AnswerRequest):
            return request
        return AnswerRequest(
            text=request.get("text"),
            kind=str(request.get("kind") or "auto"),
            entity_type=request.get("entity_type"),
            payload=dict(request.get("payload") or {}),
            context=self._safe_context(dict(request.get("context") or {})),
            channel=str(request.get("channel") or "telegram"),
            allow_external_ai=bool(request.get("allow_external_ai") or False),
        )

    @staticmethod
    def _safe_context(context: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: пропускает только ID и stage-поля, безопасные для логов."""

        allowed = {"bot_id", "user_id", "order_id", "payment_id", "report_id", "product_code", "language", "conversation_stage"}
        return {key: context[key] for key in allowed if key in context}

    @staticmethod
    def _ui_actions(analysis: CompositeAnalysisResult) -> list[str]:
        """Русский комментарий: выбирает кнопки/действия по intent, тексту и сигналам анализа.

        Ранние версии смотрели почти только на `intent`. При большом локальном
        каталоге knowledge-base иногда возвращает технический intent вроде
        `order_not_found` или `ops_error_webhook_403`, хотя в ответе и тексте явно
        есть заказ, оплата, PDF или webhook. Поэтому здесь используется безопасная
        эвристика по intent + response_key + answer_text: она не меняет данные и не
        вызывает API, а только предлагает пользователю более полезные кнопки.
        """

        actions: list[str] = []
        intent = (analysis.intent or "").lower()
        response_key = (analysis.response_key or "").lower()
        answer_text = (analysis.answer_text or "").lower()
        action_blob = f"{intent} {response_key} {answer_text}"
        if analysis.intent:
            if any(marker in action_blob for marker in ("payment", "refund", "оплат", "плат[её]ж", "yookassa", "prodamus", "stars")):
                actions.extend(["open_my_orders", "contact_support"])
            if any(marker in action_blob for marker in ("order", "заказ")):
                actions.append("open_my_orders")
            if any(marker in action_blob for marker in ("report", "pdf", "отч")):
                actions.extend(["open_my_reports", "resend_report"])
            if any(marker in action_blob for marker in ("privacy", "delete", "аноним", "персональн")):
                actions.extend(["show_privacy", "contact_support"])
            if any(marker in action_blob for marker in ("webhook", "signature", "403", "error", "ошиб", "подпис")):
                actions.append("contact_support")
        for signal in analysis.signals:
            code = str(signal.get("code") or "")
            if "payment" in code:
                actions.append("open_payment_detail")
            if "report" in code or "pdf" in code:
                actions.append("open_report_detail")
            if signal.get("severity") in {"error", "critical"}:
                actions.append("contact_support")
        if not actions:
            actions.append("show_main_menu")
        return list(dict.fromkeys(actions))

    @staticmethod
    def _audit_tags(analysis: CompositeAnalysisResult, request: AnswerRequest) -> list[str]:
        """Русский комментарий: формирует короткие теги для admin log без персональных данных."""

        tags = [f"kind:{analysis.kind}", f"source:{analysis.source}", f"channel:{request.channel}"]
        tags.append("ai:used" if analysis.ai_used else "ai:not_used")
        if analysis.status:
            tags.append(f"status:{analysis.status}")
        if analysis.intent:
            tags.append(f"intent:{analysis.intent}")
        return tags

    @staticmethod
    def _needs_support(analysis: CompositeAnalysisResult) -> bool:
        """Русский комментарий: решает, нужен ли оператор после локального анализа."""

        if analysis.status in {"critical", "error", "unknown"} and analysis.confidence < 0.5:
            return True
        if analysis.intent == "unknown":
            return True
        return any(signal.get("severity") in {"error", "critical"} for signal in analysis.signals)
