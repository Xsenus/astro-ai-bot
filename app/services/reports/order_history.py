"""Читает состояние покупок и доступность PDF для владельца заказа."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from stat import S_ISREG

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.report import Report

ORDER_PAGE_SIZE = 20
CLOSED_ORDER_STATUSES = {"cancelled", "canceled", "expired", "failed", "payment_failed", "refunded"}
QUEUED_REPORT = "generation_queued"
RETRYABLE_REPORT = "generation_failed"
REPORT_NEEDS_HELP = "generation_needs_help"
REPORT_QUEUE_GRACE = timedelta(seconds=90)


def can_restore_pdf(status: str | None, quality: str | None, has_text: bool) -> bool:
    """Разрешает повторную сборку после сбоя PDF из проверенного текста."""
    return status == "pdf_failed" and quality == "passed" and has_text


def existing_report_pdf(stored_path: str | Path | None) -> Path | None:
    """Возвращает существующий файл внутри хранилища отчётов."""
    if not stored_path:
        return None
    try:
        path = Path(stored_path).resolve(strict=True)
        if path.is_relative_to(settings.reports_storage_path.resolve()):
            file = path.stat()
            if S_ISREG(file.st_mode) and file.st_size > 0:
                return path
    except (OSError, RuntimeError, ValueError):
        return None
    return None


def can_rebuild_unavailable_pdf(status: str | None, quality: str | None, has_text: bool) -> bool:
    """Разрешает собрать пропавший выданный файл или повторить неудачную вёрстку."""
    return (status == "ready" and quality in {None, "passed"} and has_text) or can_restore_pdf(status, quality, has_text)


def can_read_saved_report(order_status: str | None, status: str | None, quality: str | None, has_text: bool) -> bool:
    """Разрешает читать сохранённый отчёт после оплаты, включая случай сбоя вёрстки."""
    if order_status not in {"paid", "completed", "pdf_failed"} or not has_text:
        return False
    return (status == "ready" and quality in {None, "passed"}) or can_restore_pdf(status, quality, has_text)


def can_resume_generation(order_status: str, status: str | None, paid_at: datetime) -> bool:
    """Позволяет возобновить прерванную подготовку подтверждённого заказа."""
    if order_status != "paid":
        return False
    if status == RETRYABLE_REPORT:
        return True
    paid_at = paid_at if paid_at.tzinfo else paid_at.replace(tzinfo=UTC)
    return status in {None, "pending", QUEUED_REPORT} and datetime.now(UTC) - paid_at >= REPORT_QUEUE_GRACE


def has_successful_payment():
    """Проверяет существование подтверждённой оплаты того же заказа и бота."""
    return select(Payment.id).where(
        Payment.order_id == Order.id, Payment.bot_id == Order.bot_id, Payment.status == "succeeded",
    ).correlate(Order).exists()


def latest_payment_status():
    """Возвращает статус последней попытки оплаты заказа в запросе витрины."""
    return (
        select(Payment.status).where(Payment.order_id == Order.id, Payment.bot_id == Order.bot_id)
        .order_by(Payment.created_at.desc(), Payment.id.desc()).limit(1).correlate(Order).scalar_subquery()
    )


async def buyer_orders(
    session: AsyncSession, *, bot_id: int, user_id: int, before: int | None = None, order_id: int | None = None,
) -> dict:
    """Читает страницу заказов или выбранный заказ без текста отчёта и реквизитов."""
    paid = has_successful_payment()
    statement = (
        select(Order.id, Order.status.label("order_status"), Order.amount, Order.currency, Order.created_at, Order.paid_at,
               Product.title, Report.id.label("report_id"), Report.status.label("report_status"),
               Report.quality_status, Report.telegram_pdf_delivery, Report.telegram_pdf_retry_at,
               Report.pdf_file_path,
               (Report.content_text.is_not(None) & (Report.content_text != "")).label("has_text"),
               paid.label("paid"))
        .join(Product, Product.id == Order.product_id)
        .outerjoin(Report, and_(Report.order_id == Order.id, Report.bot_id == Order.bot_id, Report.user_id == Order.user_id))
        .where(Order.bot_id == bot_id, Order.user_id == user_id, Order.amount > 0)
        .order_by(Order.id.desc()).limit(ORDER_PAGE_SIZE + 1)
    )
    if order_id is not None:
        statement = statement.where(Order.id == order_id)
    elif before is not None:
        statement = statement.where(Order.id < before)
    rows = (await session.execute(statement)).all()
    orders = []
    for row in rows[:ORDER_PAGE_SIZE]:
        if row.order_status == "refunded" or row.report_status == "refunded":
            status = "refunded"
        elif row.order_status in CLOSED_ORDER_STATUSES:
            status = "closed"
        elif not row.paid:
            status = "awaiting_payment"
        elif row.report_status == "ready" and existing_report_pdf(row.pdf_file_path):
            status = "ready"
        elif can_rebuild_unavailable_pdf(row.report_status, row.quality_status, bool(row.has_text)):
            status = "restore_pdf"
        elif can_resume_generation(row.order_status, row.report_status, row.paid_at or row.created_at):
            status = "resume_report"
        elif row.report_status in {"failed_quality_check", "pdf_failed", "ready", "anonymized", REPORT_NEEDS_HELP}:
            status = "needs_help"
        else:
            status = "preparing"
        retry_at = row.telegram_pdf_retry_at if status == "ready" and row.telegram_pdf_delivery == "pending" else None
        if retry_at and retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=UTC)
        orders.append({
            "id": row.id, "title": row.title, "amount": str(row.amount), "currency": row.currency,
            "created_at": (row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=UTC)).isoformat(),
            "status": status,
            "report_id": row.report_id if status == "ready" else None,
            "reading_report_id": row.report_id if row.paid and can_read_saved_report(
                row.order_status, row.report_status, row.quality_status, bool(row.has_text),
            ) else None,
            "delivery_unconfirmed": status == "ready" and row.telegram_pdf_delivery in {"sending", "unconfirmed"},
            "delivery_failed": status == "ready" and row.telegram_pdf_delivery == "not_delivered",
            "delivery_retry_at": retry_at.isoformat() if retry_at else None,
        })
    return {"orders": orders, "next_before": orders[-1]["id"] if len(rows) > ORDER_PAGE_SIZE else None}
