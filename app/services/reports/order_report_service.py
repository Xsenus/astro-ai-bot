"""Русский комментарий: модуль `app/services/reports/order_report_service.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.localization import locale
from app.services.reports.international import edition, edition_text
from app.services.astro.ephemeris import birth_profile_context
from app.services.reports.catalog import PAIR_PRODUCT
from app.models.order import Order
from app.models.report import AIGeneration, Report
from app.repositories.bots import BotRepository
from app.repositories.orders import OrderRepository
from app.repositories.reports import ReportRepository
from app.services.ai.report_generator import ReportGenerator
from app.services.ai.cache import AIReportCacheService
from app.services.reports.career import CAREER_PRODUCT, CAREER_TITLE
from app.services.reports.order_history import (
    CLOSED_ORDER_STATUSES, QUEUED_REPORT, REPORT_NEEDS_HELP, RETRYABLE_REPORT,
    can_rebuild_unavailable_pdf, can_restore_pdf, can_resume_generation, existing_report_pdf,
)
from app.services.reports.quality_checker import QualityCheckResult, ReportQualityChecker
from app.services.reports.renderer import ReportRenderer
from app.services.reports.practice_links import report_practice_link
from app.services.reports.snapshot import pair_report_snapshot

logger = logging.getLogger(__name__)


class ReportGenerationError(RuntimeError):
    """Русский комментарий: класс `ReportGenerationError` в `app/services/reports/order_report_service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


REPORT_TITLES: dict[str, str] = {
    "free_mini_report": "Бесплатный мини-разбор",
    "finance_report": "Персональный финансовый отчёт",
    CAREER_PRODUCT: CAREER_TITLE,
    "relationship_report": "Персональный отчёт об отношениях",
    "child_report": "Детский гороскоп",
    "solar_year_report": "Соляр на год",
    "vip_all_reports": "VIP-пакет персональных отчётов",
}


class OrderReportService:
    """Русский комментарий: класс `OrderReportService` в `app/services/reports/order_report_service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Create full report records and PDFs for paid/free orders.

    The service is intentionally idempotent: a second call for the same order returns
    the existing ready report and does not create a duplicate row.
    """

    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/reports/order_report_service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session
        self.orders = OrderRepository(session)
        self.reports = ReportRepository(session)
        self.bots = BotRepository(session)
        self.quality_checker = ReportQualityChecker()

    async def generate_for_order(self, order_id: int, *, create_pdf: bool = True) -> Report:
        """Русский комментарий: функция `generate_for_order` в `app/services/reports/order_report_service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        order = await self.orders.get_with_details(order_id)
        if order is None:
            raise ReportGenerationError("Order not found")
        return await self.generate(order=order, create_pdf=create_pdf)

    async def restore_paid_pdf(self, *, order_id: int, bot_id: int, user_id: int) -> Report | None:
        """Повторно собирает PDF оплаченного заказа под блокировкой заказа."""
        order = await self.orders.get_with_details(order_id, for_update=True, bot_id=bot_id, user_id=user_id)
        if order is None or order.user is None or order.user.is_anonymized or order.amount <= 0:
            return None
        if order.status in CLOSED_ORDER_STATUSES or not any(
            payment.bot_id == bot_id and payment.status == "succeeded" for payment in order.payments
        ):
            raise ReportGenerationError("PDF доступен после подтверждения оплаты действующего заказа.")
        report = next((item for item in order.reports if item.bot_id == bot_id and item.user_id == user_id), None)
        if report and report.status == "ready" and existing_report_pdf(report.pdf_file_path):
            return report
        if report is None or not can_rebuild_unavailable_pdf(
            report.status, report.quality_status, bool(report.content_text and report.content_text.strip()),
        ):
            raise ReportGenerationError("Для этого заказа пока нет проверенного текста. Обнови статус заказа.")
        bot = await self.bots.get(bot_id)
        if bot is None:
            raise ReportGenerationError("Витрина пока недоступна.")
        return await self._rerender_pdf_from_saved_text(order=order, report=report, bot=bot)

    async def enqueue_paid_report(self, order: Order, *, queue_for_telegram: bool) -> Report:
        """Создаёт заявку на отчёт под блокировкой заказа до сохранения квитанции."""
        report = await self.reports.get_by_order(order.id, bot_id=order.bot_id)
        if report is None:
            report = Report(
                order_id=order.id, bot_id=order.bot_id, user_id=order.user_id,
                product_code=order.product.code, title=order.product.title, status=QUEUED_REPORT,
                content_text="", telegram_pdf_delivery="pending" if queue_for_telegram and not order.web_payment_method else None,
            )
            self.session.add(report)
            await self.session.flush()
        return report

    async def finish_paid_report(
        self, *, order_id: int, bot_id: int, user_id: int, buyer_retry: bool = False,
    ) -> Report | None:
        """Готовит отчёт по уже сохранённой квитанции и сохраняет ошибку отдельно от оплаты."""
        order = await self.orders.get_with_details(order_id, for_update=True, bot_id=bot_id, user_id=user_id)
        if order is None or order.user is None or order.user.is_anonymized or order.amount <= 0:
            return None
        paid = any(payment.bot_id == bot_id and payment.status == "succeeded" for payment in order.payments)
        if not paid or order.status in CLOSED_ORDER_STATUSES:
            if buyer_retry:
                raise ReportGenerationError("Отчёт доступен после подтверждения оплаты действующего заказа.")
            return None
        report = await self.reports.get_by_order(order_id, bot_id=bot_id)
        if report and report.status == "ready" and report.pdf_file_path:
            return report
        if buyer_retry:
            if not can_resume_generation(order.status, report.status if report else None, order.paid_at or order.created_at):
                raise ReportGenerationError("Обнови статус заказа. Если нужна помощь, укажи номер заказа в поддержке.")
        elif report and report.status not in {"pending", QUEUED_REPORT}:
            if report.status == "ready" or can_restore_pdf(report.status, report.quality_status, bool(report.content_text)):
                return await self.generate(order=order)
            return report
        if report is None:
            report = await self.enqueue_paid_report(order, queue_for_telegram=False)
        report.updated_at = datetime.now(UTC)
        await self.session.flush()
        try:
            async with self.session.begin_nested():
                return await self.generate(order=order)
        except Exception as exc:  # noqa: BLE001 - the settled receipt survives a failed report attempt
            await self.session.refresh(report)
            report.status = REPORT_NEEDS_HELP if buyer_retry else RETRYABLE_REPORT
            await self.session.flush()
            logger.error("Paid report preparation failed order_id=%s error_type=%s", order_id, type(exc).__name__)
            return report

    async def generate(self, *, order: Order, create_pdf: bool = True) -> Report:
        # Always reload with eager relationships. In async SQLAlchemy, touching an
        # unloaded relationship property directly can trigger a lazy load outside
        # greenlet context and raise MissingGreenlet.
        """Русский комментарий: функция `generate` в `app/services/reports/order_report_service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        # Разные записи об оплате и ручные запуски могут относиться к одному заказу.
        order = await self.orders.get_with_details(order.id, for_update=True) or order
        if order.product is None:
            raise ReportGenerationError("Order product not found")
        if order.user is None:
            raise ReportGenerationError("Order user not found")
        if order.user.is_anonymized:
            raise ReportGenerationError("Данные для отчёта удалены.")
        if order.status == "refunded":
            raise ReportGenerationError("Платёж возвращён.")

        existing = await self.reports.get_by_order(order.id, bot_id=order.bot_id)
        if existing:
            if existing.status == "ready" and (not create_pdf or existing.pdf_file_path):
                await self._mark_order_completed(order)
                return existing
            if existing.status in {"generating", "failed_quality_check"}:
                return existing
            if create_pdf and can_restore_pdf(existing.status, existing.quality_status, bool(existing.content_text)):
                bot = await self.bots.get(order.bot_id)
                if bot is None:
                    raise ReportGenerationError("Bot not found")
                return await self._rerender_pdf_from_saved_text(order=order, report=existing, bot=bot)

        bot = await self.bots.get(order.bot_id)
        if bot is None:
            raise ReportGenerationError("Bot not found")

        product_code = order.product.code
        profile_payload = self._profile_payload(order)
        partner = order.partner_profile if product_code == PAIR_PRODUCT else None
        title = "Парный отчёт об отношениях" if partner else REPORT_TITLES.get(product_code, order.product.title)

        if existing is None:
            report = Report(
                bot_id=order.bot_id,
                order_id=order.id,
                user_id=order.user_id,
                product_code=product_code,
                status="generating",
                title=title,
                content_text="",
            )
            self.session.add(report)
            await self.session.flush()
        else:
            report = existing
            report.status = "generating"
            report.title = title
            report.pdf_file_path = None if create_pdf else report.pdf_file_path
            await self.session.flush()

        response = await ReportGenerator(self.session).generate(
            bot_id=order.bot_id,
            product_code=product_code,
            language=getattr(bot, "default_language", "ru") or "ru",
            profile=profile_payload,
            **({"require_ephemeris": True} if partner else {}),
            **({"finance_focus": order.finance_focus} if order.finance_focus else {}),
            **({"finance_trial": order.finance_trial} if order.finance_trial else {}),
            **({"child_focus": order.child_focus} if order.child_focus else {}),
        )
        report.content_text = response.text
        report.chart_data = response.chart_data
        pair_data = (
            await asyncio.to_thread(
                pair_report_snapshot, response.chart_data or {}, profile_payload, birth_profile_context(partner),
            )
            if partner is not None else None
        )
        if pair_data:
            report.chart_data = pair_data
        report.ai_model = response.model
        report.prompt_version = response.prompt_version or report.prompt_version or "v1"

        quality = self.quality_checker.check(
            text=response.text,
            product_code=product_code,
            user_name=profile_payload.get("name"),
        )
        if partner is not None and not pair_data:
            quality = QualityCheckResult(
                passed=False, score=0, warnings=quality.warnings,
                errors=[*quality.errors, "Для парного разбора нужны две рассчитываемые анкеты."],
            )
        report.quality_status = "passed" if quality.passed else "failed"
        report.quality_score = quality.score
        report.quality_warnings = quality.warnings
        report.quality_errors = quality.errors

        self.session.add(
            AIGeneration(
                bot_id=order.bot_id,
                report_id=report.id,
                order_id=order.id,
                provider=response.provider,
                model=response.model,
                status="succeeded" if quality.passed else "failed_quality_check",
                generation_source=response.generation_source or response.provider,
                cache_fingerprint=response.cache_fingerprint,
                cached_input_tokens=response.cached_input_tokens,
                prompt_id=response.prompt_id,
                prompt_code=product_code,
                prompt_type=product_code,
                prompt_version=report.prompt_version,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                cost_estimate=response.cost_estimate,
                prompt_input=response.prompt_input,
                prompt_output=response.prompt_output,
                quality_score=quality.score,
                quality_warnings=quality.warnings,
                quality_errors=quality.errors,
                input_payload=self._generation_input_payload(profile_payload, product_code),
                output_text=response.text,
                raw_payload=response.raw_payload,
            )
        )
        await self.session.flush()

        if not quality.passed:
            logger.warning(
                "Report failed quality check: report_id=%s order_id=%s errors=%s",
                report.id,
                order.id,
                quality.errors,
            )
            report.status = "failed_quality_check"
            order.status = "failed_quality_check"
            await self.session.flush()
            return report

        await AIReportCacheService(self.session).store_success(
            fingerprint=response.cache_fingerprint,
            bot_id=order.bot_id,
            product_code=product_code,
            language=getattr(bot, "default_language", "ru") or "ru",
            provider=response.provider,
            model=response.model,
            prompt_id=response.prompt_id,
            prompt_version=response.prompt_version,
            content_text=response.text,
            quality_score=quality.score,
            cost_estimate=response.cost_estimate,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            raw_payload=response.raw_payload,
            ttl_hours=settings.ai_fallback_cache_ttl_hours if response.generation_source == "local_fallback" else None,
        )

        code = locale(getattr(order, "report_language", None))
        if code != "ru":
            book = edition(code, product_code, report.chart_data or {})
            report.chart_data = {**(report.chart_data or {}), "edition": book}
            report.title = book["title"]
            report.content_text = edition_text(book)

        if create_pdf:
            try:
                report_settings = await self.bots.get_report_setting(order.bot_id)
                path = await ReportRenderer().render_pdf(
                    bot=bot,
                    product_code=product_code,
                    title=report.title,
                    content_text=report.content_text,
                    profile={**profile_payload, "partner_name": partner.name} if partner else profile_payload,
                    chart_data=report.chart_data,
                    report_id=report.id,
                    report_settings=report_settings,
                    visual_theme=order.cover_theme,
                    practice_link=report_practice_link(bot, order, report.id),
                )
                if not Path(path).exists():
                    raise ReportGenerationError(f"PDF path was not created: {path}")
                report.pdf_file_path = str(path)
            except Exception as exc:  # noqa: BLE001 - keep order traceable on PDF failure
                logger.exception("PDF generation failed for order_id=%s report_id=%s: %s", order.id, report.id, exc)
                report.status = "pdf_failed"
                order.status = "pdf_failed"
                await self.session.flush()
                return report

        report.status = "ready"
        await self._mark_order_completed(order)
        await self.session.flush()
        logger.info("Report generated: report_id=%s order_id=%s bot_id=%s", report.id, order.id, order.bot_id)
        return report


    async def _rerender_pdf_from_saved_text(self, *, order: Order, report: Report, bot: Any) -> Report:
        """Русский комментарий: функция `_rerender_pdf_from_saved_text` в `app/services/reports/order_report_service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if order.product is None:
            raise ReportGenerationError("Order product not found")
        title = report.title or REPORT_TITLES.get(order.product.code, order.product.title)
        profile_payload = self._profile_payload(order)
        if order.partner_profile and report.chart_data and report.chart_data.get("comparison"):
            profile_payload["partner_name"] = order.partner_profile.name
        was_ready = report.status == "ready"
        try:
            report_settings = await self.bots.get_report_setting(order.bot_id)
            path = await ReportRenderer().render_pdf(
                bot=bot,
                product_code=order.product.code,
                title=title,
                content_text=report.content_text or "",
                profile=profile_payload,
                chart_data=report.chart_data,
                report_id=report.id,
                report_settings=report_settings,
                visual_theme=order.cover_theme,
                practice_link=report_practice_link(bot, order, report.id),
                generated_at=order.completed_at or report.created_at,
            )
            if existing_report_pdf(path) is None:
                raise ReportGenerationError(f"PDF path was not created: {path}")
            report.pdf_file_path = str(path)
            report.status = "ready"
            await self._mark_order_completed(order)
            await self.session.flush()
            return report
        except Exception as exc:  # noqa: BLE001
            logger.exception("PDF re-render failed for order_id=%s report_id=%s: %s", order.id, report.id, exc)
            if not was_ready:
                report.status = "pdf_failed"
                order.status = "pdf_failed"
                await self.session.flush()
            return report

    async def _mark_order_completed(self, order: Order) -> None:
        """Русский комментарий: функция `_mark_order_completed` в `app/services/reports/order_report_service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if order.status != "completed":
            if order.paid_at is None and order.amount == 0:
                order.paid_at = datetime.now(UTC)
            order.status = "completed"
            order.completed_at = datetime.now(UTC)
            await self.session.flush()

    def _profile_payload(self, order: Order) -> dict[str, Any]:
        """Русский комментарий: функция `_profile_payload` в `app/services/reports/order_report_service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        profile = order.birth_profile
        if profile is None:
            return {
                "name": order.user.first_name or order.user.username or "Клиент",
                "birth_date": None,
                "birth_time": None,
                "birth_city": None,
                "timezone": "UTC",
            }
        return {
            "name": profile.name,
            **birth_profile_context(profile),
            "timezone": profile.timezone or "UTC",
            **({"solar_options": order.solar_options} if order.solar_options else {}),
        }


    def _generation_input_payload(self, profile_payload: dict[str, Any], product_code: str) -> dict[str, Any]:
        """Русский комментарий: функция `_generation_input_payload` в `app/services/reports/order_report_service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        payload: dict[str, Any] = {"product_code": product_code, "profile_stored": settings.ai_store_prompt_payloads}
        if settings.ai_store_prompt_payloads:
            payload["profile"] = self._jsonable(profile_payload)
        return payload

    def _jsonable(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: функция `_jsonable` в `app/services/reports/order_report_service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result: dict[str, Any] = {}
        for key, value in payload.items():
            if value is None:
                result[key] = None
            elif hasattr(value, "isoformat"):
                result[key] = value.isoformat()
            elif isinstance(value, Path):
                result[key] = str(value)
            else:
                result[key] = str(value) if key in {"latitude", "longitude"} else value
        return result
