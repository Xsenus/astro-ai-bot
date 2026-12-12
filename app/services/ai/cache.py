"""Русский комментарий: модуль `app/services/ai/cache.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.ai_cache import AIReportCache
from app.services.astro.ephemeris import DATE_ONLY_MODE, EPHEMERIS_MODE, UNAVAILABLE_MODE


class AIReportCacheService:
    """Русский комментарий: класс `AIReportCacheService` в `app/services/ai/cache.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Privacy-safe application cache for quality-approved report text."""

    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/ai/cache.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    def build_fingerprint(
        self,
        *,
        bot_id: int,
        product_code: str,
        language: str,
        profile: dict[str, Any],
        astro: dict[str, Any],
        prompt_id: int | None,
        prompt_version: str | None,
        system_prompt: str,
        user_prompt: str,
        safety_rules: str | None,
        output_structure: str | None,
        branding: dict[str, Any] | None,
        provider: str,
        model: str | None,
    ) -> str:
        """Русский комментарий: функция `build_fingerprint` в `app/services/ai/cache.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        prompt_digest = hashlib.sha256(
            self._json_bytes(
                {
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "safety_rules": safety_rules,
                    "output_structure": output_structure,
                    "branding": branding or {},
                }
            )
        ).hexdigest()
        material = {
            "strategy_version": settings.ai_strategy_version,
            "bot_id": bot_id,
            "product_code": product_code,
            "language": language,
            "profile": self._normalize(profile),
            "astro": self._compact_astro(astro),
            "prompt_id": prompt_id,
            "prompt_version": prompt_version,
            "prompt_digest": prompt_digest,
            "provider": provider,
            "model": model,
        }
        secret = (settings.secret_key or "development-secret").encode("utf-8")
        return hmac.new(secret, self._json_bytes(material), hashlib.sha256).hexdigest()

    async def get_valid(self, fingerprint: str) -> AIReportCache | None:
        """Русский комментарий: функция `get_valid` в `app/services/ai/cache.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if not settings.ai_cache_enabled:
            return None
        now = datetime.now(UTC)
        result = await self.session.execute(
            select(AIReportCache).where(
                AIReportCache.fingerprint == fingerprint,
                AIReportCache.quality_status == "passed",
            )
        )
        cache = result.scalar_one_or_none()
        if cache is None:
            return None
        expires_at = cache.expires_at
        if expires_at is not None:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if expires_at < now:
                return None
        cache.hit_count = (cache.hit_count or 0) + 1
        await self.session.flush()
        return cache

    async def store_success(
        self,
        *,
        fingerprint: str | None,
        bot_id: int,
        product_code: str,
        language: str,
        provider: str,
        model: str | None,
        prompt_id: int | None,
        prompt_version: str | None,
        content_text: str,
        quality_score: int | None,
        cost_estimate: Decimal | None,
        input_tokens: int | None,
        output_tokens: int | None,
        raw_payload: dict[str, Any] | None,
        ttl_hours: int | None = None,
    ) -> AIReportCache | None:
        """Русский комментарий: функция `store_success` в `app/services/ai/cache.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if not settings.ai_cache_enabled or not fingerprint or not content_text.strip():
            return None
        expires_at = datetime.now(UTC) + timedelta(hours=ttl_hours if ttl_hours is not None else settings.ai_cache_ttl_days * 24)
        existing = await self.get_valid(fingerprint)
        if existing is not None:
            return existing
        cache = AIReportCache(
            bot_id=bot_id,
            fingerprint=fingerprint,
            product_code=product_code,
            language=language or "ru",
            provider=provider,
            model=model,
            prompt_id=prompt_id,
            prompt_version=prompt_version,
            strategy_version=settings.ai_strategy_version,
            content_text=content_text,
            quality_status="passed",
            quality_score=quality_score,
            cost_estimate=cost_estimate,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            raw_payload=self._sanitize_payload(raw_payload or {}),
            expires_at=expires_at,
        )
        try:
            async with self.session.begin_nested():
                self.session.add(cache)
                await self.session.flush()
            return cache
        except IntegrityError:
            result = await self.session.execute(select(AIReportCache).where(AIReportCache.fingerprint == fingerprint))
            return result.scalar_one_or_none()

    def _json_bytes(self, payload: Any) -> bytes:
        """Русский комментарий: функция `_json_bytes` в `app/services/ai/cache.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return json.dumps(self._normalize(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def _normalize(self, payload: Any) -> Any:
        """Русский комментарий: функция `_normalize` в `app/services/ai/cache.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if isinstance(payload, dict):
            return {str(k): self._normalize(v) for k, v in sorted(payload.items(), key=lambda item: str(item[0]))}
        if isinstance(payload, (list, tuple, set)):
            return [self._normalize(item) for item in payload]
        if payload is None or isinstance(payload, (str, int, float, bool)):
            return payload
        if isinstance(payload, Decimal):
            return str(payload)
        if hasattr(payload, "isoformat"):
            return payload.isoformat()
        return str(payload)

    def _compact_astro(self, astro: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: функция `_compact_astro` в `app/services/ai/cache.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        normalized = self._normalize(astro)
        if not isinstance(normalized, dict):
            return {"value": normalized}
        chart = normalized.get("chart") if isinstance(normalized.get("chart"), dict) else normalized
        if normalized.get("calculation_mode") in {EPHEMERIS_MODE, DATE_ONLY_MODE, UNAVAILABLE_MODE}:
            return {
                "mode": normalized.get("calculation_mode"), "source": normalized.get("source"),
                "input": normalized.get("input"), "chart": chart,
                "message": normalized.get("calculation_message"),
                "solar_return": normalized.get("solar_return"), "transits": normalized.get("transits"),
                "transit_calendar": normalized.get("transit_calendar"),
            }
        return {
            "input": normalized.get("input"),
            "chart": {
                "sun_sign": chart.get("sun_sign"),
                "moon_sign": chart.get("moon_sign"),
                "ascendant": chart.get("ascendant"),
                "dominant_element": chart.get("dominant_element"),
                "dominant_modality": chart.get("dominant_modality"),
            },
            "interpretation_context": normalized.get("interpretation_context"),
        }

    def _sanitize_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: функция `_sanitize_payload` в `app/services/ai/cache.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        blocked = {"api_key", "authorization", "headers", "prompt_input", "prompt_output"}
        result: dict[str, Any] = {}
        for key, value in payload.items():
            key_str = str(key)
            if key_str.lower() in blocked or "token" in key_str.lower() or "secret" in key_str.lower():
                continue
            result[key_str] = self._normalize(value)
        return result
