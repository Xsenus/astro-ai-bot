"""Русский комментарий: пакет AI-сервисов ASTRO AI.

Здесь экспортируются базовые provider-интерфейсы, mock/OpenAI provider, кэш и
локальный decision engine. Пакет не выполняет сетевых вызовов при импорте и
безопасен для тестов, CLI quality gates и документации.
"""

from app.services.ai.base import AIProvider, AIReportRequest, AIReportResponse, AIGenerationResult
from app.services.ai.decision import AIExecutionContext, AIExecutionDecision, AIExecutionDecisionService
from app.services.ai.mock_provider import MockAIProvider
from app.services.ai.openai_provider import OpenAIProvider
from app.services.ai.redaction import AITextRedactor, RedactionFinding, RedactionResult

__all__ = [
    "AIProvider",
    "AIReportRequest",
    "AIReportResponse",
    "AIGenerationResult",
    "AIExecutionContext",
    "AIExecutionDecision",
    "AIExecutionDecisionService",
    "MockAIProvider",
    "OpenAIProvider",
    "AITextRedactor",
    "RedactionFinding",
    "RedactionResult",
]
