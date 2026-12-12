"""Сводка оплаченных заказов, которым ещё нужна подготовка или доставка."""

from datetime import UTC, datetime

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.report import Report
from app.models.user import User
from app.services.reports.order_history import REPORT_QUEUE_GRACE
from app.services.telegram_delivery import PDF_RETRY_DELAYS

DELIVERY_QUEUE_SIZE = 20
DELIVERY_STAGES = {
    "receipt_missing": ("Нет подтверждённой оплаты", "Сверьте состояние платежа в заказе.", "danger"),
    "generation_overdue": ("Подготовка задерживается", "Проверьте обработчик заказов и журнал генерации.", "danger"),
    "report_problem": ("Ошибка подготовки PDF", "Откройте отчёт и проверьте состояние текста и файла.", "danger"),
    "order_incomplete": ("Выдача заказа задерживается", "Проверьте, завершилась ли выдача файла для заказа.", "warning"),
    "telegram_uncertain": ("Доставка Telegram не подтверждена", "Покупатель может скачать готовый PDF из «Моих заказов».", "warning"),
    "telegram_failed": ("Telegram не доставил файл", "Проверьте отправку и предложите покупателю скачать PDF.", "danger"),
    "telegram_overdue": ("Отправка Telegram задерживается", "Проверьте обработчик очереди Telegram.", "danger"),
    "telegram_retry": ("Назначена повторная попытка", "Срок указан у заказа.", "warning"),
    "telegram_waiting": ("В очереди Telegram", "Файл готов и ожидает обработки.", ""),
    "telegram_sending": ("Идёт отправка", "Файл передаётся Telegram.", ""),
    "generating": ("Готовится отчёт", "Оплата найдена, выдача ещё не завершена.", ""),
}

TELEGRAM_DELIVERY_LABELS = {
    "pending": "Ожидает отправки",
    "sending": "Попытка начата",
    "sent": "Отправлен",
    "simulated": "Тестовая отправка",
    "unconfirmed": "Доставка не подтверждена",
    "not_delivered": "Файл не доставлен",
}


def _open_delivery_orders(bot_id: int, now: datetime):
    """Классифицирует очередь по квитанции, файлу и сохранённому состоянию Telegram."""
    has_receipt = select(Payment.id).where(
        Payment.order_id == Order.id, Payment.bot_id == Order.bot_id, Payment.status == "succeeded",
    ).exists()
    has_pdf = and_(Report.pdf_file_path.is_not(None), Report.pdf_file_path != "")
    due = func.coalesce(Report.telegram_pdf_retry_at, Report.updated_at)
    cutoff = now - REPORT_QUEUE_GRACE
    state = Report.telegram_pdf_delivery
    stage = case(
        (~has_receipt, "receipt_missing"),
        (Report.status.in_(("failed", "generation_failed", "generation_needs_help", "failed_quality_check", "pdf_failed")),
         "report_problem"),
        (and_(Report.status == "ready", ~has_pdf), "report_problem"),
        (or_(Report.status.is_(None), Report.status != "ready"),
         case((func.coalesce(Report.updated_at, Order.paid_at, Order.created_at) <= cutoff, "generation_overdue"),
              else_="generating")),
        (Order.status != "completed", "order_incomplete"),
        (Order.web_payment_method.is_not(None), None),
        (or_(state == "unconfirmed", and_(state == "sending", Report.updated_at <= cutoff)), "telegram_uncertain"),
        (state == "sending", "telegram_sending"),
        (or_(state == "not_delivered", and_(state == "pending", Report.telegram_pdf_attempt_count > len(PDF_RETRY_DELAYS))),
         "telegram_failed"),
        (and_(state == "pending", due <= cutoff), "telegram_overdue"),
        (and_(state == "pending", Report.telegram_pdf_retry_at > now), "telegram_retry"),
        (state == "pending", "telegram_waiting"),
        else_=None,
    ).label("stage")
    return (
        select(Order.id.label("order_id"), Product.title.label("product_title"), Report.id.label("report_id"),
               Order.created_at, Order.paid_at, Report.status.label("report_status"),
               Report.telegram_pdf_retry_at, Report.telegram_pdf_attempt_count, stage)
        .join(Product, Product.id == Order.product_id)
        .join(User, and_(User.id == Order.user_id, User.bot_id == Order.bot_id))
        .outerjoin(Report, and_(Report.order_id == Order.id, Report.bot_id == Order.bot_id, Report.user_id == Order.user_id))
        .where(Order.bot_id == bot_id, Order.amount > 0, Order.status.in_(("paid", "completed", "pdf_failed")),
               or_(User.telegram_id.is_distinct_from(-User.id), User.first_name.is_distinct_from("Удалён")))
        .subquery()
    )


async def delivery_queue(
    session: AsyncSession, bot_id: int, *, stage: str = "", before: int | None = None, now: datetime | None = None,
) -> dict:
    """Читает число заказов по этапам и ограниченную страницу без личных данных."""
    orders = _open_delivery_orders(bot_id, now or datetime.now(UTC))
    counts = dict((await session.execute(
        select(orders.c.stage, func.count()).where(orders.c.stage.is_not(None)).group_by(orders.c.stage),
    )).all())
    page = select(orders).where(orders.c.stage.is_not(None))
    if stage:
        page = page.where(orders.c.stage == stage)
    if before is not None:
        page = page.where(orders.c.order_id < before)
    rows = (await session.execute(page.order_by(orders.c.order_id.desc()).limit(DELIVERY_QUEUE_SIZE + 1))).all()
    visible = rows[:DELIVERY_QUEUE_SIZE]
    return {
        "counts": counts, "total": sum(counts.values()), "orders": visible,
        "next_before": visible[-1].order_id if len(rows) > DELIVERY_QUEUE_SIZE else None,
    }


def worker_status(task, *, configured: bool) -> str:
    """Отличает конфигурацию обработчика от состояния задачи в этом процессе."""
    if task is not None:
        return "Остановлен" if task.done() else "Запущен"
    return "Не запущен в этом процессе" if configured else "Выключен"


def delivery_time_utc(value: datetime | None) -> str:
    """Показывает время очереди в UTC, включая даты без зоны из SQLite."""
    if value is None:
        return "—"
    instant = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    return instant.strftime("%d.%m.%Y %H:%M UTC")
