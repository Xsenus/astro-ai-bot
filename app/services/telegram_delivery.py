"""Русский комментарий: модуль `app/services/telegram_delivery.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError, TelegramRetryAfter
from aiogram.types import InlineKeyboardMarkup
from aiohttp import ClientConnectorError, ClientSSLError
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models.admin_log import AdminLog
from app.models.bot import Bot
from app.models.order import Order
from app.models.report import Report
from app.models.user import User
from app.repositories.bots import BotRepository
from app.repositories.reports import ReportRepository
from app.services.ai.redaction import AITextRedactor
from app.services.bots.token_crypto import TokenCrypto
from app.services.telegram.api_session import telegram_session_options
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram.report_actions import report_delivery_keyboard

logger = logging.getLogger(__name__)
PDF_RETRY_DELAYS = (30, 120, 600)
PDF_DELIVERY_INTERVAL = 30
PDF_DELIVERY_BATCH_SIZE = 8


def _delivery_error(exc: Exception, token: str | None) -> str:
    """Убирает токен до обрезки и скрывает персональные данные в сообщении администратору."""
    raw = str(exc)
    if token:
        raw = raw.replace(token, "[скрыто]")
    return AITextRedactor().redact_text(raw).redacted_text


def _pending_paid_pdfs(now: datetime):
    """Возвращает готовую очередь с наступившим сроком отправки."""
    return (
        Report.telegram_pdf_delivery == "pending", Report.status == "ready",
        Report.pdf_file_path != "", Report.order.has(Order.status == "completed"),
        Report.telegram_pdf_attempt_count <= len(PDF_RETRY_DELAYS),
        or_(Report.telegram_pdf_retry_at.is_(None), Report.telegram_pdf_retry_at <= now),
    )


def _failed_to_connect(error: Exception) -> bool:
    """Отличает сбой до установления соединения от потери ответа после запроса."""
    original = getattr(error, "original", None) or error.__cause__ or error
    return isinstance(original, ClientConnectorError) and not isinstance(original, ClientSSLError)


@dataclass(frozen=True)
class TelegramDeliveryResult:
    """Русский комментарий: класс `TelegramDeliveryResult` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    ok: bool
    simulated: bool = False
    message: str = "ok"
    bot_id: int | None = None
    telegram_id: int | None = None
    report_id: int | None = None
    order_id: int | None = None
    retryable_before_send: bool = False
    retry_after_seconds: int | None = None
    waiting_for_delivery: bool = False


async def run_telegram_pdf_delivery(sessions: async_sessionmaker[AsyncSession], stop: asyncio.Event | None = None) -> None:
    """Проверяет очередь документов при запуске и затем по расписанию."""
    logger.info("Telegram PDF delivery worker started")
    from app.rolling import pause

    while stop is None or not stop.is_set():
        async with sessions() as session:
            await TelegramDeliveryService(session).recover_pending_pdfs()
        await pause(PDF_DELIVERY_INTERVAL, stop)


class TelegramDeliveryService:
    """Русский комментарий: класс `TelegramDeliveryService` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Best-effort Telegram delivery that never breaks payment/report flows."""

    def __init__(self, session: AsyncSession, token_crypto: TokenCrypto | None = None, *, bot_client: Any | None = None):
        """Русский комментарий: функция `__init__` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session
        self.token_crypto = token_crypto or TokenCrypto()
        self.bot_client = bot_client

    async def send_message(
        self, *, bot_id: int, telegram_id: int, text: str, reply_markup: Any | None = None,
    ) -> TelegramDeliveryResult:
        """Русский комментарий: функция `send_message` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if not settings.telegram_delivery_enabled:
            return await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=False,
                simulated=True,
                message="Telegram delivery disabled by TELEGRAM_DELIVERY_ENABLED=false",
                payload={"type": "message", "disabled": True},
            )
        token_result = await self._get_token(bot_id)
        if not token_result.ok:
            return await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=False,
                simulated=False,
                message=token_result.message,
                payload={"type": "message", "error": token_result.message},
            )
        if not settings.allow_live_telegram_calls:
            logger.info("Simulated Telegram message delivery bot_id=%s telegram_id=%s", bot_id, telegram_id)
            return await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=True,
                simulated=True,
                message="simulated message delivery",
                payload={"type": "message", "text_length": len(text)},
            )
        aiogram_bot = None
        try:
            from aiogram import Bot as AiogramBot
            from aiogram.client.default import DefaultBotProperties

            aiogram_bot = AiogramBot(
                token=token_result.token or "",
                default=DefaultBotProperties(parse_mode=settings.telegram_default_parse_mode or None),
                **telegram_session_options(),
            )
            await aiogram_bot.send_message(
                chat_id=telegram_id, text=text, **({"reply_markup": reply_markup} if reply_markup is not None else {}),
            )
            return await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=True,
                simulated=False,
                message="message delivered",
                payload={"type": "message"},
            )
        except Exception as exc:  # noqa: BLE001
            error = type(exc).__name__
            logger.warning("Telegram message delivery failed bot_id=%s: %s", bot_id, error)
            return await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=False,
                simulated=False,
                message=_delivery_error(exc, token_result.token),
                payload={"type": "message", "error": error},
            )
        finally:
            if aiogram_bot is not None:
                await aiogram_bot.session.close()

    async def send_document(
        self,
        *,
        bot_id: int,
        telegram_id: int,
        file_path: str | Path,
        caption: str | None = None,
        reply_markup: InlineKeyboardMarkup | None = None,
    ) -> TelegramDeliveryResult:
        """Русский комментарий: функция `send_document` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        path = self._normalize_path(file_path)
        if path is None or not path.exists():
            return await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=False,
                simulated=not settings.allow_live_telegram_calls,
                message="PDF file is missing",
                payload={"type": "document", "error": "file_missing"},
            )
        if not settings.telegram_delivery_enabled:
            return await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=False,
                simulated=True,
                message="Telegram delivery disabled by TELEGRAM_DELIVERY_ENABLED=false",
                payload={"type": "document", "disabled": True, "file_path": str(path)},
            )
        token_result = await self._get_token(bot_id)
        if not token_result.ok:
            return await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=False,
                simulated=False,
                message=token_result.message,
                payload={"type": "document", "error": token_result.message, "file_path": str(path)},
            )
        if not settings.allow_live_telegram_calls:
            logger.info("Simulated Telegram document delivery bot_id=%s", bot_id)
            return await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=True,
                simulated=True,
                message="simulated document delivery",
                payload={
                    "type": "document", "file_path": str(path), "caption_length": len(caption or ""),
                },
            )
        owned_bot = None
        try:
            from aiogram import Bot as AiogramBot
            from aiogram.client.default import DefaultBotProperties
            from aiogram.types import FSInputFile

            client = self.bot_client
            if getattr(client, "token", None) != token_result.token:
                client = owned_bot = AiogramBot(
                    token=token_result.token or "",
                    default=DefaultBotProperties(parse_mode=settings.telegram_default_parse_mode or None),
                    **telegram_session_options(),
                )
            options = {"reply_markup": reply_markup} if reply_markup is not None else {}
            try:
                try:
                    sent = await client.send_document(
                        chat_id=telegram_id, document=FSInputFile(str(path)), caption=caption, **options,
                    )
                except (TelegramNetworkError, ClientConnectorError) as exc:
                    if not _failed_to_connect(exc):
                        raise
                    await asyncio.sleep(0.5)
                    sent = await client.send_document(
                        chat_id=telegram_id, document=FSInputFile(str(path)), caption=caption, **options,
                    )
            except TelegramBadRequest as exc:
                # Такой ответ означает, что Telegram отклонил запрос до отправки документа.
                if reply_markup is None or "BUTTON_URL_INVALID" not in exc.message:
                    raise
                logger.warning("Telegram rejected report action URL bot_id=%s", bot_id)
                sent = await client.send_document(chat_id=telegram_id, document=FSInputFile(str(path)), caption=caption)
            return await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=True,
                simulated=False,
                message="document delivered",
                payload={"type": "document", "file_path": str(path),
                         "message_id": getattr(sent, "message_id", None)},
            )
        except Exception as exc:  # noqa: BLE001
            error = type(exc).__name__
            logger.warning("Telegram document delivery failed bot_id=%s: %s", bot_id, error)
            retry_after = exc.retry_after if isinstance(exc, TelegramRetryAfter) else None
            retryable = retry_after is not None or _failed_to_connect(exc)
            result = await self._log_and_result(
                bot_id=bot_id,
                telegram_id=telegram_id,
                ok=False,
                simulated=False,
                message=_delivery_error(exc, token_result.token),
                payload={
                    "type": "document", "error": error, "retryable_before_send": retryable,
                },
                retryable_before_send=retryable,
            )
            return replace(result, retry_after_seconds=retry_after)
        finally:
            if owned_bot is not None:
                await owned_bot.session.close()

    async def complete_paid_report(
        self, report: Report, *, first_confirmation: bool,
    ) -> TelegramDeliveryResult | None:
        """Сохраняет оплату и очередь PDF одной транзакцией, затем начинает отправку."""
        report_id = report.id
        if first_confirmation:
            await self.session.execute(
                update(Report).where(
                    Report.id == report_id, Report.status != "anonymized", Report.telegram_pdf_delivery.is_(None),
                )
                .values(telegram_pdf_delivery="pending")
            )
        await self.session.commit()
        return await self.deliver_pending_pdf(report_id)

    async def deliver_pending_pdf(self, report_id: int, *, now: datetime | None = None) -> TelegramDeliveryResult | None:
        """Резервирует одну попытку и сохраняет резерв до запроса в Telegram."""
        if not settings.telegram_delivery_enabled:
            return None
        instant = now or datetime.now(UTC)
        claim = await self.session.execute(
            update(Report).where(Report.id == report_id, *_pending_paid_pdfs(instant))
            .values(telegram_pdf_delivery="sending", telegram_pdf_retry_at=None,
                    telegram_pdf_attempt_count=Report.telegram_pdf_attempt_count + 1)
            .returning(Report.telegram_pdf_attempt_count)
        )
        attempt = claim.scalar_one_or_none()
        await self.session.commit()
        if attempt is None:
            return None

        result = await self._send_saved_report(report_id)
        state = "unconfirmed"
        retry_at = None
        if result.ok:
            state = "simulated" if result.simulated else "sent"
        elif result.retryable_before_send:
            if attempt <= len(PDF_RETRY_DELAYS):
                state = "pending"
                delay = max(PDF_RETRY_DELAYS[attempt - 1], result.retry_after_seconds or 0)
                retry_at = (now or datetime.now(UTC)) + timedelta(seconds=delay)
                result = replace(result, waiting_for_delivery=True)
            else:
                state = "not_delivered"
        await self.session.execute(
            update(Report).where(Report.id == report_id, Report.telegram_pdf_delivery == "sending")
            .values(telegram_pdf_delivery=state, telegram_pdf_retry_at=retry_at)
        )
        await self.session.commit()
        return result

    async def recover_pending_pdfs(self, *, now: datetime | None = None) -> None:
        """Достаёт небольшую партию доступных отправок активных ботов."""
        try:
            pending = (await self.session.scalars(
                select(Report.id).where(
                    *_pending_paid_pdfs(now or datetime.now(UTC)), Report.bot.has(Bot.status == "active"),
                ).order_by(func.coalesce(Report.telegram_pdf_retry_at, Report.updated_at), Report.id)
                .limit(PDF_DELIVERY_BATCH_SIZE)
            )).all()
            await self.session.commit()
        except Exception:
            logger.exception("Could not load pending Telegram PDF deliveries")
            return
        for report_id in pending:
            try:
                await self.deliver_pending_pdf(report_id, now=now)
            except Exception:
                await self.session.rollback()
                logger.exception("Could not deliver pending Telegram PDF report_id=%s", report_id)

    async def resend_report(self, report_id: int) -> TelegramDeliveryResult:
        """Посылает отчёт явно или использует уже начатую очередь доставки."""
        state = await self.session.scalar(select(Report.telegram_pdf_delivery).where(Report.id == report_id))
        if state == "pending":
            result = await self.deliver_pending_pdf(report_id)
            if result is not None:
                return result
        if state in {"pending", "sending"}:
            return TelegramDeliveryResult(
                ok=False, report_id=report_id, message="Отправка обрабатывается", waiting_for_delivery=True,
            )
        return await self._send_saved_report(report_id)

    async def _send_saved_report(self, report_id: int) -> TelegramDeliveryResult:
        """Находит сохранённый файл и отправляет его владельцу."""
        report = await ReportRepository(self.session).get(report_id)
        if report is None:
            return TelegramDeliveryResult(ok=False, message="Report not found", report_id=report_id)
        if report.status == "anonymized":
            return TelegramDeliveryResult(ok=False, message="Данные для отчёта удалены.", report_id=report_id)
        status = await self.session.scalar(select(Order.status).where(Order.id == report.order_id))
        if report.status == "refunded" or status == "refunded":
            return TelegramDeliveryResult(ok=False, message="Платёж возвращён.", report_id=report_id)
        user = await self.session.get(User, report.user_id)
        if user is None or user.telegram_id is None or user.is_anonymized:
            return TelegramDeliveryResult(ok=False, message="Telegram user not found", bot_id=report.bot_id, report_id=report_id)
        if report.pdf_file_path:
            result = await self.send_document(
                bot_id=report.bot_id,
                telegram_id=user.telegram_id,
                file_path=report.pdf_file_path,
                caption=report.title,
                reply_markup=report_delivery_keyboard(report, user.telegram_id, order_status=status),
            )
            return TelegramDeliveryResult(**{**result.__dict__, "report_id": report.id})
        result = await self.send_message(
            bot_id=report.bot_id,
            telegram_id=user.telegram_id,
            text=report.content_text or "Отчёт готов, но PDF пока недоступен.",
        )
        return TelegramDeliveryResult(**{**result.__dict__, "report_id": report.id})

    async def notify_payment_success(self, order_id: int) -> TelegramDeliveryResult:
        """Русский комментарий: функция `notify_payment_success` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        order = await self.session.get(Order, order_id)
        if order is None:
            return TelegramDeliveryResult(ok=False, message="Order not found", order_id=order_id)
        user = await self.session.get(User, order.user_id)
        if user is None or user.telegram_id is None:
            return TelegramDeliveryResult(ok=False, message="Telegram user not found", bot_id=order.bot_id, order_id=order.id)
        return await self.send_message(
            bot_id=order.bot_id,
            telegram_id=user.telegram_id,
            text="Оплата получена. Я уже готовлю твой полный отчёт.",
        )

    async def notify_report_ready(self, report_id: int) -> TelegramDeliveryResult:
        """Русский комментарий: функция `notify_report_ready` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.resend_report(report_id)

    async def notify_generation_failed(self, order_id: int) -> TelegramDeliveryResult:
        """Русский комментарий: функция `notify_generation_failed` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        order = await self.session.get(Order, order_id)
        if order is None:
            return TelegramDeliveryResult(ok=False, message="Order not found", order_id=order_id)
        user = await self.session.get(User, order.user_id)
        if user is None or user.telegram_id is None or user.is_anonymized:
            return TelegramDeliveryResult(ok=False, message="Telegram user not found", bot_id=order.bot_id, order_id=order.id)
        return await self.send_message(
            bot_id=order.bot_id,
            telegram_id=user.telegram_id,
            text="Не получилось завершить действие автоматически. Заказ сохранён, можно попробовать повторить или обратиться в поддержку.",
        )

    async def send_report_pdf(self, *, bot: Any, user: User, report: Report) -> bool:
        """Русский комментарий: функция `send_report_pdf` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if user.telegram_id is None or user.is_anonymized:
            logger.info("Report PDF delivery skipped: Telegram id missing for user_id=%s", user.id)
            return False
        bot_id = getattr(bot, "id", report.bot_id)
        result = await self.send_document(
            bot_id=bot_id,
            telegram_id=user.telegram_id,
            file_path=report.pdf_file_path or "",
            caption=report.title,
            reply_markup=report_delivery_keyboard(report, user.telegram_id),
        )
        return result.ok

    async def send_report_pdf_with_bot(self, bot: Any, telegram_id: int, report: Report) -> bool:
        """Русский комментарий: функция `send_report_pdf_with_bot` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        path = self._resolve_pdf_path(report)
        if path is None:
            logger.info("Report PDF delivery skipped: pdf missing for report_id=%s", report.id)
            return False
        if isinstance(getattr(bot, "session", None), DryRunTelegramSession) or not settings.allow_live_telegram_calls:
            logger.info("Simulated report PDF delivery with provided bot report_id=%s", report.id)
            return True
        try:
            from aiogram.types import FSInputFile

            keyboard = report_delivery_keyboard(report, telegram_id)
            await bot.send_document(
                telegram_id,
                FSInputFile(str(path)),
                caption=report.title if (report.chart_data or {}).get("edition") else "Готово! Отправляю твой персональный отчёт PDF.",
                **({"reply_markup": keyboard} if keyboard else {}),
            )
            return True
        except Exception as exc:
            logger.warning("PDF delivery failed report_id=%s: %s", report.id, type(exc).__name__)
            return False

    async def send_report_pdf_from_db_token(self, report: Report) -> bool:
        """Русский комментарий: функция `send_report_pdf_from_db_token` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.resend_report(report.id)
        return result.ok

    def _resolve_pdf_path(self, report: Report) -> Path | None:
        """Русский комментарий: функция `_resolve_pdf_path` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if not report.pdf_file_path:
            return None
        return self._normalize_path(report.pdf_file_path)

    def _normalize_path(self, file_path: str | Path) -> Path | None:
        """Русский комментарий: функция `_normalize_path` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if not file_path:
            return None
        path = Path(file_path)
        if not path.is_absolute():
            path = Path.cwd() / path
        try:
            resolved = path.resolve(strict=True)
            allowed_root = settings.reports_storage_path.resolve()
            resolved.relative_to(allowed_root)
        except Exception:  # noqa: BLE001 - caller receives a safe missing-file result
            return None
        return resolved

    @dataclass(frozen=True)
    class _TokenResult:
        """Русский комментарий: класс `_TokenResult` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        ok: bool
        token: str | None = None
        message: str = "ok"

    async def _get_token(self, bot_id: int) -> _TokenResult:
        """Русский комментарий: функция `_get_token` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        bot_config = await BotRepository(self.session).get(bot_id)
        if bot_config is None:
            return self._TokenResult(ok=False, message="Bot not found")
        if not bot_config.telegram_token_encrypted:
            if settings.allow_live_telegram_calls:
                return self._TokenResult(ok=False, message="Telegram token is not configured")
            return self._TokenResult(ok=True, token="dry-run")
        try:
            token = self.token_crypto.decrypt(bot_config.telegram_token_encrypted)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Telegram token decrypt failed bot_id=%s: %s", bot_id, type(exc).__name__)
            return self._TokenResult(ok=False, message="Telegram token decrypt failed")
        if not token and settings.allow_live_telegram_calls:
            return self._TokenResult(ok=False, message="Telegram token is empty")
        return self._TokenResult(ok=True, token=token or "dry-run")

    async def _log_and_result(
        self,
        *,
        bot_id: int,
        telegram_id: int | None,
        ok: bool,
        simulated: bool,
        message: str,
        payload: dict[str, Any],
        retryable_before_send: bool = False,
    ) -> TelegramDeliveryResult:
        """Русский комментарий: функция `_log_and_result` в `app/services/telegram_delivery.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        try:
            self.session.add(
                AdminLog(
                    bot_id=bot_id,
                    admin_username="system",
                    action="telegram_delivery_simulated" if simulated else "telegram_delivery",
                    entity_type="telegram",
                    entity_id=str(telegram_id or ""),
                    payload={"ok": ok, "message": payload.get("error", message), **payload},
                )
            )
            await self.session.flush()
        except Exception as exc:  # noqa: BLE001 - logging must not break delivery flow
            logger.warning("Telegram log write failed bot_id=%s: %s", bot_id, type(exc).__name__)
        return TelegramDeliveryResult(
            ok=ok,
            simulated=simulated,
            message=message,
            bot_id=bot_id,
            telegram_id=telegram_id,
            retryable_before_send=retryable_before_send,
        )
