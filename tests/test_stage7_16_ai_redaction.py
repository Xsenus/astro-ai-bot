"""Русский комментарий: тесты Stage 7.16 для redaction, AI-on guardrails и каталога.

Файл доказывает, что система умеет работать с подключаемым AI безопасно: перед
внешним provider-ом текст проходит редакцию PII/секретов, а локальная БД ответов
содержит отдельные сценарии для объяснения этой политики пользователям и операторам.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.config import settings
from app.services.ai.base import AIGenerationResult, AIProvider
from app.services.ai.redaction import AITextRedactor
from app.services.analysis.base import AnalysisContext
from app.services.analysis.knowledge_base import KnowledgeBaseAnswer
from app.services.analysis.message_analyzer import MessageAnalysisService
from app.services.content.local_intent import LocalIntent
from app.services.content.response_catalog import DEFAULT_UNKNOWN_RESPONSE_KEY, get_catalog
from scripts.build_ai_redaction_examples import build_payload


class TinyUnknownRouter:
    """Русский комментарий: тестовый router всегда отдаёт unknown без обращения к каталогу."""

    def classify(self, text: str | None) -> LocalIntent:
        """Русский комментарий: вернуть controlled unknown intent для AI-ветки."""

        return LocalIntent(intent="unknown", response_key=DEFAULT_UNKNOWN_RESPONSE_KEY, text="Локальный fallback без AI.")


class EmptyKnowledgeBase:
    """Русский комментарий: тестовая база знаний не находит локальных совпадений."""

    async def answer(self, question: str | None, *, allow_external_ai: bool = False) -> KnowledgeBaseAnswer:
        """Русский комментарий: вернуть пустой результат поиска без внешнего AI."""

        return KnowledgeBaseAnswer(
            question=question or "",
            answer_text="Локальный fallback без AI.",
            intent="unknown",
            response_key=DEFAULT_UNKNOWN_RESPONSE_KEY,
            confidence=0.0,
            used_external_ai=False,
            hits=(),
        )


class CapturingProvider(AIProvider):
    """Русский комментарий: fake AI provider сохраняет prompt и не выполняет сеть."""

    provider_name = "capture-openai"

    def __init__(self) -> None:
        """Русский комментарий: подготовить поля для проверки prompt-а."""

        self.user_prompt = ""
        self.metadata: dict[str, Any] | None = None

    async def generate_text(self, system_prompt: str, user_prompt: str, metadata: dict[str, Any] | None = None) -> AIGenerationResult:
        """Русский комментарий: вернуть JSON-ответ без внешнего API."""

        self.user_prompt = user_prompt
        self.metadata = metadata
        return AIGenerationResult(
            content_text=json.dumps(
                {
                    "intent": "redacted_external_question",
                    "response_key": "ai_generated",
                    "answer_text": "Безопасный AI-ответ после redaction.",
                    "confidence": 0.7,
                    "needs_human_support": False,
                    "suggested_actions": ["offer_support"],
                },
                ensure_ascii=False,
            ),
            model="fake-model",
            provider=self.provider_name,
            input_tokens=10,
            output_tokens=7,
            cost_estimate=Decimal("0"),
            raw_response={"fake": True},
        )


def test_ai_text_redactor_masks_common_pii_and_secrets() -> None:
    """Русский комментарий: redactor заменяет синтетические PII/секреты placeholders."""

    text = (
        "email test@example.com phone +7 999 123-45-67 date 12.03.1990 time 14:30 "
        "token 123456789:ABCdefGHIjklMNOpqrstUVWxyz1234567890 key sk-1234567890abcdef "
        "db postgresql://user:pass@localhost/db coords 55.7558, 37.6173"
    )
    result = AITextRedactor().redact_text(text)

    assert result.changed is True
    assert "test@example.com" not in result.redacted_text
    assert "123456789:ABC" not in result.redacted_text
    assert "postgresql://" not in result.redacted_text
    assert "12.03.1990" not in result.redacted_text
    assert result.redaction_counts["email"] == 1
    assert result.redaction_counts["telegram_bot_token"] == 1
    assert result.redaction_counts["database_url"] == 1
    assert result.redaction_counts["birth_date"] == 1


def test_ai_text_redactor_handles_nested_payload() -> None:
    """Русский комментарий: redactor рекурсивно обрабатывает dict/list payload."""

    redacted, metadata = AITextRedactor().redact_payload(
        {
            "message": "Напиши на user@example.test",
            "items": ["SECRET_KEY=unsafe-secret-value", {"time": "10:45"}],
        }
    )

    assert redacted["message"] == "Напиши на [REDACTED_EMAIL]"
    assert "SECRET_KEY" not in redacted["items"][0]
    assert redacted["items"][1]["time"] == "[REDACTED_TIME]"
    assert metadata["changed"] is True
    assert metadata["redaction_counts"]["email"] == 1


@pytest.mark.asyncio
async def test_message_analysis_external_ai_prompt_is_redacted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: optional AI provider получает redacted prompt, а не сырой текст."""

    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    provider = CapturingProvider()
    service = MessageAnalysisService(
        router=TinyUnknownRouter(),  # type: ignore[arg-type]
        knowledge_base=EmptyKnowledgeBase(),  # type: ignore[arg-type]
        provider=provider,
    )

    result = await service.analyze_text(
        "Редкий вопрос: test@example.com, +7 999 123-45-67, 12.03.1990, 14:30, sk-1234567890abcdef",
        context=AnalysisContext(bot_id=1, user_id=2, product_code="vip_all_reports"),
        allow_external_ai=True,
    )
    prompt_payload = json.loads(provider.user_prompt)

    assert result.source == "external_ai_analysis"
    assert result.ai_used is True
    assert prompt_payload["redaction"]["changed"] is True
    assert "test@example.com" not in provider.user_prompt
    assert "+7 999" not in provider.user_prompt
    assert "12.03.1990" not in provider.user_prompt
    assert "sk-1234567890abcdef" not in provider.user_prompt
    assert "[REDACTED_EMAIL]" in provider.user_prompt
    assert provider.metadata and provider.metadata["redaction_enabled"] is True


def test_ai_redaction_examples_are_safe_and_documented() -> None:
    """Русский комментарий: generated redaction docs используют safe synthetic examples."""

    payload = build_payload()
    assert payload["case_count"] == 4
    assert payload["all_changed"] is True
    assert payload["all_safe_after_redaction"] is True
    assert Path("docs/AI_REDACTION_POLICY.md").exists()
    assert Path("docs/ai_redaction_examples.json").exists()


def test_stage716_catalog_contains_redaction_policy_answers() -> None:
    """Русский комментарий: локальная БД умеет отвечать про redaction без OpenAI."""

    catalog = get_catalog()
    payload = catalog.export_payload()
    text = catalog.get("stage716_priority_ai_redaction_policy")

    assert payload["message_count"] >= 60000
    assert payload["intent_count"] >= 60000
    assert "OpenAI" in text
    assert "Telegram token" in text
    assert "placeholders" in text
