"""Возобновляет подготовку заказов, оставшихся в очереди после остановки."""

import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models.bot import Bot
from app.models.order import Order
from app.models.payment import Payment
from app.models.report import Report
from app.models.user import User
from app.services.reports.order_history import QUEUED_REPORT, REPORT_QUEUE_GRACE
from app.services.reports.order_report_service import OrderReportService
from app.services.telegram_delivery import TelegramDeliveryService

logger = logging.getLogger(__name__)
RECOVERY_BATCH_SIZE = 8
RECOVERY_INTERVAL_SECONDS = 30


async def recover_queued_paid_reports(
    sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None,
) -> int:
    """Берёт давние заявки и пропускает заказы, занятые другими процессами."""
    cutoff = (now or datetime.now(UTC)) - REPORT_QUEUE_GRACE
    receipt = select(Payment.id).where(
        Payment.order_id == Order.id, Payment.bot_id == Order.bot_id, Payment.status == "succeeded",
    ).exists()
    # Проверка из User.is_anonymized с учётом NULL у покупателей веб-витрины.
    active_customer = User.telegram_id.is_distinct_from(-User.id) | User.first_name.is_distinct_from("Удалён")
    candidate = (
        select(Order.id, Order.bot_id, Order.user_id)
        .join(Report, and_(Report.order_id == Order.id, Report.bot_id == Order.bot_id, Report.user_id == Order.user_id))
        .join(Bot, Bot.id == Order.bot_id)
        .join(User, and_(User.id == Order.user_id, User.bot_id == Order.bot_id))
        .where(
            Order.status == "paid", Order.amount > 0, Order.paid_at <= cutoff,
            Report.status == QUEUED_REPORT, Bot.status == "active", active_customer, receipt,
        )
        .order_by(Order.paid_at, Order.id)
        .with_for_update(of=Order, key_share=True, skip_locked=True)
        .limit(1)
    )
    attempted: set[int] = set()
    recovered = 0
    for _ in range(RECOVERY_BATCH_SIZE):
        order_id = None
        try:
            async with sessions() as session:
                row = (await session.execute(candidate.where(Order.id.not_in(attempted)))).first()
                if row is None:
                    break
                order_id, bot_id, user_id = row
                attempted.add(order_id)
                report = await OrderReportService(session).finish_paid_report(
                    order_id=order_id, bot_id=bot_id, user_id=user_id,
                )
                ready = bool(report and report.status == "ready" and report.pdf_file_path)
                pending = bool(ready and report.telegram_pdf_delivery == "pending")
                report_id = report.id if pending else None
                await session.commit()
                recovered += int(ready)
                if report_id is not None and settings.allow_live_telegram_calls and settings.telegram_delivery_enabled:
                    await TelegramDeliveryService(session).deliver_pending_pdf(report_id)
        except Exception as exc:  # noqa: BLE001 - keep independently paid orders available
            logger.warning("Paid report recovery failed order_id=%s error_type=%s", order_id, type(exc).__name__)
            if order_id is None:
                break
    return recovered


async def run_paid_report_recovery(sessions: async_sessionmaker[AsyncSession], stop: asyncio.Event | None = None) -> None:
    """Проверяет очередь при запуске и после каждого интервала."""
    logger.info("Paid report recovery worker started")
    from app.rolling import pause

    while stop is None or not stop.is_set():
        await recover_queued_paid_reports(sessions)
        await pause(RECOVERY_INTERVAL_SECONDS, stop)
