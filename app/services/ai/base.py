"""Русский комментарий: модуль `app/services/ai/base.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class AIReportRequest:
    """Русский комментарий: класс `AIReportRequest` в `app/services/ai/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot_id: int
    product_code: str
    language: str
    prompt: str
    context: dict[str, Any]
    system_prompt: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AIGenerationResult:
    """Русский комментарий: класс `AIGenerationResult` в `app/services/ai/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    content_text: str
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    cost_estimate: Decimal = Decimal("0")
    raw_response: dict[str, Any] | None = None
    finish_reason: str | None = "stop"
    error_code: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class AIReportResponse:
    """Русский комментарий: класс `AIReportResponse` в `app/services/ai/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    text: str
    model: str
    provider: str
    raw_payload: dict[str, Any] | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    cost_estimate: Decimal = Decimal("0")
    finish_reason: str | None = "stop"
    error_code: str | None = None
    error_message: str | None = None
    prompt_id: int | None = None
    prompt_version: str | None = None
    prompt_input: str | None = None
    prompt_output: str | None = None
    generation_source: str | None = None
    cache_fingerprint: str | None = None
    chart_data: dict[str, Any] | None = None

    @property
    def content_text(self) -> str:
        """Русский комментарий: функция `content_text` в `app/services/ai/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self.text


class AIProvider(ABC):
    """Русский комментарий: класс `AIProvider` в `app/services/ai/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider_name: str

    @abstractmethod
    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        metadata: dict[str, Any] | None = None,
    ) -> AIGenerationResult:
        """Русский комментарий: функция `generate_text` в `app/services/ai/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raise NotImplementedError

    def estimate_tokens(self, text: str) -> int:
        # Approximation suitable for cost logging in MVP and tests.
        """Русский комментарий: функция `estimate_tokens` в `app/services/ai/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return max(1, len((text or "").encode("utf-8")) // 4)

    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str) -> Decimal:
        # Conservative default. Concrete providers can override this.
        """Русский комментарий: функция `estimate_cost` в `app/services/ai/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return Decimal("0")

    def validate_config(self) -> None:
        """Русский комментарий: функция `validate_config` в `app/services/ai/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return None

    async def generate_report(self, request: AIReportRequest) -> AIReportResponse:
        """Русский комментарий: функция `generate_report` в `app/services/ai/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.generate_text(
            request.system_prompt,
            request.prompt,
            metadata={**request.metadata, "bot_id": request.bot_id, "product_code": request.product_code, "context": request.context},
        )
        return AIReportResponse(
            text=result.content_text,
            model=result.model,
            provider=result.provider,
            raw_payload=result.raw_response,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_estimate=result.cost_estimate,
            finish_reason=result.finish_reason,
            error_code=result.error_code,
            error_message=result.error_message,
            prompt_input=request.prompt,
            prompt_output=result.content_text,
        )
