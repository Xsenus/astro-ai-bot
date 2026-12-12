"""Проверяет владельца и заказ перед напоминанием в Telegram."""

from dataclasses import dataclass

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.birth_profile import BirthProfile
from app.models.bot import Bot
from app.models.order import Order
from app.models.report import Report
from app.models.user import User
from app.services.reports.month_journal import month_journal_purchase

REVIEW_HOUR = 9
MONTH_REVIEW_END_HOUR = 21


@dataclass(frozen=True, slots=True)
class ReminderRecipient:
    """Содержит только сведения для проверки разрешённого получателя."""

    report: Report
    telegram_id: int
    partner_profile_id: int | None
    web_order: bool


async def report_reminder_recipient(
    session: AsyncSession, report_id: int, *, include_mini: bool = False, for_month_journal: bool = False,
) -> ReminderRecipient | None:
    """Блокирует владельца и отчёт в том же порядке, что и команды дневника."""
    ready_pdf = and_(Report.status == "ready", Report.pdf_file_path != "")
    ready_mini = and_(Report.product_code == "free_mini_report", Report.status.in_(("ready", "completed")),
                      Report.content_text.is_not(None), Report.content_text != "")
    status = or_(ready_pdf, ready_mini) if include_mini else ready_pdf
    if for_month_journal:
        status = Report.status.in_(("ready", "pdf_failed"))
    user_id = await session.scalar(select(Report.user_id).where(Report.id == report_id, status))
    if user_id is None:
        return None
    user = await session.get(User, user_id, with_for_update={"key_share": True})
    if user is None or user.telegram_id is None or user.telegram_id <= 0 or user.is_anonymized:
        return None
    report = await session.scalar(select(Report).where(
        Report.id == report_id, Report.user_id == user.id, status,
    ).with_for_update(key_share=True))
    if report is None:
        return None
    query = (select(Order.partner_profile_id, Order.web_payment_method)
        .join(Bot, Bot.id == Order.bot_id)
        .where(
            Order.id == report.order_id, month_journal_purchase() if for_month_journal else Order.status == "completed",
            Order.bot_id == report.bot_id, Order.user_id == user.id,
            Order.bot_id == user.bot_id, Bot.status == "active",
        ))
    if include_mini and report.product_code == "free_mini_report":
        query = query.join(BirthProfile, BirthProfile.id == Order.birth_profile_id).where(
            Order.amount == 0, Order.web_payment_method.is_(None),
            BirthProfile.user_id == user.id, BirthProfile.bot_id == report.bot_id,
        )
    else:
        query = query.where(Order.amount > 0)
    order = (await session.execute(query)).one_or_none()
    if order is None:
        return None
    return ReminderRecipient(report, user.telegram_id, order.partner_profile_id, order.web_payment_method is not None)
