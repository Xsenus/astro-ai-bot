"""Считает агрегированную работу с пробами и выданными отчётами."""

from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import JSON, Interval, String, and_, case, cast, distinct, func, literal, or_, select, true, type_coerce
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.birth_profile import BirthProfile
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.report import (
    Report, ReportFirstStepFeedback, ReportReadingActivity, ReportReadingBookmark, ReportReadingPosition,
)
from app.models.report_house_note import ReportHouseNote
from app.models.report_month_note import ReportMonthNote
from app.models.report_practice import ReportPracticeProgress
from app.models.report_year_followup import ReportYearFollowup
from app.models.report_year_note import ReportYearNote
from app.models.saved_report_trial import SavedReportTrial
from app.models.solar_journal import SolarJournalNote, SolarReminder
from app.models.user import User
from app.services.astro.local_birth_time import load_birth_zone
from app.services.astro.numerology import REPORT_YEAR_MONTH_COUNT
from app.services.astro.solar_options import SOLAR_PRODUCTS
from app.services.reports.catalog import PAIR_PRODUCT, REPORT_EDITIONS
from app.services.reports.finance_focus import FINANCE_PRODUCT
from app.services.reports.interactive_practice import PRACTICE_RETURN_WINDOW, practice_review_day
from app.services.reports.month_journal import (
    ADDITIONAL_MONTH_PLAN, published_report_months, report_month_end, report_month_local_day,
)
from app.services.reports.month_practice import REPORT_MONTH_EXERCISES
from app.services.reports.practice_plan import PLANS
from app.services.reports.trial import TRIAL_STEPS

PAYMENT_MODES = {
    "live": "Рабочие",
    "test": "Тестовые",
    "unknown": "Без отметки среды",
    "all": "Все среды",
}
PAIR_EDITION = "relationship_pair_report"
PRACTICE_WEEKS = range(1, 5)
TRIAL_PURCHASE_WINDOW = timedelta(days=7)
TRIAL_CHANNELS = {"telegram": "Telegram и Mini App", "web": "Веб-витрина"}


def _edition_title(edition: str) -> str:
    """Показывает парную программу отдельной строкой в сводке."""
    return "Отношения для двоих" if edition == PAIR_EDITION else REPORT_EDITIONS[edition].topic


def _payment_mode():
    """Определяет среду по данным последнего подтверждённого платежа заказа."""
    mode_flags = {
        key: func.lower(cast(Payment.raw_payload[key].as_string(), String))
        for key in ("test_mode", "test", "testnet", "simulation")
    }
    test = or_(
        Order.web_payment_test.is_(True),
        Payment.provider.in_(("mock", "crypto_pay_testnet")),
        *(flag.in_(("true", "1")) for flag in mode_flags.values()),
    )
    live = or_(
        Order.web_payment_test.is_(False),
        and_(
            Payment.provider.in_(("telegram_stars", "prodamus")),
            mode_flags["test_mode"].in_(("false", "0")),
        ),
        (Payment.provider == "yookassa") & mode_flags["test"].in_(("false", "0")),
        (Payment.provider == "crypto_pay") & mode_flags["testnet"].in_(("false", "0")),
    )
    return (
        select(case((test, "test"), (live, "live"), else_="unknown"))
        .where(
            Payment.order_id == Order.id,
            Payment.bot_id == Order.bot_id,
            Payment.status == "succeeded",
        )
        .order_by(Payment.created_at.desc(), Payment.id.desc())
        .limit(1)
        .correlate(Order)
        .scalar_subquery()
    )


async def saved_trial_engagement(
    session: AsyncSession, *, bot_id: int, days: int, mode: str, now: datetime,
) -> list[dict]:
    """Считает сверки и сопоставляет покупки с пробами по программе и месту сохранения."""
    trial = SavedReportTrial
    pair = (Product.code == PAIR_PRODUCT) & trial.partner_id.is_not(None)
    telegram = User.telegram_id > 0
    web = User.telegram_id.is_(None) & User.web_session_digest.is_not(None)
    trials = (
        select(
            trial.id.label("trial_id"), trial.user_id, User.bot_id, trial.product_id, trial.profile_id, trial.partner_id,
            trial.created_at.label("saved_at"), (trial.text != "").label("has_note"),
            trial.review_on.is_not(None).label("has_review_date"),
            (trial.review_text != "").label("has_review_result"),
            case((telegram, "telegram"), else_="web").label("channel"),
            case((pair, PAIR_EDITION), else_=Product.code).label("edition"),
        ).select_from(trial).join(User, User.id == trial.user_id).join(Product, Product.id == trial.product_id)
        .where(telegram | web, Product.code.in_(TRIAL_STEPS), trial.created_at.between(now - timedelta(days=days), now))
    )
    if bot_id:
        trials = trials.where(User.bot_id == bot_id)
    cohort = trials.cte("saved_trial_cohort")

    if session.get_bind().dialect.name == "sqlite":
        deadline = func.julianday(cohort.c.saved_at, f"+{TRIAL_PURCHASE_WINDOW.days} days")
        within_window = func.julianday(Order.paid_at) <= deadline
    else:
        within_window = Order.paid_at - cohort.c.saved_at <= literal(TRIAL_PURCHASE_WINDOW, type_=Interval())
    continued = (cohort.c.edition == FINANCE_PRODUCT) & (
        cast(Order.finance_trial["trial_id"].as_string(), String) == cast(cohort.c.trial_id, String)
    )
    linked = (Order.source_trial_id == cohort.c.trial_id) | continued
    payment_mode = _payment_mode()
    purchased = (
        select(
            cohort.c.trial_id,
            func.max(case((within_window, 1), else_=0)).label("paid_in_week"),
            func.max(case((within_window & ReportPracticeProgress.week_results.is_not(None), 1), else_=0)).label("with_result"),
            func.max(case((linked, 1), else_=0)).label("from_trial"),
            func.max(case((continued, 1), else_=0)).label("continued"),
        ).select_from(cohort).join(Order, and_(
            Order.user_id == cohort.c.user_id, Order.bot_id == cohort.c.bot_id, Order.product_id == cohort.c.product_id,
            Order.birth_profile_id == cohort.c.profile_id,
            Order.partner_profile_id.is_not_distinct_from(cohort.c.partner_id),
        )).outerjoin(Report, and_(Report.order_id == Order.id, Report.bot_id == Order.bot_id, Report.user_id == Order.user_id))
        .outerjoin(ReportPracticeProgress, ReportPracticeProgress.report_id == Report.id)
        .where(
            Order.amount > 0, Order.status.in_(("paid", "completed", "pdf_failed", "failed_quality_check")),
            Order.paid_at.between(cohort.c.saved_at, now), within_window | linked,
            payment_mode.is_not(None) if mode == "all" else payment_mode == mode,
        ).group_by(cohort.c.trial_id).cte("trial_purchases")
    )
    owner = distinct(cohort.c.user_id)
    paid = purchased.c.paid_in_week == 1
    mature = cohort.c.saved_at <= now - TRIAL_PURCHASE_WINDOW
    counts = (
        select(
            cohort.c.edition, cohort.c.channel, func.count(owner).label("saved"),
            func.count(owner).filter(cohort.c.has_note).label("with_note"),
            func.count(owner).filter(cohort.c.has_review_date).label("scheduled"),
            func.count(owner).filter(cohort.c.has_review_result).label("reviewed"),
            func.count(owner).filter(paid).label("paid"), func.count(owner).filter(purchased.c.with_result == 1).label("with_result"),
            func.count(owner).filter(purchased.c.from_trial == 1).label("from_trial"),
            func.count(owner).filter(purchased.c.continued == 1).label("continued"),
            func.count(owner).filter(mature).label("mature"), func.count(owner).filter(mature & paid).label("mature_paid"),
        ).select_from(cohort).outerjoin(purchased, purchased.c.trial_id == cohort.c.trial_id)
        .group_by(cohort.c.edition, cohort.c.channel).order_by(cohort.c.edition, cohort.c.channel)
    )
    rows = (await session.execute(counts)).mappings()
    return [
        {**row, "title": _edition_title(row["edition"]),
         "channel_title": TRIAL_CHANNELS[row["channel"]],
         "continued": row["continued"] if row["edition"] == FINANCE_PRODUCT else None,
         "percent": round(100 * row["mature_paid"] / row["mature"]) if row["mature"] else None}
        for row in rows
    ]


def _issued_report_cohort(*, bot_id: int, days: int, mode: str, now: datetime, product_codes):
    """Формирует общий набор выданных платных отчётов с фильтром среды оплаты."""
    issued_at = func.coalesce(Order.completed_at, Report.created_at)
    pair = (Report.product_code == PAIR_PRODUCT) & Order.partner_profile_id.is_not(None)
    edition = case((pair, PAIR_EDITION), else_=Report.product_code)
    included = (
        select(
            Report.id.label("report_id"), edition.label("edition"), Report.user_id, Order.birth_profile_id,
            issued_at.label("issued_at"), _payment_mode().label("mode"),
        )
        .select_from(Report)
        .join(Order, and_(
            Order.id == Report.order_id,
            Order.bot_id == Report.bot_id,
            Order.user_id == Report.user_id,
        ))
        .where(
            Report.status == "ready", Report.pdf_file_path.is_not(None), Report.pdf_file_path != "",
            Order.status == "completed", Order.amount > 0, Report.product_code.in_(product_codes),
            issued_at >= now - timedelta(days=days), issued_at <= now,
        )
    )
    if bot_id:
        included = included.where(Report.bot_id == bot_id)
    issued = included.subquery()
    selected = select(issued).where(issued.c.mode.is_not(None))
    if mode != "all":
        selected = selected.where(issued.c.mode == mode)
    return selected.cte("report_cohort")


async def report_engagement(
    session: AsyncSession, *, bot_id: int, days: int, mode: str, now: datetime,
) -> list[dict]:
    """Возвращает числа аккаунтов по программам без чтения текстов заметок."""
    progress = ReportPracticeProgress
    cohort = _issued_report_cohort(bot_id=bot_id, days=days, mode=mode, now=now, product_codes=PLANS)
    buyer = cohort.c.user_id
    mature = progress.first_activity_at <= now - PRACTICE_RETURN_WINDOW
    started = or_(
        progress.first_activity_at.is_not(None), progress.starts_on.is_not(None),
        progress.completed_mask > 0, progress.week_results.is_not(None),
    )
    statement = select(
        cohort.c.edition,
        func.count().label("pdfs"),
        func.count(distinct(buyer)).label("buyers"),
        func.count(distinct(buyer)).filter(started).label("started"),
        func.count(distinct(buyer)).filter(progress.week_results.is_not(None)).label("with_result"),
        func.count(distinct(buyer)).filter(mature).label("eligible"),
        func.count(distinct(buyer)).filter(mature & progress.week_return_at.is_not(None)).label("returned"),
    ).select_from(cohort).outerjoin(progress, progress.report_id == cohort.c.report_id).group_by(cohort.c.edition)
    rows = (await session.execute(statement.order_by(cohort.c.edition))).mappings()
    return [
        {
            **row,
            "title": _edition_title(row["edition"]),
            "percent": round(100 * row["returned"] / row["eligible"]) if row["eligible"] else None,
        }
        for row in rows
    ]


async def reading_report_engagement(
    session: AsyncSession, *, bot_id: int, days: int, mode: str, now: datetime,
) -> list[dict]:
    """Считает открытия и недельные возвраты к читалке по программам."""
    cohort = _issued_report_cohort(bot_id=bot_id, days=days, mode=mode, now=now, product_codes=PLANS)
    activity = ReportReadingActivity
    buyer = distinct(cohort.c.user_id)
    started = activity.first_opened_at.is_not(None)
    position = select(ReportReadingPosition.report_id).where(ReportReadingPosition.report_id == cohort.c.report_id).exists()
    bookmarked = select(ReportReadingBookmark.report_id).where(ReportReadingBookmark.report_id == cohort.c.report_id).exists()
    opened = started | position | bookmarked
    mature = activity.first_opened_at <= now - PRACTICE_RETURN_WINDOW
    results = select(ReportPracticeProgress.report_id).where(
        ReportPracticeProgress.report_id == cohort.c.report_id, ReportPracticeProgress.week_results.is_not(None),
    ).exists()
    statement = select(
        cohort.c.edition,
        func.count(buyer).label("buyers"),
        func.count(buyer).filter(opened).label("opened"),
        func.count(buyer).filter(bookmarked).label("bookmarked"),
        func.count(buyer).filter(opened & results).label("with_result"),
        func.count(buyer).filter(mature).label("eligible"),
        func.count(buyer).filter(mature & activity.week_return_at.is_not(None)).label("returned"),
    ).select_from(cohort).join(User, User.id == cohort.c.user_id).outerjoin(
        activity, activity.report_id == cohort.c.report_id,
    ).where(User.telegram_id > 0).group_by(cohort.c.edition).order_by(cohort.c.edition)
    return [
        {**row, "title": _edition_title(row["edition"]),
         "percent": round(100 * row["returned"] / row["eligible"]) if row["eligible"] else None}
        for row in (await session.execute(statement)).mappings()
    ]


async def first_step_report_engagement(
    session: AsyncSession, *, bot_id: int, days: int, mode: str, now: datetime,
) -> list[dict]:
    """Считает текущие ответы по программам и выбранной среде."""
    cohort = _issued_report_cohort(bot_id=bot_id, days=days, mode=mode, now=now, product_codes=PLANS)
    feedback = ReportFirstStepFeedback
    statement = select(
        cohort.c.edition, func.count().label("issued"), func.count(feedback.answer).label("answered"),
        func.count().filter(feedback.answer == "found").label("found"),
        func.count().filter(feedback.answer == "example").label("example"),
        func.count().filter(feedback.answer == "find").label("find"),
    ).select_from(cohort).outerjoin(
        feedback, feedback.report_id == cohort.c.report_id,
    ).group_by(cohort.c.edition).order_by(cohort.c.edition)
    return [{**row, "title": _edition_title(row["edition"])} for row in (await session.execute(statement)).mappings()]


async def house_report_engagement(
    session: AsyncSession, *, bot_id: int, days: int, mode: str, now: datetime,
) -> list[dict]:
    """Считает покупателей с первым и обоими наблюдениями по одному дому."""
    cohort = _issued_report_cohort(
        bot_id=bot_id, days=days, mode=mode, now=now,
        product_codes=[code for code in REPORT_EDITIONS if code != "free_mini_report"],
    )
    buyer = cohort.c.user_id
    initial = ReportHouseNote.initial != ""
    repeated = initial & (ReportHouseNote.follow_up != "")
    statement = (
        select(
            cohort.c.edition,
            func.count(distinct(buyer)).label("buyers"),
            func.count(distinct(buyer)).filter(initial).label("started"),
            func.count(distinct(buyer)).filter(repeated).label("repeated"),
        )
        .select_from(cohort)
        .outerjoin(ReportHouseNote, ReportHouseNote.report_id == cohort.c.report_id)
        .group_by(cohort.c.edition)
        .order_by(cohort.c.edition)
    )
    return [
        {**row, "title": _edition_title(row["edition"]),
         "percent": round(100 * row["repeated"] / row["started"]) if row["started"] else None}
        for row in (await session.execute(statement)).mappings()
    ]


def _practice_entries(column, *, postgres: bool):
    """Раскрывает сохранённые элементы, сохраняя безопасное извлечение полей на обеих СУБД."""
    if postgres:
        array = case(
            (func.json_typeof(column) == "array", column),
            else_=cast(literal("[]"), JSON),
        )
        entries = func.json_array_elements(array).table_valued("value")
        entry = type_coerce(entries.c.value, JSON)
    else:
        array = case(
            (func.json_type(column) == "array", column), else_=literal("[]"),
        )
        entries = func.json_each(array).table_valued("value", "type")
        entry = type_coerce(case((entries.c.type == "object", entries.c.value), else_=literal("{}")), JSON)
    return entries, entry


def _practice_note_masks(cohort, *, postgres: bool):
    """Возвращает маску недель с записью текущей версии, без выдачи текста заметок."""
    progress = ReportPracticeProgress
    entries, entry = _practice_entries(progress.week_results, postgres=postgres)
    week = cast(entry["week"].as_string(), String)
    flag = case({str(number): 1 << (number - 1) for number in PRACTICE_WEEKS}, value=week, else_=0)
    return (
        select(progress.report_id, func.sum(distinct(flag)).label("mask"))
        .select_from(cohort)
        .join(progress, progress.report_id == cohort.c.report_id)
        .join(entries, true())
        .where(entry["plan_key"].as_string() == progress.plan_key, func.length(func.trim(entry["text"].as_string())) > 0)
        .group_by(progress.report_id)
        .subquery()
    )


def _practice_zone(reminder_zone: str | None, birth_zone: str | None):
    """Использует часовой пояс плана, затем место рождения и UTC."""
    for name in (reminder_zone, birth_zone):
        if name:
            try:
                return load_birth_zone(name)
            except ValueError:
                continue
    return UTC


async def weekly_report_engagement(
    session: AsyncSession, *, bot_id: int, days: int, mode: str, now: datetime,
) -> list[dict]:
    """Сравнивает четыре недели по завершившимся сверкам сохранённых планов."""
    progress = ReportPracticeProgress
    cohort = _issued_report_cohort(bot_id=bot_id, days=days, mode=mode, now=now, product_codes=PLANS)
    notes = _practice_note_masks(cohort, postgres=session.get_bind().dialect.name == "postgresql")
    statement = (
        select(cohort.c.edition, cohort.c.issued_at, progress.starts_on, progress.first_activity_at,
               progress.reminder_timezone, BirthProfile.timezone, progress.completed_mask, notes.c.mask)
        .select_from(cohort)
        .join(progress, progress.report_id == cohort.c.report_id)
        .outerjoin(BirthProfile, (BirthProfile.id == cohort.c.birth_profile_id) & (BirthProfile.user_id == cohort.c.user_id))
        .outerjoin(notes, notes.c.report_id == cohort.c.report_id)
        .where(or_(progress.starts_on.is_not(None), progress.first_activity_at.is_not(None)))
    )
    stats = {}
    for edition, issued, start, first, reminder_zone, birth_zone, completed, written in await session.execute(statement):
        if edition not in stats:
            stats[edition] = [{"number": week, "elapsed": 0, "acted": 0, "completed": 0, "written": 0}
                              for week in PRACTICE_WEEKS]
        zone = _practice_zone(reminder_zone, birth_zone)
        today = now.astimezone(zone).date()
        issued_on = (issued if issued.tzinfo else issued.replace(tzinfo=UTC)).astimezone(zone).date()
        if start is None:
            start = (first if first.tzinfo else first.replace(tzinfo=UTC)).astimezone(zone).date()
        if start >= today:
            continue
        for cell in stats[edition]:
            if not issued_on <= practice_review_day(start, cell["number"]) < today:
                continue
            bit = 1 << (cell["number"] - 1)
            marked = bool(completed & bit)
            saved = bool((written or 0) & bit)
            cell["elapsed"] += 1
            cell["acted"] += int(marked or saved)
            cell["completed"] += int(marked)
            cell["written"] += int(saved)
    return [{"edition": edition, "title": _edition_title(edition), "weeks": stats[edition]} for edition in sorted(stats)]


async def repeat_report_engagement(
    session: AsyncSession, *, bot_id: int, days: int, mode: str, now: datetime,
) -> list[dict]:
    """Считает повторы по сохранённым датам и состояниям без получения текстов результатов."""
    progress = ReportPracticeProgress
    cohort = _issued_report_cohort(bot_id=bot_id, days=days, mode=mode, now=now, product_codes=PLANS)
    entries, entry = _practice_entries(progress.repeat_reviews, postgres=session.get_bind().dialect.name == "postgresql")
    day = entry["day"].as_string()
    result = entry["result"].as_string()
    finished = func.length(func.trim(result)) > 0
    active = (result == "") & (entry["plan_key"].as_string() == progress.plan_key)
    statement = (
        select(cohort.c.edition, cohort.c.user_id, day, finished, progress.reminder_timezone, BirthProfile.timezone)
        .select_from(cohort)
        .join(progress, progress.report_id == cohort.c.report_id)
        .outerjoin(BirthProfile, (BirthProfile.id == cohort.c.birth_profile_id) & (BirthProfile.user_id == cohort.c.user_id))
        .join(entries, true())
        .where(day.is_not(None), or_(active, finished))
    )
    totals = defaultdict(Counter)
    buyers = defaultdict(set)
    for edition, buyer, scheduled_day, saved, reminder_zone, birth_zone in await session.execute(statement):
        try:
            repeat_on = date.fromisoformat(scheduled_day)
        except (TypeError, ValueError):
            continue
        buyers[edition].add(buyer)
        if saved:
            totals[edition]["finished"] += 1
        else:
            today = now.astimezone(_practice_zone(reminder_zone, birth_zone)).date()
            totals[edition]["future" if repeat_on > today else "due"] += 1
    rows = []
    for edition in sorted(totals):
        counts = totals[edition]
        eligible = counts["finished"] + counts["due"]
        rows.append({
            "edition": edition, "title": _edition_title(edition), "buyers": len(buyers[edition]),
            "future": counts["future"], "due": counts["due"], "finished": counts["finished"],
            "eligible": eligible, "percent": round(100 * counts["finished"] / eligible) if eligible else None,
        })
    return rows


def _solar_review_days(planner: dict | None, issued_at: datetime, now: datetime) -> set[int] | None:
    """Выбирает прошедшие сверки, на дату которых отчёт уже был доступен."""
    if not isinstance(planner, dict) or not isinstance(planner.get("periods"), list) or len(planner["periods"]) != 12:
        return None
    try:
        zone = load_birth_zone(planner["timezone"])
        issued = issued_at if issued_at.tzinfo is not None else issued_at.replace(tzinfo=UTC)
        first_day = issued.astimezone(zone).date()
        today = now.astimezone(zone).date()
        dates = {item["number"]: date.fromisoformat(item["review_date"]) for item in planner["periods"]}
    except (KeyError, TypeError, ValueError):
        return None
    if set(dates) != set(range(1, 13)):
        return None
    return {number for number, day in dates.items() if first_day <= day < today}


async def solar_report_engagement(
    session: AsyncSession, *, bot_id: int, days: int, mode: str, now: datetime,
) -> dict:
    """Считает использование двенадцати сверок по отчётам, читая только отметки."""
    cohort = _issued_report_cohort(bot_id=bot_id, days=days, mode=mode, now=now, product_codes=SOLAR_PRODUCTS)
    note_mask = func.sum(case(
        {number: 1 << (number - 1) for number in range(1, 13)},
        value=SolarJournalNote.period, else_=0,
    ))
    notes = (
        select(SolarJournalNote.report_id, note_mask.label("mask"))
        .join(cohort, cohort.c.report_id == SolarJournalNote.report_id)
        .where(SolarJournalNote.has_observation.is_(True))
        .group_by(SolarJournalNote.report_id)
        .subquery()
    )
    statement = (
        select(
            cohort.c.edition, cohort.c.issued_at, Report.chart_data["solar_months"],
            notes.c.mask, SolarReminder.timezone.is_not(None),
        )
        .select_from(cohort)
        .join(Report, Report.id == cohort.c.report_id)
        .outerjoin(notes, notes.c.report_id == cohort.c.report_id)
        .outerjoin(SolarReminder, SolarReminder.report_id == cohort.c.report_id)
    )
    rows = {
        code: {"title": REPORT_EDITIONS[code].topic, "pdfs": 0, "planners": 0, "with_notes": 0, "multiple": 0, "reminders": 0}
        for code in sorted(SOLAR_PRODUCTS)
    }
    periods = [{"number": number, "elapsed": 0, "written": 0} for number in range(1, 13)]
    for edition, issued_at, planner, mask, subscribed in await session.execute(statement):
        stats = rows[edition]
        stats["pdfs"] += 1
        elapsed = _solar_review_days(planner, issued_at, now)
        if elapsed is None:
            continue
        stats["planners"] += 1
        mask = mask or 0
        stats["with_notes"] += int(bool(mask))
        stats["multiple"] += int(mask.bit_count() > 1)
        stats["reminders"] += int(subscribed)
        for number in elapsed:
            periods[number - 1]["elapsed"] += 1
            periods[number - 1]["written"] += int(bool(mask & (1 << (number - 1))))
    return {"rows": [row for row in rows.values() if row["pdfs"]], "periods": periods}


async def monthly_report_engagement(
    session: AsyncSession, *, bot_id: int, days: int, mode: str, now: datetime,
) -> dict:
    """Считает месячные шаги и итоги по датам и признакам заполнения."""
    cohort = _issued_report_cohort(
        bot_id=bot_id, days=days, mode=mode, now=now, product_codes=REPORT_MONTH_EXERCISES,
    )
    has_result = ReportMonthNote.text != ""
    has_intention = ReportMonthNote.intention != ""
    notes = (
        select(
            ReportMonthNote.report_id, ReportMonthNote.period,
            has_result.label("has_result"), has_intention.label("has_intention"),
            ReportMonthNote.intention_recorded_at, ReportMonthNote.result_recorded_at, ReportMonthNote.review_on,
        )
        .join(cohort, cohort.c.report_id == ReportMonthNote.report_id)
        .where(or_(has_result, has_intention))
    )
    notes_by_report = defaultdict(dict)
    for note in await session.execute(notes):
        notes_by_report[note.report_id][note.period] = note
    statement = (
        select(
            cohort.c.report_id, cohort.c.edition, Report.product_code, cohort.c.issued_at,
            Report.chart_data["numerology"], Report.chart_data["pair_numerology"],
        )
        .select_from(cohort)
        .join(Report, Report.id == cohort.c.report_id)
    )
    rows = {edition: {
        "edition": edition, "title": _edition_title(edition),
        "pdfs": 0, "journals": 0, "with_notes": 0, "multiple": 0, "continuation": 0,
    } for edition in sorted((*REPORT_MONTH_EXERCISES, PAIR_EDITION))}
    steps = {edition: {
        "edition": edition, "title": row["title"], "planned": 0, "with_result": 0,
        "dated_results": 0, "later_day": 0, "past_without_result": 0,
    } for edition, row in rows.items()}
    periods = [{"number": number, "elapsed": 0, "written": 0} for number in range(1, REPORT_YEAR_MONTH_COUNT + 1)]
    for report_id, edition, product_code, issued_at, personal, pair in await session.execute(statement):
        stats = rows[edition]
        stats["pdfs"] += 1
        numbers = pair or personal
        months = published_report_months(product_code, numbers, paired=bool(pair))
        if not months:
            continue
        stats["journals"] += 1
        saved = notes_by_report[report_id]
        available = {month["period"] for month in months
                     if (note := saved.get(month["period"])) and note.has_result}
        stats["with_notes"] += int(bool(available))
        stats["multiple"] += int(len(available) > 1)
        stats["continuation"] += int(any(month["period"] in available and not month["from_pdf"] for month in months))
        issued_on = report_month_local_day(numbers, issued_at)
        today = report_month_local_day(numbers, now)
        step_stats = steps[edition]
        for stats_period, month in zip(periods, months):
            period = month["period"]
            note = saved.get(period)
            review_on = (note.review_on if note else None) or report_month_end(period)
            elapsed = issued_on <= review_on < today
            if elapsed:
                stats_period["elapsed"] += 1
                stats_period["written"] += int(period in available)
            if note is None or not note.has_intention:
                continue
            step_stats["planned"] += 1
            step_stats["with_result"] += int(note.has_result)
            step_stats["past_without_result"] += int(elapsed and not note.has_result)
            if note.has_result and note.intention_recorded_at and note.result_recorded_at:
                start = report_month_local_day(numbers, note.intention_recorded_at)
                end = report_month_local_day(numbers, note.result_recorded_at)
                if start <= end <= today:
                    step_stats["dated_results"] += 1
                    step_stats["later_day"] += int(start < end)
    return {
        "rows": [row for row in rows.values() if row["pdfs"]], "periods": periods,
        "steps": [steps[edition] for edition, row in rows.items() if row["journals"]],
    }


async def annual_followup_engagement(
    session: AsyncSession, *, bot_id: int, days: int, mode: str, now: datetime,
) -> list[dict]:
    """Считает годовые итоги и назначенные сверки без загрузки личных записей."""
    cohort = _issued_report_cohort(
        bot_id=bot_id, days=days, mode=mode, now=now, product_codes=REPORT_MONTH_EXERCISES,
    )
    note, followup = ReportYearNote, ReportYearFollowup
    snapshot = Report.chart_data
    additional = snapshot[ADDITIONAL_MONTH_PLAN]["numbers"]
    pair = snapshot["pair_numerology"]
    timezone = case(
        (additional["months"][0]["period"].as_string().is_not(None), additional["timezone"].as_string()),
        (pair["months"][0]["period"].as_string().is_not(None), pair["timezone"].as_string()),
        else_=snapshot["numerology"]["timezone"].as_string(),
    )
    has_summary = note.summary != ""
    has_result = followup.result != ""
    has_step = or_(note.next_step != "", followup.report_id.is_not(None))
    statement = (
        select(cohort.c.edition, has_summary, has_step, followup.review_on, has_result, timezone)
        .select_from(cohort)
        .join(Report, Report.id == cohort.c.report_id)
        .outerjoin(note, note.report_id == cohort.c.report_id)
        .outerjoin(followup, followup.report_id == cohort.c.report_id)
        .where(or_(has_summary, has_step), or_(Report.quality_status.is_(None), Report.quality_status == "passed"))
        .order_by(cohort.c.edition)
    )
    rows = {}
    for edition, summary, step, review_on, result, zone in await session.execute(statement):
        if edition not in rows:
            rows[edition] = {
                "edition": edition, "title": _edition_title(edition), "with_summary": 0, "with_step": 0,
                "scheduled": 0, "with_result": 0, "past_without_result": 0,
            }
        stats = rows[edition]
        stats["with_summary"] += bool(summary)
        stats["with_step"] += bool(step)
        if review_on is not None:
            stats["scheduled"] += 1
            stats["with_result"] += bool(result)
            if not result and review_on < report_month_local_day({"timezone": zone}, now):
                stats["past_without_result"] += 1
    return list(rows.values())
