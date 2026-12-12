"""Русский комментарий: модуль `app/services/analysis/message_analyzer.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import asyncio
import json
from threading import Lock
from typing import Any

from app.config import settings
from app.services.ai.base import AIProvider
from app.services.ai.openai_provider import OpenAIProvider
from app.services.ai.redaction import AITextRedactor
from app.services.analysis.base import AnalysisContext, AnalysisResult
from app.services.analysis.dynamic_answer_builder import DynamicAnswerBuilder
from app.services.analysis.knowledge_base import LocalKnowledgeBaseService
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import run_catalog_lookup


class MessageAnalysisService:
    """Русский комментарий: безопасный анализатор произвольного текста пользователя.

    Алгоритм всегда сначала использует локальный каталог ответов. Внешний AI может
    подключаться только явно: когда оператор передал `allow_external_ai=True` и runtime
    разрешает live AI calls. По умолчанию сетевых вызовов нет, поэтому сервис одинаково
    работает в полностью offline-режиме и в hybrid-режиме.
    """

    def __init__(
        self,
        *,
        router: LocalIntentRouter | None = None,
        knowledge_base: LocalKnowledgeBaseService | None = None,
        provider: AIProvider | None = None,
        dynamic_builder: DynamicAnswerBuilder | None = None,
        redactor: AITextRedactor | None = None,
    ):
        """Русский комментарий: подготавливает regex-router, мягкий поиск и optional AI provider.

        `knowledge_base` нужен, чтобы после строгих regex-правил попробовать token-search
        по большому локальному каталогу. Это снижает число unknown/fallback ответов и
        не создаёт сетевых вызовов: база знаний работает полностью локально.
        """
        self.router = router or LocalIntentRouter()
        self.knowledge_base = knowledge_base or LocalKnowledgeBaseService(router=self.router)
        self.dynamic_builder = dynamic_builder or DynamicAnswerBuilder()
        self.redactor = redactor or AITextRedactor()
        self.provider = provider

    async def analyze_text(
        self,
        text: str | None,
        *,
        context: AnalysisContext | None = None,
        allow_external_ai: bool = False,
    ) -> AnalysisResult:
        """Русский комментарий: анализирует текст без автоматического обращения в OpenAI.

        Последовательность строго fail-closed:
        1. локальный regex-router;
        2. локальный fallback для неизвестного текста;
        3. внешний AI только если он явно разрешён настройками и параметром вызова.
        """

        context = context or AnalysisContext()
        local = await run_catalog_lookup(self.router.classify, text or "")
        if local.intent != "unknown":
            return AnalysisResult(
                intent=local.intent,
                response_key=local.response_key,
                answer_text=local.text,
                confidence=0.92,
                source="local_response_catalog",
                ai_used=False,
                suggested_actions=self._suggest_actions(local.intent),
                safe_metadata=self._safe_context(context),
            )

        knowledge = self.knowledge_base
        if type(knowledge) is LocalKnowledgeBaseService and knowledge.router is self.router:
            knowledge_answer = await knowledge.answer(text or "", allow_external_ai=False, local_intent=local)
        else:
            knowledge_answer = await knowledge.answer(text or "", allow_external_ai=False)
        if knowledge_answer.intent != "unknown" and knowledge_answer.confidence >= 0.2:
            return AnalysisResult(
                intent=knowledge_answer.intent,
                response_key=knowledge_answer.response_key,
                answer_text=knowledge_answer.answer_text,
                confidence=knowledge_answer.confidence,
                source="local_knowledge_base",
                ai_used=False,
                suggested_actions=self._suggest_actions(knowledge_answer.intent),
                safe_metadata={
                    **self._safe_context(context),
                    "hit_count": len(knowledge_answer.hits),
                    "top_hit_source": knowledge_answer.hits[0].source if knowledge_answer.hits else None,
                },
            )

        dynamic_answer = await run_catalog_lookup(self.dynamic_builder.build, text or "", context=self._safe_context(context))
        if dynamic_answer is not None:
            return AnalysisResult(
                intent=dynamic_answer.intent,
                response_key=dynamic_answer.response_key,
                answer_text=dynamic_answer.answer_text,
                confidence=dynamic_answer.confidence,
                source="local_dynamic_answer_builder",
                ai_used=False,
                suggested_actions=list(dynamic_answer.suggested_actions),
                safe_metadata={
                    **self._safe_context(context),
                    "hit_count": len(knowledge_answer.hits),
                    "dynamic_answer": dynamic_answer.to_metadata(),
                },
            )

        if not allow_external_ai:
            return self._unknown_result(
                local,
                context,
                skipped_reason="external_ai_not_requested",
                hit_count=len(knowledge_answer.hits),
            )

        if not self._external_ai_allowed():
            return self._unknown_result(
                local,
                context,
                skipped_reason="external_ai_disabled_by_runtime_settings",
                hit_count=len(knowledge_answer.hits),
            )

        provider = self.provider or OpenAIProvider()
        ai_result = await provider.generate_text(
            system_prompt=self._system_prompt(),
            user_prompt=self._user_prompt(text or "", context),
            metadata={"feature": "message_analysis", **self._safe_context(context), "redaction_enabled": True},
        )
        if ai_result.error_code or not ai_result.content_text.strip():
            return AnalysisResult(
                intent="unknown",
                response_key=local.response_key,
                answer_text=local.text,
                confidence=0.2,
                source="local_fallback_after_ai_error",
                ai_used=False,
                ai_skipped_reason=ai_result.error_code or "empty_ai_response",
                suggested_actions=["show_main_menu", "offer_support"],
                safe_metadata={**self._safe_context(context), "ai_finish_reason": ai_result.finish_reason},
            )

        parsed = self._parse_ai_payload(ai_result.content_text)
        return AnalysisResult(
            intent=parsed.get("intent") or "ai_assisted_unknown",
            response_key=parsed.get("response_key") or "ai_generated",
            answer_text=parsed.get("answer_text") or ai_result.content_text.strip(),
            confidence=float(parsed.get("confidence") or 0.55),
            source="external_ai_analysis",
            ai_used=True,
            needs_human_support=bool(parsed.get("needs_human_support") or False),
            suggested_actions=list(parsed.get("suggested_actions") or ["offer_support"]),
            safe_metadata={
                **self._safe_context(context),
                "provider": ai_result.provider,
                "model": ai_result.model,
                "finish_reason": ai_result.finish_reason,
            },
        )


    def _unknown_result(
        self,
        local: object,
        context: AnalysisContext,
        *,
        skipped_reason: str,
        hit_count: int = 0,
    ) -> AnalysisResult:
        """Русский комментарий: собирает единый offline fallback без дублирования логики.

        Даже если локальная база дала слабые совпадения, мы сохраняем `hit_count` в
        безопасных metadata, чтобы оператор видел, что система пыталась найти ответ,
        но не была достаточно уверена для автоматического ответа.
        """

        return AnalysisResult(
            intent="unknown",
            response_key=getattr(local, "response_key"),
            answer_text=getattr(local, "text"),
            confidence=0.2,
            source="local_unknown_fallback",
            ai_used=False,
            ai_skipped_reason=skipped_reason,
            suggested_actions=["show_main_menu", "offer_support"],
            safe_metadata={**self._safe_context(context), "weak_hit_count": hit_count},
        )

    def _external_ai_allowed(self) -> bool:
        """Русский комментарий: единая проверка, чтобы случайно не сделать live-вызов."""

        return bool(settings.allow_live_ai_calls and settings.ai_provider == "openai")

    def _suggest_actions(self, intent: str) -> list[str]:
        """Русский комментарий: сопоставляет локальный intent с безопасными UI-действиями."""

        if intent.startswith("payment") or intent in {"refund", "receipt"}:
            return ["open_my_orders", "offer_support"]
        if intent.startswith("report") or intent in {"download", "how_read_report"}:
            return ["open_my_reports", "offer_resend"]
        if intent in {"delete_data", "data_storage", "ai_privacy"}:
            return ["show_privacy", "offer_support"]
        if intent.endswith("_product") or intent in {"price", "payment_how"}:
            return ["show_products"]
        return ["show_main_menu"]

    def _system_prompt(self) -> str:
        """Русский комментарий: функция `_system_prompt` в `app/services/analysis/message_analyzer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return (
            "Ты классификатор поддержки ASTRO AI. Верни только JSON с полями: "
            "intent, response_key, answer_text, confidence, needs_human_support, suggested_actions. "
            "Не обещай медицинских, юридических или финансовых результатов."
        )

    def _user_prompt(self, text: str, context: AnalysisContext) -> str:
        """Русский комментарий: собрать prompt для внешнего AI только после редакции PII.

        Внешний AI нужен лишь для редких support-вопросов. Поэтому мы передаём не
        сырой пользовательский текст, а redacted-версию и счётчики замен. Это даёт
        AI достаточно контекста для классификации, но не раскрывает токены, пароли,
        контакты или точные birth-data.
        """

        redacted = self.redactor.redact_text(text[:1200])
        payload = {
            "text": redacted.redacted_text,
            "context": self._safe_context(context),
            "redaction": redacted.to_metadata(),
        }
        return json.dumps(payload, ensure_ascii=False, sort_keys=True)

    def _safe_context(self, context: AnalysisContext) -> dict[str, Any]:
        """Русский комментарий: оставляет только служебные поля, безопасные для логов/AI."""

        return {
            "bot_id": context.bot_id,
            "user_id": context.user_id,
            "language": context.language,
            "product_code": context.product_code,
            "conversation_stage": context.conversation_stage,
        }

    def _parse_ai_payload(self, content: str) -> dict[str, Any]:
        """Русский комментарий: мягко читает JSON, а при ошибке возвращает текст как ответ."""

        try:
            payload = json.loads(content)
            if isinstance(payload, dict):
                return payload
        except json.JSONDecodeError:
            pass
        return {"answer_text": content.strip(), "confidence": 0.5}


_telegram_analyzer: MessageAnalysisService | None = None
_TELEGRAM_ANALYZER_LOCK = Lock()


def _prepare_telegram_analyzer() -> MessageAnalysisService:
    """Запускает одну сборку локального анализатора для Telegram."""
    global _telegram_analyzer
    with _TELEGRAM_ANALYZER_LOCK:
        if _telegram_analyzer is None:
            _telegram_analyzer = MessageAnalysisService()
        return _telegram_analyzer


async def get_telegram_analyzer() -> MessageAnalysisService:
    """Уводит первое чтение каталога и подготовку правил в рабочий поток."""
    analyzer = _telegram_analyzer
    return analyzer if analyzer is not None else await asyncio.to_thread(_prepare_telegram_analyzer)


def clear_telegram_analyzer() -> None:
    """Освобождает ссылку на анализатор при сбросе кэшей."""
    global _telegram_analyzer
    with _TELEGRAM_ANALYZER_LOCK:
        _telegram_analyzer = None
