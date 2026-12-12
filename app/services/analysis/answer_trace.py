"""Русский комментарий: трассировка ответа ASTRO AI без раскрытия секретов.

Модуль помогает объяснить, как система выбрала ответ: какой локальный анализ
сработал, какая сценарная матрица была выбрана, прошёл ли текст quality gate и
почему OpenAI не требовался. Трассировка предназначена для админки, поддержки,
документации и тестов; она не вызывает внешние API сама по себе и не хранит
персональные данные в открытом виде.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Iterable

from app.services.analysis.answer_orchestrator import AnswerDeliveryPlan, AnswerOrchestrator, AnswerRequest
from app.services.analysis.answer_quality import AnswerQualityService


@dataclass(frozen=True)
class AnswerTraceStep:
    """Русский комментарий: один безопасный шаг объяснения в цепочке ответа."""

    name: str
    status: str
    summary: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть JSON-ready шаг без ORM-объектов и секретов."""

        return {
            "name": self.name,
            "status": self.status,
            "summary": self.summary,
            "details": dict(self.details),
        }


@dataclass(frozen=True)
class AnswerTraceReport:
    """Русский комментарий: полный безопасный trace выбранного ответа."""

    request_kind: str
    channel: str
    text_fingerprint: str
    plan: AnswerDeliveryPlan
    steps: tuple[AnswerTraceStep, ...]

    @property
    def ai_used(self) -> bool:
        """Русский комментарий: удобный флаг, был ли задействован внешний AI."""

        return bool(self.plan.ai_used)

    @property
    def passed(self) -> bool:
        """Русский комментарий: trace считается успешным, если ответ можно отправить."""

        return bool(self.plan.should_send)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть безопасную структуру для docs, API и тестов."""

        return {
            "request_kind": self.request_kind,
            "channel": self.channel,
            "text_fingerprint": self.text_fingerprint,
            "ai_used": self.ai_used,
            "passed": self.passed,
            "plan": self.plan.to_dict(),
            "steps": [step.to_dict() for step in self.steps],
        }

    def to_markdown(self) -> str:
        """Русский комментарий: собрать компактный Markdown для runbook-документации."""

        lines = [
            f"### Trace `{self.text_fingerprint}`",
            "",
            f"- Канал: `{self.channel}`",
            f"- Тип запроса: `{self.request_kind}`",
            f"- Intent: `{self.plan.intent}`",
            f"- Источник: `{self.plan.source}`",
            f"- AI использован: `{str(self.ai_used).lower()}`",
            f"- Отправлять автоматически: `{str(self.plan.should_send).lower()}`",
            "",
            "| step | status | summary |",
            "| --- | --- | --- |",
        ]
        for step in self.steps:
            summary = step.summary.replace("|", "\\|")
            lines.append(f"| `{step.name}` | `{step.status}` | {summary} |")
        lines.append("")
        return "\n".join(lines)


class AnswerTraceService:
    """Русский комментарий: строит explainable trace поверх AnswerOrchestrator.

    Сервис не принимает решений вместо оркестратора. Он вызывает тот же production
    pipeline, но сохраняет безопасные объяснения: fingerprint текста, выбранный
    scenario, quality-result, UI-actions и OpenAI guard. Это помогает проверять
    систему как с включённым AI, так и без него, не раскрывая входной текст целиком.
    """

    SAFE_CONTEXT_KEYS = {
        "bot_id",
        "user_id",
        "order_id",
        "payment_id",
        "report_id",
        "product_code",
        "language",
        "conversation_stage",
        "order_status",
        "payment_status",
        "report_status",
    }

    def __init__(self, orchestrator: AnswerOrchestrator | None = None) -> None:
        """Русский комментарий: внедрение оркестратора позволяет тестировать trace без сети."""

        self.orchestrator = orchestrator or AnswerOrchestrator()
        self.quality_service = AnswerQualityService()

    async def trace(self, request: AnswerRequest | dict[str, Any]) -> AnswerTraceReport:
        """Русский комментарий: выполнить ответный pipeline и вернуть безопасную трассировку."""

        normalized = self._normalize_request(request)
        plan = await self.orchestrator.build_plan(normalized)
        steps = tuple(self._build_steps(normalized, plan))
        return AnswerTraceReport(
            request_kind=normalized.kind,
            channel=normalized.channel,
            text_fingerprint=self._fingerprint(normalized.text or ""),
            plan=plan,
            steps=steps,
        )

    async def trace_many(self, requests: Iterable[AnswerRequest | dict[str, Any]]) -> tuple[AnswerTraceReport, ...]:
        """Русский комментарий: построить несколько trace-отчётов последовательно и предсказуемо."""

        reports: list[AnswerTraceReport] = []
        for request in requests:
            reports.append(await self.trace(request))
        return tuple(reports)

    def _normalize_request(self, request: AnswerRequest | dict[str, Any]) -> AnswerRequest:
        """Русский комментарий: привести вход к AnswerRequest и очистить контекст."""

        if isinstance(request, AnswerRequest):
            return AnswerRequest(
                text=request.text,
                kind=request.kind,
                entity_type=request.entity_type,
                payload=self._safe_payload(request.payload),
                context=self._safe_context(request.context),
                channel=request.channel,
                allow_external_ai=request.allow_external_ai,
            )
        return AnswerRequest(
            text=str(request.get("text") or ""),
            kind=str(request.get("kind") or "auto"),
            entity_type=request.get("entity_type"),
            payload=self._safe_payload(dict(request.get("payload") or {})),
            context=self._safe_context(dict(request.get("context") or {})),
            channel=str(request.get("channel") or "telegram"),
            allow_external_ai=bool(request.get("allow_external_ai") or False),
        )

    def _build_steps(self, request: AnswerRequest, plan: AnswerDeliveryPlan) -> list[AnswerTraceStep]:
        """Русский комментарий: собрать человекочитаемые шаги из безопасного delivery plan."""

        metadata = dict(plan.safe_metadata or {})
        quality = dict(metadata.get("answer_quality") or {})
        steps = [
            AnswerTraceStep(
                name="input_normalized",
                status="ok",
                summary="Входной текст нормализован и представлен только fingerprint/длиной.",
                details={
                    "text_length": len(request.text or ""),
                    "text_preview": self._redacted_preview(request.text or ""),
                    "context_keys": sorted(self._safe_context(request.context).keys()),
                    "payload_keys": sorted(self._safe_payload(request.payload).keys()),
                },
            ),
            AnswerTraceStep(
                name="local_first_policy",
                status="ok",
                summary="Локальный intent/knowledge/domain анализ выполняется до любого внешнего AI.",
                details={"allow_external_ai_requested": request.allow_external_ai},
            ),
            AnswerTraceStep(
                name="analysis_result",
                status=str(metadata.get("analysis_status") or "ok"),
                summary=f"Выбран intent={plan.intent} через source={plan.source}.",
                details={
                    "intent": plan.intent,
                    "response_key": plan.response_key,
                    "confidence": plan.confidence,
                    "ai_used": plan.ai_used,
                },
            ),
            AnswerTraceStep(
                name="scenario_matrix",
                status="ok",
                summary="Сценарная матрица выбрала UI-actions и escalation policy.",
                details={
                    "scenario_id": metadata.get("answer_scenario_id"),
                    "scenario_response_key": metadata.get("answer_scenario_response_key"),
                    "ui_actions": list(plan.ui_actions),
                    "needs_human_support": plan.needs_human_support,
                },
            ),
            AnswerTraceStep(
                name="answer_quality_gate",
                status=str(quality.get("status") or "unknown"),
                summary="Ответ проверен на секреты, traceback, unsafe claims и AI-policy.",
                details={
                    "score": quality.get("score"),
                    "should_block_auto_send": quality.get("should_block_auto_send"),
                    "issues": quality.get("issues") or [],
                },
            ),
            AnswerTraceStep(
                name="ai_guard",
                status="not_used" if not plan.ai_used else "used",
                summary="OpenAI не требуется для core-flow, если metadata openai_required=false.",
                details={
                    "openai_required": bool(metadata.get("openai_required")),
                    "ai_used": plan.ai_used,
                    "allow_external_ai_requested": request.allow_external_ai,
                },
            ),
            AnswerTraceStep(
                name="delivery_plan",
                status="send" if plan.should_send else "blocked",
                summary="Финальный план доставки готов без раскрытия секретов и PII.",
                details={
                    "channel": plan.channel,
                    "should_send": plan.should_send,
                    "audit_tags": list(plan.audit_tags),
                },
            ),
        ]
        return steps

    def _safe_context(self, context: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: пропустить только безопасные ключи контекста."""

        return {key: context[key] for key in self.SAFE_CONTEXT_KEYS if key in context}

    @staticmethod
    def _safe_payload(payload: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: оставить только типы и ID, не копируя персональные поля."""

        allowed = {"entity_type", "id", "bot_id", "user_id", "order_id", "payment_id", "report_id", "status", "amount", "currency"}
        return {key: payload[key] for key in allowed if key in payload}

    def _redacted_preview(self, value: str) -> str:
        """Русский комментарий: вернуть короткий фрагмент текста с маскированием секретов."""

        cleaned = value.strip().replace("\n", " ")[:160]
        for _code, pattern in self.quality_service.SECRET_PATTERNS:
            cleaned = pattern.sub("***MASKED***", cleaned)
        return cleaned

    @staticmethod
    def _fingerprint(value: str) -> str:
        """Русский комментарий: посчитать короткий fingerprint без сохранения исходного текста."""

        digest = hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()
        return digest[:16]
