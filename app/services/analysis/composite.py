"""Русский комментарий: единый offline/online анализатор ASTRO AI.

CompositeAnalysisService нужен как верхний слой над тремя уже существующими
механизмами: анализом пользовательского сообщения, поиском по локальной базе
знаний и доменным анализом сущностей проекта. Сервис сохраняет главное правило
проекта: локальные правила всегда выполняются первыми, а внешний AI может быть
только опциональным поясняющим слоем при явном разрешении.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.config import settings
from app.services.ai.base import AIProvider
from app.services.analysis.base import AnalysisContext, AnalysisResult
from app.services.analysis.domain_analyzer import DomainAnalysisInput, DomainAnalysisReport, DomainAnalysisService
from app.services.analysis.knowledge_base import ExternalSummaryProvider, KnowledgeBaseAnswer, LocalKnowledgeBaseService
from app.services.analysis.message_analyzer import MessageAnalysisService


@dataclass(frozen=True)
class CompositeAnalysisRequest:
    """Русский комментарий: нормализованный запрос на любой тип анализа.

    `kind` принимает `message`, `knowledge`, `domain` или `auto`. В режиме `auto`
    сервис сам выбирает доменный анализ, если передан `entity_type` или payload с
    entity_type, иначе использует message/knowledge pipeline для пользовательского текста.
    """

    kind: str = "auto"
    text: str | None = None
    entity_type: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    context: dict[str, Any] = field(default_factory=dict)
    allow_external_ai: bool = False


@dataclass(frozen=True)
class CompositeAnalysisResult:
    """Русский комментарий: общий JSON-ready результат анализа для UI, API и тестов."""

    kind: str
    status: str
    summary: str
    answer_text: str
    source: str
    ai_used: bool
    confidence: float = 0.0
    intent: str | None = None
    response_key: str | None = None
    signals: list[dict[str, Any]] = field(default_factory=list)
    hits: list[dict[str, Any]] = field(default_factory=list)
    safe_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть результат без ORM-объектов и секретов."""

        return {
            "kind": self.kind,
            "status": self.status,
            "summary": self.summary,
            "answer_text": self.answer_text,
            "source": self.source,
            "ai_used": self.ai_used,
            "confidence": self.confidence,
            "intent": self.intent,
            "response_key": self.response_key,
            "signals": self.signals,
            "hits": self.hits,
            "safe_metadata": self.safe_metadata,
        }


class CompositeAnalysisService:
    """Русский комментарий: координирует анализ сообщений, базы знаний и доменных сущностей.

    Сервис удобен для будущей админки и API: один входной объект возвращает один
    предсказуемый ответ. Внешний AI не принимает критических решений и не вызывается,
    пока одновременно не включены `ALLOW_LIVE_AI_CALLS=true`, `AI_PROVIDER=openai`
    и флаг запроса `allow_external_ai=True`.
    """

    def __init__(
        self,
        *,
        message_service: MessageAnalysisService | None = None,
        knowledge_service: LocalKnowledgeBaseService | None = None,
        domain_service: DomainAnalysisService | None = None,
        ai_provider: AIProvider | None = None,
        external_summary_provider: ExternalSummaryProvider | None = None,
    ) -> None:
        """Русский комментарий: внедрение зависимостей делает анализатор удобным для тестов без сети."""

        self.message_service = message_service or MessageAnalysisService(provider=ai_provider)
        self.knowledge_service = knowledge_service or LocalKnowledgeBaseService()
        self.domain_service = domain_service or DomainAnalysisService(provider=ai_provider)
        self.external_summary_provider = external_summary_provider

    async def analyze(self, request: CompositeAnalysisRequest | dict[str, Any]) -> CompositeAnalysisResult:
        """Русский комментарий: выполнить выбранный или автоматический сценарий анализа."""

        normalized = self._normalize_request(request)
        kind = self._resolve_kind(normalized)
        if kind == "domain":
            return await self._analyze_domain(normalized)
        if kind == "knowledge":
            return await self._analyze_knowledge(normalized)
        return await self._analyze_message(normalized)

    def _normalize_request(self, request: CompositeAnalysisRequest | dict[str, Any]) -> CompositeAnalysisRequest:
        """Русский комментарий: принять dataclass или словарь без доверия к пользовательскому вводу."""

        if isinstance(request, CompositeAnalysisRequest):
            return request
        return CompositeAnalysisRequest(
            kind=str(request.get("kind") or "auto"),
            text=request.get("text"),
            entity_type=request.get("entity_type"),
            payload=dict(request.get("payload") or {}),
            context=dict(request.get("context") or {}),
            allow_external_ai=bool(request.get("allow_external_ai") or False),
        )

    def _resolve_kind(self, request: CompositeAnalysisRequest) -> str:
        """Русский комментарий: выбрать безопасный pipeline для auto-режима."""

        requested = (request.kind or "auto").lower().strip()
        if requested in {"message", "knowledge", "domain"}:
            return requested
        if request.entity_type or request.payload.get("entity_type"):
            return "domain"
        if request.text and self._looks_like_question_for_knowledge(request.text):
            return "knowledge"
        return "message"

    async def _analyze_message(self, request: CompositeAnalysisRequest) -> CompositeAnalysisResult:
        """Русский комментарий: проанализировать пользовательский текст через локальный intent-router."""

        result: AnalysisResult = await self.message_service.analyze_text(
            request.text,
            context=AnalysisContext(
                bot_id=self._int_or_none(request.context.get("bot_id")),
                user_id=self._int_or_none(request.context.get("user_id")),
                language=str(request.context.get("language") or "ru"),
                product_code=request.context.get("product_code"),
                conversation_stage=request.context.get("conversation_stage"),
                metadata=self._safe_metadata(request.context),
            ),
            allow_external_ai=self._external_ai_allowed(request.allow_external_ai),
        )
        return CompositeAnalysisResult(
            kind="message",
            status="ok" if not result.is_unknown else "unknown",
            summary=f"Сообщение классифицировано как {result.intent} через {result.source}.",
            answer_text=result.answer_text,
            source=result.source,
            ai_used=result.ai_used,
            confidence=result.confidence,
            intent=result.intent,
            response_key=result.response_key,
            safe_metadata=result.safe_metadata,
        )

    async def _analyze_knowledge(self, request: CompositeAnalysisRequest) -> CompositeAnalysisResult:
        """Русский комментарий: ответить через локальную базу знаний и опциональное AI-резюме."""

        answer: KnowledgeBaseAnswer = await self.knowledge_service.answer(
            request.text,
            allow_external_ai=self._external_ai_allowed(request.allow_external_ai),
            external_summary_provider=self.external_summary_provider,
        )
        return CompositeAnalysisResult(
            kind="knowledge",
            status="ok" if answer.intent != "unknown" else "unknown",
            summary=f"База знаний вернула intent={answer.intent}, hits={len(answer.hits)}.",
            answer_text=answer.answer_text,
            source="local_knowledge_base_with_ai_summary" if answer.used_external_ai else "local_knowledge_base",
            ai_used=answer.used_external_ai,
            confidence=answer.confidence,
            intent=answer.intent,
            response_key=answer.response_key,
            hits=[
                {
                    "intent": hit.intent,
                    "response_key": hit.response_key,
                    "score": hit.score,
                    "source": hit.source,
                }
                for hit in answer.hits
            ],
            safe_metadata=self._safe_metadata(request.context),
        )

    async def _analyze_domain(self, request: CompositeAnalysisRequest) -> CompositeAnalysisResult:
        """Русский комментарий: проанализировать заказ/платёж/отчёт/систему локальными правилами."""

        payload = dict(request.payload)
        entity_type = request.entity_type or str(payload.pop("entity_type", "system"))
        report: DomainAnalysisReport = await self.domain_service.analyze(
            DomainAnalysisInput(entity_type=entity_type, payload=payload, context=request.context),
            allow_external_ai=self._external_ai_allowed(request.allow_external_ai),
        )
        return CompositeAnalysisResult(
            kind="domain",
            status=report.status,
            summary=report.summary,
            answer_text=report.ai_summary or report.summary,
            source=report.source,
            ai_used=report.ai_used,
            confidence=report.health_score / 100,
            signals=[signal.__dict__ for signal in report.signals],
            safe_metadata=report.safe_metadata,
        )

    def _external_ai_allowed(self, requested: bool) -> bool:
        """Русский комментарий: центральная защита от случайного OpenAI-вызова."""

        return bool(requested and settings.allow_live_ai_calls and settings.ai_provider == "openai")

    @staticmethod
    def _looks_like_question_for_knowledge(text: str | None) -> bool:
        """Русский комментарий: отличить FAQ/справку от обычного короткого сообщения."""

        value = (text or "").lower().replace("ё", "е")
        markers = (
            "что такое",
            "как ",
            "почему",
            "зачем",
            "объясни",
            "расскажи",
            "ошибка",
            "падает",
            "не работает",
            "docker",
            "alembic",
            "webhook",
            "openai",
            "кэш",
            "cache",
            "оплата",
            "отчет",
            "отчёт",
        )
        return any(marker in value for marker in markers)

    @staticmethod
    def _safe_metadata(context: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: пропустить только безопасные поля контекста."""

        allowed = {"bot_id", "user_id", "order_id", "payment_id", "report_id", "product_code", "language", "conversation_stage"}
        return {key: context[key] for key in allowed if key in context}

    @staticmethod
    def _int_or_none(value: Any) -> int | None:
        """Русский комментарий: мягко привести ID к int, не падая на мусорном вводе."""

        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None
