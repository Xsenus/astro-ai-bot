"""Русский комментарий: модуль `app/services/ai/openai_provider.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import asyncio
import logging
import uuid
from decimal import Decimal
from typing import Any

import httpx

from app.config import settings
from app.services.ai.base import AIGenerationResult, AIProvider, AIReportRequest, AIReportResponse
from app.services.ai.mock_provider import MockAIProvider

logger = logging.getLogger(__name__)


class OpenAIProvider(AIProvider):
    """Русский комментарий: класс `OpenAIProvider` в `app/services/ai/openai_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider_name = "openai"

    def validate_config(self) -> None:
        """Русский комментарий: функция `validate_config` в `app/services/ai/openai_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if settings.allow_live_ai_calls:
            if not settings.openai_api_key:
                raise RuntimeError("OPENAI_API_KEY is required when ALLOW_LIVE_AI_CALLS=true")
            if not settings.openai_model:
                raise RuntimeError("OPENAI_MODEL is required")

    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str) -> Decimal:
        # Operator-configured estimate only. Zero means pricing is not configured.
        """Русский комментарий: функция `estimate_cost` в `app/services/ai/openai_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if not settings.ai_cost_tracking_enabled:
            return Decimal("0")
        input_usd_per_million = settings.ai_input_usd_per_million
        output_usd_per_million = settings.ai_output_usd_per_million
        if input_usd_per_million == 0 and output_usd_per_million == 0:
            return Decimal("0")
        return ((Decimal(input_tokens) * input_usd_per_million) + (Decimal(output_tokens) * output_usd_per_million)) / Decimal(1_000_000)

    async def generate_text(self, system_prompt: str, user_prompt: str, metadata: dict[str, Any] | None = None) -> AIGenerationResult:
        """Русский комментарий: функция `generate_text` в `app/services/ai/openai_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        metadata = metadata or {}
        self.validate_config()
        if not settings.allow_live_ai_calls:
            # Safe disabled mode: no network call, deterministic simulated text.
            simulated = await MockAIProvider().generate_text(system_prompt, user_prompt, metadata=metadata)
            return AIGenerationResult(
                content_text=simulated.content_text,
                model=settings.openai_model,
                provider=self.provider_name,
                input_tokens=simulated.input_tokens,
                output_tokens=simulated.output_tokens,
                cost_estimate=self.estimate_cost(simulated.input_tokens, simulated.output_tokens, settings.openai_model),
                raw_response={"simulated": True, "live_call_allowed": False, "provider": self.provider_name},
                finish_reason="disabled_simulation",
            )

        payload = {
            "model": settings.openai_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": settings.ai_report_temperature,
            "max_tokens": settings.ai_max_output_tokens,
            "store": False,
        }
        client_request_id = str(uuid.uuid4())
        headers = {
            "Authorization": f"Bearer {settings.openai_api_key}",
            "Content-Type": "application/json",
            "X-Client-Request-Id": client_request_id,
        }
        url = f"{settings.openai_base_url}/chat/completions"
        last_error: Exception | None = None
        attempts = max(1, settings.ai_max_retries + 1)
        for attempt in range(attempts):
            try:
                async with httpx.AsyncClient(timeout=float(settings.openai_timeout_seconds)) as client:
                    response = await client.post(url, json=payload, headers=headers)
                    response.raise_for_status()
                    server_request_id = response.headers.get("x-request-id") or response.headers.get("openai-request-id")
                    data = response.json()
                choice = (data.get("choices") or [{}])[0]
                content = ((choice.get("message") or {}).get("content") or "").strip()
                usage = data.get("usage") or {}
                input_tokens = int(usage.get("prompt_tokens") or self.estimate_tokens(system_prompt + user_prompt))
                output_tokens = int(usage.get("completion_tokens") or self.estimate_tokens(content))
                sanitized = {k: v for k, v in data.items() if k not in {"api_key", "headers"}}
                sanitized["client_request_id"] = client_request_id
                if server_request_id:
                    sanitized["server_request_id"] = server_request_id
                return AIGenerationResult(
                    content_text=content,
                    model=data.get("model") or settings.openai_model,
                    provider=self.provider_name,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    cost_estimate=self.estimate_cost(input_tokens, output_tokens, data.get("model") or settings.openai_model),
                    raw_response=sanitized,
                    finish_reason=choice.get("finish_reason") or "stop",
                )
            except Exception as exc:  # noqa: BLE001 - sanitized retry/log path
                last_error = exc
                logger.warning("OpenAI-compatible AI call failed on attempt %s: %s", attempt + 1, exc)
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.2)
        return AIGenerationResult(
            content_text="",
            model=settings.openai_model,
            provider=self.provider_name,
            input_tokens=self.estimate_tokens(system_prompt + user_prompt),
            output_tokens=0,
            cost_estimate=Decimal("0"),
            raw_response={"error": str(last_error) if last_error else "unknown", "client_request_id": locals().get("client_request_id")},
            finish_reason="error",
            error_code="openai_request_failed",
            error_message=str(last_error) if last_error else "OpenAI-compatible request failed",
        )

    async def generate_report(self, request: AIReportRequest) -> AIReportResponse:
        """Русский комментарий: функция `generate_report` в `app/services/ai/openai_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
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
