"""Русский комментарий: модуль `app/repositories/reports.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, joinedload

from app.models.birth_profile import BirthProfile
from app.models.order import Order
from app.models.report import Report
from app.services.reports.order_history import can_read_saved_report, has_successful_payment

PDF_LIBRARY_PAGE_SIZE = 50


class ReportRepository:
    """Русский комментарий: класс `ReportRepository` в `app/repositories/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/repositories/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def get(self, report_id: int) -> Report | None:
        """Русский комментарий: функция `get` в `app/repositories/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.session.get(Report, report_id)

    async def get_for_user(
        self, *, report_id: int, bot_id: int, user_id: int, for_update: bool = False,
    ) -> Report | None:
        """Русский комментарий: функция `get_for_user` в `app/repositories/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        stmt = select(Report).where(
            Report.id == report_id, Report.bot_id == bot_id, Report.user_id == user_id,
            ~Report.order.has(Order.status == "refunded"),
        )
        if for_update:
            stmt = stmt.with_for_update(key_share=True).execution_options(populate_existing=True)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_readable_purchase(
        self, *, report_id: int, bot_id: int, user_id: int, for_update: bool = False,
    ) -> tuple[Report, Order] | None:
        """Открывает сохранённый текст только владельцу действующей покупки."""
        purchase = await self.get_owned_purchase(
            report_id=report_id, bot_id=bot_id, user_id=user_id, for_update=for_update,
        )
        if purchase:
            report, order = purchase
            if can_read_saved_report(order.status, report.status, report.quality_status, bool((report.content_text or "").strip())):
                return report, order
        return None

    async def get_owned_purchase(
        self, *, report_id: int, bot_id: int, user_id: int, for_update: bool = False,
    ) -> tuple[Report, Order] | None:
        """Находит отчёт и его заказ по проверенным владельцу и боту."""
        query = select(Report, Order).join(Order, Report.order_id == Order.id).where(
            Report.id == report_id, Report.bot_id == bot_id, Report.user_id == user_id,
            Order.bot_id == bot_id, Order.user_id == user_id, Report.product_code != "free_mini_report",
        )
        if for_update:
            query = query.with_for_update(of=Order).execution_options(populate_existing=True)
        row = (await self.session.execute(query)).one_or_none()
        return (row[0], row[1]) if row is not None else None

    async def get_by_order(
        self,
        order_id: int | None = None,
        *,
        bot_id: int | None = None,
        product_code: str | None = None,
        for_update: bool = False,
    ) -> Report | None:
        """Русский комментарий: функция `get_by_order` в `app/repositories/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if order_id is None:
            raise ValueError("order_id is required")
        stmt = select(Report).where(Report.order_id == order_id)
        if bot_id is not None:
            stmt = stmt.where(Report.bot_id == bot_id)
        if product_code:
            stmt = stmt.where(Report.product_code == product_code)
        stmt = stmt.order_by(Report.created_at.desc(), Report.id.desc()).limit(1)
        if for_update:
            stmt = stmt.with_for_update(key_share=True).execution_options(populate_existing=True)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_order_id(self, order_id: int) -> Report | None:
        """Русский комментарий: функция `get_by_order_id` в `app/repositories/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.session.execute(
            select(Report).where(Report.order_id == order_id).order_by(Report.created_at.desc(), Report.id.desc()).limit(1)
        )
        return result.scalars().first()

    async def create(self, report: Report) -> Report:
        """Русский комментарий: функция `create` в `app/repositories/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session.add(report)
        await self.session.flush()
        return report

    async def list(
        self,
        bot_id: int | None = None,
        user_id: int | None = None,
        status: str | None = None,
    ) -> list[Report]:
        """Русский комментарий: функция `list` в `app/repositories/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        stmt = select(Report).order_by(Report.created_at.desc(), Report.id.desc())
        if bot_id is not None:
            stmt = stmt.where(Report.bot_id == bot_id)
        if user_id is not None:
            stmt = stmt.where(Report.user_id == user_id)
        if status is not None:
            stmt = stmt.where(Report.status == status)
        result = await self.session.execute(stmt)
        return list(result.scalars())

    def _owned_report_list(self, *, bot_id: int, user_id: int):
        """Готовит список отчётов и загружает только связанные анкеты владельца."""
        order = joinedload(Report.order.and_(Order.bot_id == bot_id, Order.user_id == user_id))
        owned = (BirthProfile.bot_id == bot_id, BirthProfile.user_id == user_id)
        return (
            select(Report).where(
                Report.bot_id == bot_id, Report.user_id == user_id, ~Report.order.has(Order.status == "refunded"),
            )
            .options(
                order.joinedload(Order.birth_profile.and_(*owned)),
                order.joinedload(Order.partner_profile.and_(*owned)),
            )
            .order_by(Report.created_at.desc(), Report.id.desc())
        )

    async def list_for_user(self, *, bot_id: int, user_id: int) -> list[Report]:
        """Загружает документы пользователя для очереди Telegram."""
        return list(await self.session.scalars(self._owned_report_list(bot_id=bot_id, user_id=user_id)))

    async def pdf_library_page(
        self, *, bot_id: int, user_id: int, before: int | None = None, include_report_id: int | None = None,
    ) -> tuple[list[Report], int | None, int | None] | None:
        """Возвращает страницу, границу следующей страницы и отдельно добавленный отчёт по ссылке."""
        recorded_pdf = and_(
            Report.status != "pdf_failed", Report.pdf_file_path != "", ~Report.order.has(Order.status == "pdf_failed"),
        )
        recoverable = and_(
            Report.status.in_(("ready", "pdf_failed")), Report.quality_status == "passed",
            func.trim(Report.content_text) != "",
            Report.order.has(and_(Order.status.in_(("completed", "pdf_failed")), Order.amount > 0,
                                  has_successful_payment())),
        )
        stmt = self._owned_report_list(bot_id=bot_id, user_id=user_id).where(recorded_pdf | recoverable)
        boundary = None
        if before is not None:
            anchor = aliased(Report)
            boundary = and_(anchor.id == before, anchor.bot_id == bot_id, anchor.user_id == user_id)
            stmt = stmt.join(anchor, boundary).where(or_(
                Report.created_at < anchor.created_at,
                and_(Report.created_at == anchor.created_at, Report.id < anchor.id),
            ))
        rows = list(await self.session.scalars(stmt.limit(PDF_LIBRARY_PAGE_SIZE + 1)))
        if not rows and boundary is not None and await self.session.scalar(select(anchor.id).where(boundary)) is None:
            return None
        reports = rows[:PDF_LIBRARY_PAGE_SIZE]
        next_before = reports[-1].id if len(rows) > PDF_LIBRARY_PAGE_SIZE else None
        linked_id = None
        if include_report_id is not None and all(report.id != include_report_id for report in reports):
            linked = await self.session.scalar(stmt.where(Report.id == include_report_id, Report.status.in_(("ready", "pdf_failed"))))
            if linked is not None:
                reports.append(linked)
                linked_id = linked.id
        return reports, next_before, linked_id

    def _ready_mini_reports(self, *, bot_id: int, user_id: int):
        """Ограничивает мини-разборы готовыми заказами и анкетами владельца."""
        return select(Order.birth_profile_id).select_from(Order).join(Report, Report.order_id == Order.id).where(
            Order.bot_id == bot_id, Order.user_id == user_id, Order.status == "completed",
            Order.birth_profile_id.is_not(None), Report.bot_id == bot_id, Report.user_id == user_id,
            Report.product_code == "free_mini_report", Report.status.in_(("ready", "completed")),
            Report.content_text.is_not(None), Report.content_text != "",
        )

    async def mini_report_profile_ids(self, *, bot_id: int, user_id: int) -> set[int]:
        """Получает номера анкет с мини-разборами без загрузки их текста."""
        return set(await self.session.scalars(self._ready_mini_reports(bot_id=bot_id, user_id=user_id).distinct()))

    async def latest_mini_report_text(self, *, bot_id: int, user_id: int, profile_id: int) -> str | None:
        """Читает последний готовый текст для уже проверенной анкеты владельца."""
        report = await self.latest_mini_report(bot_id=bot_id, user_id=user_id, profile_id=profile_id)
        return report.content_text if report else None

    async def latest_mini_report(self, *, bot_id: int, user_id: int, profile_id: int) -> Report | None:
        """Загружает последний готовый разбор для одной анкеты."""
        query = self._ready_mini_reports(bot_id=bot_id, user_id=user_id).with_only_columns(Report)
        return await self.session.scalar(query.where(Order.birth_profile_id == profile_id)
                                         .order_by(Report.created_at.desc(), Report.id.desc()).limit(1))

    async def mini_report_chart(self, *, bot_id: int, user_id: int, report_id: int):
        """Читает снимок конкретного мини-разбора вместе с именем выбранной анкеты."""
        query = self._ready_mini_reports(bot_id=bot_id, user_id=user_id).with_only_columns(
            Report.chart_data, BirthProfile.name,
        ).join(BirthProfile, BirthProfile.id == Order.birth_profile_id).where(
            Report.id == report_id, BirthProfile.bot_id == bot_id, BirthProfile.user_id == user_id,
        )
        return (await self.session.execute(query)).one_or_none()

    async def mini_report_choices(self, *, bot_id: int, user_id: int, limit: int, offset: int) -> list:
        """Выбирает один последний мини-разбор на анкету для меню Telegram."""
        recent = self._ready_mini_reports(bot_id=bot_id, user_id=user_id).with_only_columns(
            Order.birth_profile_id.label("profile_id"), func.max(Report.id).label("report_id"),
        ).group_by(Order.birth_profile_id).subquery()
        query = select(recent.c.report_id, BirthProfile).join(BirthProfile, BirthProfile.id == recent.c.profile_id).where(
            BirthProfile.bot_id == bot_id, BirthProfile.user_id == user_id,
        ).order_by(recent.c.report_id.desc()).limit(limit).offset(offset)
        return (await self.session.execute(query)).all()
