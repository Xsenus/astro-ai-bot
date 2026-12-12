"""Управляет согласиями и доставкой напоминаний о записях в карте отчёта."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import InstrumentedAttribute

from app.config import settings
from app.models.bot import Bot
from app.models.order import Order
from app.models.report import Report
from app.models.report_aspect_note import ReportAspectNote, ReportAspectReminder
from app.models.report_house_note import ReportHouseNote, ReportHouseReminder
from app.models.report_practice import ReportCheckinReminder
from app.models.report_year_followup_reminder import ReportYearFollowupReminder
from app.models.user import User
from app.repositories.reports import ReportRepository
from app.services.reports.month_journal import paid_report_for_month_journal, report_month_snapshot, report_month_zone
from app.services.reports.practice_links import miniapp_practice_url, practice_exercise_callback
from app.services.reports.reminder_recipient import MONTH_REVIEW_END_HOUR, REVIEW_HOUR
from app.services.telegram_delivery import TelegramDeliveryService

logger = logging.getLogger(__name__)
Reminder = ReportHouseReminder | ReportAspectReminder | ReportCheckinReminder | ReportYearFollowupReminder
SCHEDULE_REMINDERS = (ReportCheckinReminder, ReportYearFollowupReminder)
Claim = Callable[[async_sessionmaker[AsyncSession], int, str, date, datetime], Awaitable[bool]]
CheckinRevision = Callable[[AsyncSession, Report, str, date], Awaitable[str | None]]


def _delivery_enabled() -> bool:
    """Использует общий переключатель Telegram-напоминаний."""
    return settings.practice_reminders_enabled and settings.telegram_delivery_enabled


def _order_allows_reminders(order: Order) -> bool:
    """Ограничивает доставку покупкой через Telegram."""
    return order.amount > 0 and order.web_payment_method is None


def _in_window(zone: str, day: date, moment: datetime) -> bool:
    """Проверяет календарный день и время отправки в сохранённой зоне."""
    local = moment.astimezone(report_month_zone({"timezone": zone}))
    return local.date() == day and REVIEW_HOUR <= local.hour < MONTH_REVIEW_END_HOUR


@dataclass(frozen=True, slots=True)
class ReportReviewReminders:
    """Сохраняет согласие на дату и обрабатывает одну попытку отправки."""

    model: type[Reminder]
    note_model: type[ReportHouseNote] | type[ReportAspectNote] | None
    key_column: InstrumentedAttribute[str]
    kind: Literal["house", "aspect", "checkin"]
    valid_key: Callable[[Report, str], bool]
    require_initial: bool
    button: str
    text: str
    checkin_revision: CheckinRevision | None = None
    checkin_callback: Callable[[Report, str], str] | None = None
    queue_key_prefix: str | None = None
    requires_saved_text: bool = True
    for_month_journal: bool = False

    def _button(self, report: Report, key: str) -> InlineKeyboardButton | None:
        """Ведёт к той же записи в приватной читалке."""
        if self.kind == "checkin":
            callback = self.checkin_callback(report, key) if self.checkin_callback else practice_exercise_callback(report.id, key)
            return InlineKeyboardButton(text=self.button, callback_data=callback)
        if url := miniapp_practice_url(report.bot_id, report.id, section="reading", **{self.kind: key}):
            return InlineKeyboardButton(text=self.button, web_app=WebAppInfo(url=url))
        return None

    def _view(
        self, report: Report, order: Order, key: str, day: date, row: Reminder | None, now: datetime,
        *, source_revision: str | None = None,
    ) -> dict:
        """Показывает срок и состояние отправки в часовом поясе отчёта."""
        snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
        reference = snapshot.get("calculation_reference")
        if self.for_month_journal:
            reference, _, _ = report_month_snapshot(report)
        zone = report_month_zone({"timezone": row.timezone}) if row and row.timezone else report_month_zone(
            reference if isinstance(reference, dict) else {},
        )
        local = now.astimezone(zone)
        upcoming = day > local.date() or (day == local.date() and local.hour < MONTH_REVIEW_END_HOUR)
        pending = upcoming and (row is None or row.attempted_at is None)
        return {
            "review_on": day.isoformat(),
            "available": bool(pending and _delivery_enabled() and _order_allows_reminders(order) and self._button(report, key)),
            "enabled": bool(row and row.timezone and pending and (
                not isinstance(row, SCHEDULE_REMINDERS) or row.source_revision == source_revision
            )),
            "sent": bool(row and row.sent_at), "attempted": bool(row and row.attempted_at), "timezone": str(zone),
            "from_hour": REVIEW_HOUR, "until_hour": MONTH_REVIEW_END_HOUR,
        }

    async def views(
        self, session: AsyncSession, report: Report, order: Order, notes: dict, *, now: datetime | None = None,
    ) -> dict:
        """Загружает статусы всех открытых сверок отчёта одним запросом."""
        dates = {key: date.fromisoformat(note["review_on"]) for key, note in notes.items()
                 if note.get("review_on") and not note.get("follow_up") and (not self.require_initial or note.get("initial"))}
        if not dates:
            return {}
        rows = await session.execute(select(self.key_column, self.model).where(
            self.model.report_id == report.id, self.key_column.in_(dates), self.model.review_on.in_(set(dates.values())),
        ))
        saved = {(key, row.review_on): row for key, row in rows}
        moment = now or datetime.now(UTC)
        return {key: self._view(report, order, key, day, saved.get((key, day)), moment) for key, day in dates.items()}

    async def view_one(
        self, session: AsyncSession, report: Report, order: Order, key: str, day: date, revision: str,
    ) -> dict:
        """Читает согласие на сверку одной редакции упражнения."""
        row = await session.get(self.model, (report.id, key, day))
        return self._view(report, order, key, day, row, datetime.now(UTC), source_revision=revision)

    async def _scheduled(self, session: AsyncSession, report: Report, key: str, day: date) -> str | None:
        """Возвращает версию актуальной сверки, если её итог открыт."""
        if self.checkin_revision is not None:
            return await self.checkin_revision(session, report, key, day)
        if self.note_model is None:
            return None
        note = await session.get(self.note_model, (report.id, key))
        if note and note.review_on == day and not note.follow_up and (not self.require_initial or note.initial):
            return ""
        return None

    async def set(
        self, session: AsyncSession, report: Report, order: Order, key: str, day: date, enabled: bool,
        *, now: datetime | None = None, expected_revision: str | None = None,
    ) -> dict:
        """Меняет согласие под блокировкой заказа только для актуальной даты."""
        revision = await self._scheduled(session, report, key, day)
        if revision is None or (expected_revision is not None and not revision.startswith(expected_revision)):
            raise ValueError("Сверка изменилась. Открой наблюдение заново.")
        moment = now or datetime.now(UTC)
        row = await session.get(self.model, (report.id, key, day))
        if not enabled:
            if row:
                row.timezone = None
            return self._view(report, order, key, day, row, moment, source_revision=revision)
        view = self._view(report, order, key, day, row, moment, source_revision=revision)
        if not view["available"]:
            raise ValueError("Напоминание для этой сверки сейчас недоступно.")
        if row is None:
            row = self.model(report_id=report.id, review_on=day, **{self.key_column.key: key})
            session.add(row)
        if isinstance(row, SCHEDULE_REMINDERS):
            row.source_revision = revision
        row.timezone = view["timezone"]
        return self._view(report, order, key, day, row, moment, source_revision=revision)

    async def _target(
        self, session: AsyncSession, report_id: int, key: str, day: date, moment: datetime, *, claimed: bool,
    ) -> tuple[User, Reminder, InlineKeyboardButton] | None:
        """Перечитывает согласие и покупку под теми же блокировками, что читалка."""
        identity = (await session.execute(select(Report.bot_id, Report.user_id).where(Report.id == report_id))).one_or_none()
        if identity is None:
            return None
        owner = await session.get(User, identity.user_id, with_for_update={"key_share": True}, populate_existing=True)
        if not owner or owner.bot_id != identity.bot_id or owner.is_anonymized or not owner.telegram_id or owner.telegram_id <= 0:
            return None
        if self.for_month_journal:
            report = await paid_report_for_month_journal(session, identity.bot_id, owner.id, report_id, for_update=True)
            if report is None or report.status not in {"ready", "pdf_failed"}:
                return None
            order = await session.get(Order, report.order_id)
            if order is None:
                return None
        else:
            repository = ReportRepository(session)
            get_purchase = repository.get_readable_purchase if self.requires_saved_text else repository.get_owned_purchase
            purchase = await get_purchase(
                report_id=report_id, bot_id=identity.bot_id, user_id=owner.id, for_update=True,
            )
            if not purchase:
                return None
            report, order = purchase
            if not self.requires_saved_text and order.status not in {"paid", "completed"}:
                return None
        if not _order_allows_reminders(order) or not (button := self._button(report, key)):
            return None
        if not self.valid_key(report, key) or (revision := await self._scheduled(session, report, key, day)) is None:
            return None
        # Сверки упражнения блокируют отчёт, пока перечитываем согласие.
        row = await session.get(self.model, (report_id, key, day), populate_existing=True)
        if (not row or not row.timezone or row.sent_at or (row.attempted_at is not None) != claimed
                or not _in_window(row.timezone, day, moment)):
            return None
        if isinstance(row, SCHEDULE_REMINDERS) and row.source_revision != revision:
            return None
        active = await session.scalar(select(Bot.id).where(Bot.id == identity.bot_id, Bot.status == "active"))
        return (owner, row, button) if active is not None else None

    async def claim(
        self, sessions: async_sessionmaker[AsyncSession], report_id: int, key: str, day: date, moment: datetime,
    ) -> bool:
        """Резервирует попытку до сети, чтобы один срок не дал два сообщения."""
        async with sessions.begin() as session:
            if await self._target(session, report_id, key, day, moment, claimed=False) is None:
                return False
            result = await session.execute(update(self.model).where(
                self.model.report_id == report_id, self.key_column == key, self.model.review_on == day,
                self.model.timezone.is_not(None), self.model.attempted_at.is_(None),
            ).values(attempted_at=moment))
            return result.rowcount == 1

    async def deliver(
        self, sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None, claim: Claim | None = None,
    ) -> int:
        """Доставляет напоминания со свежей проверкой после резервирования."""
        if not _delivery_enabled():
            return 0
        reserve = claim or self.claim
        moment = now or datetime.now(UTC)
        utc_day = moment.astimezone(UTC).date()
        days = [utc_day + timedelta(days=offset) for offset in (-1, 0, 1)]
        async with sessions() as session:
            query = select(
                self.model.report_id, self.key_column, self.model.review_on, self.model.timezone,
            ).where(
                self.model.review_on.in_(days), self.model.timezone.is_not(None), self.model.attempted_at.is_(None),
            ).order_by(self.model.review_on, self.model.report_id, self.key_column)
            if self.queue_key_prefix is not None:
                query = query.where(self.key_column.startswith(self.queue_key_prefix, autoescape=True))
            queue = (await session.execute(query)).all()
        sent = 0
        for report_id, key, day, zone in queue:
            check_at = now or datetime.now(UTC)
            if not _in_window(zone, day, check_at):
                continue
            try:
                if not await reserve(sessions, report_id, key, day, check_at):
                    continue
                async with sessions.begin() as session:
                    target = await self._target(session, report_id, key, day, now or datetime.now(UTC), claimed=True)
                    if target is None:
                        continue
                    owner, row, button = target
                    keyboard = InlineKeyboardMarkup(inline_keyboard=[[button]])
                    result = await asyncio.wait_for(TelegramDeliveryService(session).send_message(
                        bot_id=owner.bot_id, telegram_id=owner.telegram_id,
                        text=self.text.format(day=day), reply_markup=keyboard,
                    ), timeout=10)
                    if result.ok:
                        row.sent_at = now or datetime.now(UTC)
                sent += int(result.ok)
            except Exception as exc:  # noqa: BLE001 - попытка уже сохранена
                logger.warning("%s reminder failed for report %s (%s)", self.kind, report_id, type(exc).__name__)
        return sent
