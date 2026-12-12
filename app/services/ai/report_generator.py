"""Русский комментарий: модуль `app/services/ai/report_generator.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.repositories.bots import BotRepository
from app.services.ai.base import AIReportRequest, AIReportResponse
from app.services.ai.cache import AIReportCacheService
from app.services.ai.decision import AIExecutionContext, AIExecutionDecision, AIExecutionDecisionService
from app.services.ai.mock_provider import MockAIProvider, PRODUCT_TITLES
from app.services.ai.openai_provider import OpenAIProvider
from app.services.astro.calculator import MVPAstroCalculator
from app.services.astro.ephemeris import natal_ephemeris
from app.services.prompts.service import PromptService
from app.services.reports.calculation_facts import with_report_text_origin
from app.services.reports.quality_checker import calculated_references, resolve_calculated_references
from app.services.reports.snapshot import report_snapshot
from app.services.reports.themes import DEFAULT_DISCLAIMER
from app.services.settings.report_settings import ReportSettingsService


class ReportGenerator:
    """Русский комментарий: класс `ReportGenerator` в `app/services/ai/report_generator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/ai/report_generator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session
        self.astro_calculator = MVPAstroCalculator()

    def get_provider_decision(self, product_code: str, *, operation: str = "generate") -> tuple[object, AIExecutionDecision]:
        """Русский комментарий: выбрать provider через единый fail-closed decision engine."""

        decision = AIExecutionDecisionService().decide(
            AIExecutionContext.from_settings(product_code=product_code, operation=operation)
        )
        if decision.should_call_external_ai:
            return OpenAIProvider(), decision
        return MockAIProvider(), decision

    def get_provider(self, product_code: str):
        """Русский комментарий: совместимый wrapper для старых тестов и кода."""

        provider, decision = self.get_provider_decision(product_code)
        return provider, decision.generation_source

    async def generate(
        self, *, bot_id: int, product_code: str, language: str, profile: dict[str, Any],
        require_ephemeris: bool = False,
        finance_focus: str | None = None,
        finance_trial: dict | None = None,
        child_focus: str | None = None,
        reference_at: datetime | None = None,
    ) -> AIReportResponse:
        """Русский комментарий: функция `generate` в `app/services/ai/report_generator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        reference = reference_at or datetime.now(UTC)
        if reference.tzinfo is None:
            reference = reference.replace(tzinfo=UTC)
        prompt_service = PromptService(self.session)
        resolved_prompt = await prompt_service.resolve_prompt(code=product_code, bot_id=bot_id)
        use_ephemeris = require_ephemeris or settings.astro_ephemeris_enabled or bool(profile.get("solar_options"))
        if use_ephemeris:
            astro_payload = await asyncio.to_thread(
                natal_ephemeris, profile, product_code=product_code, reference_at=reference,
                include_birth_time_comparison=product_code != "free_mini_report",
            )
        else:
            astro_payload = await self.astro_calculator.build_report_context(profile, product_code)
        chart_data = report_snapshot(
            astro_payload, profile, product_code=product_code, finance_focus=finance_focus, child_focus=child_focus,
            now=reference, finance_trial=finance_trial,
        )
        # Календарь и проверка времени берутся из снимка при вёрстке отчёта.
        astro_payload.pop("finance_calendar", None)
        astro_payload.pop("birth_time_comparison", None)
        if finance_trial and chart_data and chart_data.get("finance_worksheet"):
            astro_payload["continued_finance_exercise"] = {
                "title": finance_trial["step"]["title"], "topic": chart_data["finance_worksheet"]["label"],
            }
        provider, generation_source = self.get_provider(product_code)
        verify_calculations = use_ephemeris and generation_source == "external_provider"
        references = calculated_references(chart_data) if verify_calculations else {}
        system_prompt = resolved_prompt.system_prompt
        if product_code == "free_mini_report":
            system_prompt += (
                "\nВ мини-разборе задай три вопроса о выборе приоритета, привычных условиях и ясности задачи. "
                "Свяжи их с Солнцем, Луной и Меркурием при наличии этих точек в расчёте. При пропуске задай обычный вопрос. "
                "Под заголовком «Проба на 7 дней» предложи две похожие задачи. Первую начни привычным способом, "
                "во второй предложи конкретный способ начала по Марсу или Солнцу, если эти положения доступны. "
                "В обеих задачах сравни время до первого действия и результат первых десяти минут. "
                "Кратко объясни, какая задача решается в каждом из упомянутых полных отчётов."
            )
        if use_ephemeris:
            system_prompt += (
                "\nВ astro_json переданы рассчитанные положения и, когда они доступны, дома, аспекты, транзиты "
                "и солнечное возвращение. Используй только переданные данные и прямо отмечай пропуски. "
            )
            if not verify_calculations:
                system_prompt += (
                    "Если для соляра передан город, укажи именно выбранный город и часовой пояс. "
                    "Если есть transit_calendar, покажи даты событий по кварталам и сохрани их часовой пояс. "
                    "В персональной главе называй небесное тело, знак и дом или аспект ровно как в расчёте, "
                    "затем предлагай проверяемое упражнение по теме. "
                )
            system_prompt += (
                "Различай карту рождения и карту соляра. "
                "Упражнения формулируй как вопросы для наблюдения и действия с критерием проверки. "
                "В VIP включай финансы, отношения и соляр одной анкеты; детский разбор для неё не создавай."
            )
        if verify_calculations:
            system_prompt += (
                "\nПиши пояснения и упражнения. Сервер сам приложит позиции, дома, углы, календарь, "
                "город и момент соляра. Ссылайся на каждую исходную карту только точными метками вида [[ключ]] "
                "из справочника ниже. При наличии соляра укажи хотя бы одну ссылку на него, а для VIP также одну "
                "ссылку на карту рождения. В остальных программах при наличии карты рождения используй её ссылку. "
                "Ставь метку после отдельной вводной фразы, например «Основа упражнения: [[ключ]].» "
                "Не печатай знаки, номера домов, аспекты, градусы, календарные даты и время самостоятельно. "
                "Для упражнения используй относительные сроки. При пустом справочнике оставь пояснения без меток. "
                "\nСправочник рассчитанных ссылок: " + json.dumps(references, ensure_ascii=False)
            )
        if chart_data and chart_data.get("child_observations"):
            system_prompt += (
                "\nДетский отчёт адресован взрослому. Практический лист на неделю прикладывается отдельно. "
                "Описывай наблюдаемые действия и признаки. План эксперимента и частоту записей задаёт лист."
            )
        if "continued_finance_exercise" in astro_payload:
            system_prompt += (
                "\nПользователь продолжает финансовое упражнение из сохранённой пробы. "
                "Опирайся на тему continued_finance_exercise в практических советах. "
                "Используй только текущий расчёт для астрономических пояснений."
            )
        bot = await BotRepository(self.session).get(bot_id)
        report_settings = await ReportSettingsService(self.session).get_or_create(bot_id)
        product_title = PRODUCT_TITLES.get(product_code, product_code.replace("_", " "))
        birth_profile = self._birth_profile_text(profile)
        report_style = {
            "brand_name": getattr(bot, "brand_name", "ASTRO AI") if bot else "ASTRO AI",
            "primary_color": getattr(report_settings, "primary_color", "#7C3AED"),
            "secondary_color": getattr(report_settings, "secondary_color", "#F5D0FE"),
            "tone": "мягкий уверенный, без фатализма",
        }
        template_values = {
            "name": profile.get("name") or "Гость",
            "birth_profile": birth_profile,
            "product_title": product_title,
            "product_code": product_code,
            "astro_json": json.dumps(astro_payload, ensure_ascii=False, default=str, indent=2),
            "report_style": json.dumps(report_style, ensure_ascii=False),
            "language": language or "ru",
            "disclaimers": getattr(report_settings, "disclaimer_text", None) or DEFAULT_DISCLAIMER,
            "safety_rules": resolved_prompt.safety_rules,
            "output_structure": resolved_prompt.output_structure,
            "profile": profile,
            "astro": astro_payload,
        }
        rendered_prompt = prompt_service.render_user_prompt(resolved_prompt.user_prompt_template, template_values)
        ai_decision = AIExecutionDecisionService().decide(AIExecutionContext.from_settings(product_code=product_code))
        if generation_source != ai_decision.generation_source:
            # Русский комментарий: старые тесты и внешние расширения могли monkeypatch-ить
            # get_provider напрямую. Сохраняем совместимость и всё равно пишем safe metadata.
            ai_decision = AIExecutionDecision(
                should_call_external_ai=generation_source == "external_provider",
                generation_source=generation_source,
                provider_kind=getattr(provider, "provider_name", generation_source),
                reason_codes=("legacy_get_provider_override",),
                cost_risk="bounded_external_request" if generation_source == "external_provider" else "local_only",
                recommended_action="use_provider_returned_by_compatible_get_provider",
            )
        model = getattr(provider, "model", None) or getattr(settings, "openai_model", "")
        cache_service = AIReportCacheService(self.session)
        fingerprint = cache_service.build_fingerprint(
            bot_id=bot_id,
            product_code=product_code,
            language=language or "ru",
            profile=profile,
            astro=astro_payload,
            prompt_id=resolved_prompt.prompt_id,
            prompt_version=resolved_prompt.version,
            system_prompt=system_prompt,
            user_prompt=rendered_prompt,
            safety_rules=resolved_prompt.safety_rules,
            output_structure=resolved_prompt.output_structure,
            branding=report_style,
            provider=provider.provider_name,
            model=model,
        )
        cached = await cache_service.get_valid(fingerprint)
        if cached is not None:
            return AIReportResponse(
                text=cached.content_text,
                model=cached.model or model,
                provider="application_cache",
                raw_payload={
                    "generation_source": "application_cache",
                    "cache_hit": True,
                    "cache_fingerprint": fingerprint,
                    "cached_provider": cached.provider,
                    "hit_count": cached.hit_count,
                    "product_code": product_code,
                    "prompt_source": resolved_prompt.source,
                    "ai_decision": ai_decision.to_dict(),
                },
                input_tokens=0,
                output_tokens=0,
                cached_input_tokens=cached.input_tokens or 0,
                cost_estimate=cached.cost_estimate or Decimal("0"),
                finish_reason="cache_hit",
                prompt_id=resolved_prompt.prompt_id,
                prompt_version=resolved_prompt.version,
                prompt_input=None if not settings.ai_store_prompt_payloads else rendered_prompt,
                prompt_output=None if not settings.ai_store_prompt_payloads else cached.content_text,
                generation_source="application_cache",
                cache_fingerprint=fingerprint,
                chart_data=with_report_text_origin(chart_data, cached.provider, cached.raw_payload),
            )

        response = await provider.generate_report(
            AIReportRequest(
                bot_id=bot_id,
                product_code=product_code,
                language=language,
                prompt=rendered_prompt,
                system_prompt=system_prompt,
                context={"profile": profile, "astro": astro_payload, "product_title": product_title},
                metadata={
                    "prompt_id": resolved_prompt.prompt_id,
                    "prompt_version": resolved_prompt.version,
                    "prompt_source": resolved_prompt.source,
                    "product_title": product_title,
                    "profile": profile,
                    "astro": astro_payload,
                },
            )
        )
        calculation_error = None
        if verify_calculations and not response.error_code and response.text.strip():
            text, calculation_error = resolve_calculated_references(response.text, references, product_code)
            if not calculation_error:
                details = MockAIProvider().calculation_details(product_code, astro_payload)
                response = replace(response, text="\n\n".join(part for part in (text.strip(), details) if part))

        if generation_source == "external_provider" and (response.error_code or not response.text.strip() or calculation_error):
            fallback = await MockAIProvider().generate_report(
                AIReportRequest(
                    bot_id=bot_id,
                    product_code=product_code,
                    language=language,
                    prompt=rendered_prompt,
                    system_prompt=system_prompt,
                    context={"profile": profile, "astro": astro_payload, "product_title": product_title},
                    metadata={"prompt_source": resolved_prompt.source, "fallback_after_provider": response.provider},
                )
            )
            response = AIReportResponse(
                text=fallback.text,
                model=fallback.model,
                provider=fallback.provider,
                raw_payload={
                    "generation_source": "local_fallback",
                    "external_error_code": response.error_code,
                    "external_error_message": response.error_message,
                    **({"calculation_reference_error": calculation_error} if calculation_error else {}),
                    "external_raw": self._safe_external_metadata(response.raw_payload or {}),
                    "fallback_raw": fallback.raw_payload,
                },
                input_tokens=fallback.input_tokens,
                output_tokens=fallback.output_tokens,
                cost_estimate=fallback.cost_estimate,
                finish_reason="local_fallback",
                prompt_id=resolved_prompt.prompt_id,
                prompt_version=resolved_prompt.version,
                prompt_input=None if not settings.ai_store_prompt_payloads else rendered_prompt,
                prompt_output=None if not settings.ai_store_prompt_payloads else fallback.text,
                generation_source="local_fallback",
                cache_fingerprint=fingerprint,
            )
            generation_source = "local_fallback"

        raw_payload = {
            **(response.raw_payload or {}),
            "prompt_source": resolved_prompt.source,
            "product_code": product_code,
            "generation_source": response.generation_source or generation_source,
            "cache_fingerprint": fingerprint,
            "ai_decision": ai_decision.to_dict(),
        }
        if settings.ai_store_prompt_payloads:
            prompt_input = response.prompt_input or rendered_prompt
            prompt_output = response.prompt_output or response.text
        else:
            prompt_input = None
            prompt_output = None
        return AIReportResponse(
            text=response.text,
            model=response.model,
            provider=response.provider,
            raw_payload=raw_payload,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            cached_input_tokens=response.cached_input_tokens,
            cost_estimate=response.cost_estimate,
            finish_reason=response.finish_reason,
            error_code=response.error_code,
            error_message=response.error_message,
            prompt_id=resolved_prompt.prompt_id,
            prompt_version=resolved_prompt.version,
            prompt_input=prompt_input,
            prompt_output=prompt_output,
            generation_source=response.generation_source or generation_source,
            cache_fingerprint=fingerprint,
            chart_data=with_report_text_origin(chart_data, response.provider, raw_payload),
        )

    def _birth_profile_text(self, profile: dict[str, Any]) -> str:
        """Русский комментарий: функция `_birth_profile_text` в `app/services/ai/report_generator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        parts = [
            f"имя: {profile.get('name') or '—'}",
            f"дата рождения: {profile.get('birth_date') or '—'}",
            f"время рождения: {profile.get('birth_time') or '—'}",
            f"город рождения: {profile.get('birth_city') or '—'}",
            f"timezone: {profile.get('timezone') or 'UTC'}",
        ]
        return "; ".join(parts)

    def _safe_external_metadata(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: функция `_safe_external_metadata` в `app/services/ai/report_generator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        allowed = {"client_request_id", "server_request_id", "error", "finish_reason"}
        return {key: value for key, value in payload.items() if key in allowed}
