"""Русский комментарий: трассировка решения анализатора ASTRO AI.

Модуль нужен для поддержки и QA: он показывает, каким локальным путём система
выбрала ответ, на каком шаге OpenAI был запрещён или разрешён, какой сценарий
ответа применён и прошёл ли текст quality-gate. Трассировка не хранит секреты,
сырые токены Telegram, платёжные payloads или полный пользовательский текст.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.analysis.answer_orchestrator import AnswerOrchestrator, AnswerRequest
from app.services.analysis.base import AnalysisContext
from app.services.analysis.knowledge_base import LocalKnowledgeBaseService
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import DEFAULT_UNKNOWN_RESPONSE_KEY


@dataclass(frozen=True)
class AnalysisTraceStep:
    """Русский комментарий: один безопасный шаг трассировки анализа."""

    name: str
    status: str
    detail: str
    safe_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть JSON-ready представление шага без секретов."""

        return {
            "name": self.name,
            "status": self.status,
            "detail": self.detail,
            "safe_metadata": dict(self.safe_metadata),
        }


@dataclass(frozen=True)
class AnalysisTraceReport:
    """Русский комментарий: итоговая трассировка одного сообщения или кейса."""

    input_preview: str
    channel: str
    intent: str | None
    response_key: str | None
    source: str
    ai_used: bool
    openai_required: bool
    confidence: float
    should_send: bool
    needs_human_support: bool
    steps: tuple[AnalysisTraceStep, ...]
    final_text_preview: str
    safe_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализовать отчёт для docs, admin tools и тестов."""

        return {
            "input_preview": self.input_preview,
            "channel": self.channel,
            "intent": self.intent,
            "response_key": self.response_key,
            "source": self.source,
            "ai_used": self.ai_used,
            "openai_required": self.openai_required,
            "confidence": self.confidence,
            "should_send": self.should_send,
            "needs_human_support": self.needs_human_support,
            "steps": [step.to_dict() for step in self.steps],
            "final_text_preview": self.final_text_preview,
            "safe_metadata": dict(self.safe_metadata),
        }


class AnalysisTraceService:
    """Русский комментарий: объясняет offline/online решение без live-вызовов по умолчанию.

    Сервис полезен, когда оператор спрашивает «почему бот так ответил?». Он сначала
    повторяет дешёвые локальные проверки, затем вызывает `AnswerOrchestrator`, который
    уже применяет сценарную матрицу и quality gate. Если `allow_external_ai=False`,
    OpenAI не вызывается даже для неизвестного сообщения.
    """

    def __init__(
        self,
        *,
        router: LocalIntentRouter | None = None,
        knowledge_base: LocalKnowledgeBaseService | None = None,
        orchestrator: AnswerOrchestrator | None = None,
    ) -> None:
        """Русский комментарий: внедрение зависимостей упрощает тесты без сети."""

        self.router = router or LocalIntentRouter()
        self.knowledge_base = knowledge_base or LocalKnowledgeBaseService(router=self.router)
        self.orchestrator = orchestrator or AnswerOrchestrator()

    async def trace_message(
        self,
        text: str | None,
        *,
        context: AnalysisContext | None = None,
        channel: str = "telegram",
        allow_external_ai: bool = False,
    ) -> AnalysisTraceReport:
        """Русский комментарий: построить трассировку анализа пользовательского текста."""

        normalized_text = (text or "").strip()
        context = context or AnalysisContext()
        steps: list[AnalysisTraceStep] = [
            AnalysisTraceStep(
                name="input_normalization",
                status="passed",
                detail="Текст нормализован и обрезан до безопасного preview.",
                safe_metadata={"length": len(normalized_text), "empty": not bool(normalized_text)},
            )
        ]
        local = self.router.classify(normalized_text)
        local_found = local.intent != "unknown"
        steps.append(
            AnalysisTraceStep(
                name="local_intent_router",
                status="matched" if local_found else "not_matched",
                detail="Regex/token router проверяет локальную БД ответов до любого AI.",
                safe_metadata={"intent": local.intent, "response_key": local.response_key},
            )
        )
        knowledge = await self.knowledge_base.answer(normalized_text, allow_external_ai=False)
        knowledge_found = knowledge.intent != "unknown" and knowledge.confidence >= 0.2
        steps.append(
            AnalysisTraceStep(
                name="local_knowledge_base",
                status="matched" if knowledge_found else "not_matched",
                detail="Token/regex индекс ищет близкий готовый ответ без OpenAI.",
                safe_metadata={
                    "intent": knowledge.intent,
                    "response_key": knowledge.response_key,
                    "confidence": round(float(knowledge.confidence), 4),
                    "hit_count": len(knowledge.hits),
                    "top_source": knowledge.hits[0].source if knowledge.hits else None,
                },
            )
        )
        if allow_external_ai:
            ai_guard_status = "allowed_by_request_but_runtime_still_checked"
            ai_guard_detail = "Внешний AI разрешён параметром, но runtime-настройки всё равно могут его заблокировать."
        else:
            ai_guard_status = "blocked_by_default"
            ai_guard_detail = "Внешний AI не запрошен: система обязана ответить локально или fallback-сценарием."
        steps.append(
            AnalysisTraceStep(
                name="external_ai_guard",
                status=ai_guard_status,
                detail=ai_guard_detail,
                safe_metadata={"allow_external_ai": allow_external_ai},
            )
        )
        plan = await self.orchestrator.build_plan(
            AnswerRequest(
                text=normalized_text,
                kind="message",
                context={
                    "bot_id": context.bot_id,
                    "user_id": context.user_id,
                    "product_code": context.product_code,
                    "language": context.language,
                    "conversation_stage": context.conversation_stage,
                },
                channel=channel,
                allow_external_ai=allow_external_ai,
            )
        )
        quality_status = str(plan.safe_metadata.get("answer_quality", {}).get("status") or "unknown")
        steps.append(
            AnalysisTraceStep(
                name="answer_orchestrator",
                status="ready" if plan.should_send else "not_sendable",
                detail="Оркестратор применил сценарную матрицу, UI-actions и escalation rules.",
                safe_metadata={
                    "scenario_id": plan.safe_metadata.get("answer_scenario_id"),
                    "response_key": plan.response_key,
                    "audit_tags": list(plan.audit_tags)[:8],
                },
            )
        )
        steps.append(
            AnalysisTraceStep(
                name="answer_quality_gate",
                status=quality_status,
                detail="Quality gate проверяет секреты, unsafe claims, traceback и AI-policy.",
                safe_metadata=plan.safe_metadata.get("answer_quality", {}),
            )
        )
        return AnalysisTraceReport(
            input_preview=self._preview(normalized_text),
            channel=channel,
            intent=plan.intent,
            response_key=plan.response_key,
            source=plan.source,
            ai_used=plan.ai_used,
            openai_required=bool(plan.safe_metadata.get("openai_required") or False),
            confidence=plan.confidence,
            should_send=plan.should_send,
            needs_human_support=plan.needs_human_support,
            steps=tuple(steps),
            final_text_preview=self._preview(plan.text, limit=220),
            safe_metadata={
                "fallback_used": plan.response_key == DEFAULT_UNKNOWN_RESPONSE_KEY,
                "step_count": len(steps),
                "ui_actions": list(plan.ui_actions),
            },
        )

    @staticmethod
    def _preview(value: str, *, limit: int = 160) -> str:
        """Русский комментарий: безопасно обрезает текст для логов и документации."""

        collapsed = " ".join((value or "").split())
        if len(collapsed) <= limit:
            return collapsed
        return collapsed[: max(0, limit - 1)].rstrip() + "…"
