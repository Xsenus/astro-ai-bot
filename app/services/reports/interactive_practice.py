"""Определяет план для готового отчёта и выводит состояние работы с ним."""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from secrets import token_hex
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.birth_profile import BirthProfile
from app.models.order import Order
from app.models.report import Report
from app.models.report_finance_note import ReportFinanceNote
from app.models.report_practice import ReportCheckinReminder, ReportPracticeProgress
from app.models.user import User
from app.services.astro.relationship import pair_exercise_cards
from app.services.reports.calendar_export import (
    CalendarEvent, private_calendar_attachment, render_calendar,
)
from app.services.reports.catalog import PAIR_PRODUCT
from app.services.reports.child_observations import CHILD_PRODUCT, child_observation_practice, child_observation_sheet
from app.services.reports.finance_calendar import (
    FINANCE_PRODUCTS,
    current_finance_available,
    finance_calendar_payload,
    finance_review_overview,
)
from app.services.reports.finance_focus import FINANCE_PRODUCT
from app.services.reports.career import CAREER_PRODUCT
from app.services.reports.finance_worksheet import finance_trial_worksheet, vip_finance_worksheet
from app.services.reports.month_journal import (
    has_report_year, month_for_career_checkin, month_for_child_support, month_for_pair_agreement, paid_report_for_month_journal,
    report_month_local_day, report_month_reviews, report_month_snapshot, report_months,
)
from app.services.reports.pair_conversation import conversation_for_practice, pair_conversation
from app.services.reports.practice_exercises import (
    FINANCE_FOLLOWUP_FIELD_LIMIT, PAIR_AGREEMENT, PAIR_AGREEMENT_FIELD_LIMIT,
    career_checkin, career_exercise, child_support_checkin, child_support_view, finance_control_exercise,
    finance_followup_checkin, finance_followup_exercise,
    finance_measurement_exercises, finance_measurement_view, merge_finance_measurement, pair_checkin_view,
    pair_agreement_finished, pair_agreement_view, pair_checkin_edit_revision, pending_pair_checkin, relationship_exercise,
    replace_pair_checkin_day,
    render_exercise_note, replace_exercise_answers, request_review_view,
)
from app.services.reports.practice_links import PracticeLink
from app.services.reports.practice_plan import PLANS, practice_plan, saved_practice_steps
from app.services.reports.relationship_practice import pair_agreement_for_practice, relationship_practice
from app.services.reports.vip_start import VIP_PRODUCT, vip_start

MAX_PRACTICE_START = date.max - timedelta(days=27)
WEEK_RESULT_LIMIT = 600
CHILD_SUPPORT_OUTCOME_LIMIT = 160
PRACTICE_RETURN_WINDOW = timedelta(days=7)
PRACTICE_CALENDAR_FILENAME = "astro-ai-practice.ics"
PRACTICE_RESULTS_FILENAME = "astro-ai-practice-results.txt"
PRACTICE_REPEAT_FILENAME = "astro-ai-practice-repeat.ics"
PAIR_CHECKIN_FILENAME = "astro-ai-pair-checkin.ics"
CHILD_SUPPORT_FILENAME = "astro-ai-support-checkin.ics"
FINANCE_FOLLOWUP_FILENAME = "astro-ai-finance-followup.ics"
MISSING_CHECKIN = {
    "pair": "Сначала сохрани полную дату сверки в листе разговора.",
    "support": "Сначала сохрани день, месяц и год в поле «Дата сверки» листа поддержки.",
    "finance-followup": "Для календаря сохрани шаг и полную дату открытой финансовой сверки.",
}
PRACTICE_PREVIOUS_RESULT_QUESTION = "Что из этого наблюдения пригодится сейчас? Выбери одну деталь и проверь её в новом упражнении."
PRACTICE_COMPARISON_QUESTIONS = {
    CAREER_PRODUCT: "Где отзыв подтвердил пользу результата? Какое условие проверишь ещё раз перед выбором роли?",
    "finance_report": "Как менялись твои цифры или затраты времени? Что ты проверишь в одинаковых условиях ещё раз?",
    "relationship_report": "Какой отклик вызвали просьбы или договорённости? Что стоит уточнить вместе?",
    "child_report": "В какой обстановке ребёнку было легче включиться? Какое одно условие взрослый может проверить снова?",
    "solar_year_report": "Что помогало удерживать приоритет и что мешало? Какой признак покажет, что следующий шаг сработал?",
    "vip_all_reports": "Как шаг в одной теме повлиял на время и силы для других? Что стоит повторить или упростить?",
}


class PracticeVersionChanged(ValueError):
    """Отклоняет запись для версии упражнений, которая уже была заменена."""


class PracticeResultChanged(ValueError):
    """Защищает запись, которую пользователь отредактировал в другом окне."""


class PracticeReminderUnavailable(ValueError):
    """Для текущего плана ещё нельзя включить напоминания."""


class PracticeReminderOrderUnavailable(ValueError):
    """Оплаченный отчёт ещё недоступен для отправки напоминаний."""


@dataclass(frozen=True)
class InteractivePractice:
    """Хранит подготовленные упражнения и версию, к которой относятся отметки."""

    steps: list[dict[str, str]]
    source: Literal["report", "additional"]
    key: str
    comparison_question: str
    product_code: str | None = None
    finance_calendar: dict | None = None
    finance_current_available: bool = False
    finance_worksheet: dict | None = None
    pair_conversation: dict | None = None
    pair_perspectives: list[dict] | None = None
    pair_cards: dict[str, str] | None = None
    relationship_practice: dict | None = None
    child_observations: dict | None = None
    vip_start: dict | None = None


def has_report_practice(report: Report) -> bool:
    """Проверяет, доступен ли план для готового PDF."""
    return report.status == "ready" and bool(report.pdf_file_path) and report.product_code in PLANS


def interactive_practice(
    report: Report, progress: ReportPracticeProgress | None, *, paired: bool, child_sheet: dict | None = None,
) -> InteractivePractice | None:
    """Использует версию из PDF либо дополнительную практику для старого отчёта."""
    if not has_report_practice(report):
        return None
    snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
    steps = saved_practice_steps(snapshot.get("practice_plan"))
    source: Literal["report", "additional"] = "report"
    if not steps:
        source = "additional"
        steps = saved_practice_steps(progress.extra_steps) if progress else []
        if not steps:
            steps = practice_plan(report.product_code, snapshot=snapshot, paired=paired)
    fingerprint = json.dumps(steps, ensure_ascii=False, sort_keys=True)
    if source == "additional":
        fingerprint = "additional\n" + fingerprint
    key = hashlib.sha256(fingerprint.encode()).hexdigest()
    conversation = None
    perspectives = None
    cards = None
    relationship = None
    if report.product_code == PAIR_PRODUCT:
        relationship = snapshot.get("relationship_practice")
        if paired:
            comparison = snapshot.get("comparison") or {}
            saved_conversation = snapshot.get("pair_conversation")
            conversation = (
                conversation_for_practice(saved_conversation) if saved_conversation else pair_conversation(comparison)
            )
            perspectives = comparison.get("perspectives")
            cards = pair_exercise_cards(comparison)
            relationship = (
                pair_agreement_for_practice(relationship) if relationship else relationship_practice(steps[3], paired=True)
            )
        else:
            relationship = relationship or relationship_practice(steps[1], paired=False, chart_data=snapshot)
    worksheet = None
    if report.product_code == FINANCE_PRODUCT:
        focus = (snapshot.get("finance_focus") or {}).get("code", "standard")
        worksheet = snapshot.get("finance_worksheet") or finance_trial_worksheet(focus)
        if "focus" not in worksheet:
            worksheet = {**worksheet, "focus": focus}
    elif report.product_code == VIP_PRODUCT:
        worksheet = snapshot.get("finance_worksheet") or vip_finance_worksheet(snapshot)
    return InteractivePractice(
        steps=steps, source=source, key=key, finance_calendar=finance_calendar_payload(report),
        comparison_question=PRACTICE_COMPARISON_QUESTIONS[report.product_code],
        product_code=report.product_code,
        finance_current_available=current_finance_available(report),
        finance_worksheet=worksheet,
        pair_conversation=conversation,
        pair_perspectives=perspectives,
        pair_cards=cards,
        relationship_practice=relationship,
        child_observations=(
            child_observation_practice(child_sheet or snapshot.get("child_observations"))
            if report.product_code == CHILD_PRODUCT else None
        ),
        vip_start=vip_start(report.product_code, steps, snapshot.get("numerology")),
    )


async def issued_practice(
    session: AsyncSession, report: Report, order: Order, progress: ReportPracticeProgress | None,
) -> InteractivePractice | None:
    """Восстанавливает детское упражнение для уже оплаченного раннего отчёта."""
    child_sheet = None
    if report.product_code == CHILD_PRODUCT:
        snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
        raw = snapshot.get("child_observations")
        stored = raw if isinstance(raw, dict) else {}
        if not stored.get("followup"):
            profile = (await session.execute(
                select(BirthProfile.birth_date, BirthProfile.timezone).where(
                    BirthProfile.id == order.birth_profile_id, BirthProfile.bot_id == report.bot_id,
                    BirthProfile.user_id == report.user_id,
                ),
            )).one_or_none()
            if profile:
                child_sheet = restored_child_sheet(report, profile.birth_date, profile.timezone, order.child_focus)
    return interactive_practice(report, progress, paired=order.partner_profile_id is not None, child_sheet=child_sheet)


def restored_child_sheet(report: Report, birthday: date, zone: str | None, focus: str | None) -> dict | None:
    """Возвращает сверку для раннего отчёта по возрасту на дату его выпуска."""
    if report.product_code != CHILD_PRODUCT:
        return None
    snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
    raw = snapshot.get("child_observations")
    stored = raw if isinstance(raw, dict) else {}
    if not stored.get("followup") and (fallback := child_observation_sheet(
        birthday, today=report_month_local_day({"timezone": zone}, report.created_at), focus=focus,
    )):
        fallback.pop("comparison_example", None)
        return {**fallback, **stored, "followup": fallback["followup"]}
    return None


async def load_report_practice(
    session: AsyncSession, *, bot_id: int, user: User | None, report_id: int, for_update: bool = False,
) -> tuple[Report, InteractivePractice, ReportPracticeProgress | None] | None:
    """Проверяет покупку и загружает один план для чата и Mini App."""
    if for_update and user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    if user is None or user.is_anonymized:
        return None
    query = select(Report, Order).join(Order, Order.id == Report.order_id).where(
        Report.id == report_id, Report.bot_id == bot_id, Report.user_id == user.id,
        Order.bot_id == bot_id, Order.user_id == user.id, Order.amount > 0, Order.status.in_(("paid", "completed")),
    )
    if for_update:
        query = query.with_for_update(of=Report, key_share=True).execution_options(populate_existing=True)
    row = (await session.execute(query)).one_or_none()
    if row is None:
        return None
    report, order = row
    progress = await session.get(ReportPracticeProgress, report_id, populate_existing=for_update)
    if (plan := await issued_practice(session, report, order, progress)) is None:
        return None
    return report, plan, progress


def current_practice_entries(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> dict[int, dict]:
    """Берёт только записи редакции плана, которую видит покупатель."""
    entries = (progress.week_results or []) if progress else []
    return {entry["week"]: entry for entry in entries if entry["plan_key"] == plan.key}


def next_practice_pair_checkin(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> dict | None:
    """Показывает дату сверки договорённости в очереди владельца."""
    if plan.pair_conversation is None:
        return None
    entries = current_practice_entries(plan, progress)
    checkin = pair_checkin_view(plan.pair_conversation, entries)
    if pending := pending_pair_checkin(plan, entries, checkin):
        return {"next_review_on": pending["day"], "next_title": "Сверка договорённости"}
    return None


def pending_practice_repeat(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> dict | None:
    """Возвращает открытый повтор к показанной версии упражнения."""
    if not progress or progress.plan_key != plan.key:
        return None
    return next((entry for entry in progress.repeat_reviews or []
                 if entry["plan_key"] == plan.key and not entry["result"]), None)


def practice_repeat_key(entry: dict) -> str:
    """Берёт постоянный ключ или первую доступную редакцию прежней записи."""
    return entry.get("repeat_id") or entry["revision"]


def find_practice_repeat(snapshot: dict, key: str) -> dict | None:
    """Ищет точную сверку среди текущего и завершённых повторов владельца."""
    active = snapshot["repeat_review"]
    if active and practice_repeat_key(active) == key:
        return active
    return next((entry for entry in snapshot["repeat_history"] if practice_repeat_key(entry) == key), None)


def update_practice_repeat(
    plan: InteractivePractice, progress: ReportPracticeProgress | None, *, submitted_key: str,
    revision: str | None, action: Literal["schedule", "finish", "cancel"],
    week: int | None = None, day: date | None = None, result: str = "",
) -> dict | None:
    """Меняет выбранный повтор под блокировкой отчёта и сохраняет исходный итог недели."""
    if submitted_key != plan.key or not progress or progress.plan_key != plan.key:
        raise PracticeVersionChanged("План обновился. Открой итоги заново.")
    active = pending_practice_repeat(plan, progress)
    if action == "schedule" and active and active["week"] == week and day and active["day"] == day.isoformat():
        return active
    if revision != (active["revision"] if active else None) or (not active and action != "schedule"):
        raise PracticeResultChanged("Повтор изменился в другом окне. Открой его заново.")
    entries = [entry for entry in progress.repeat_reviews or [] if entry is not active]
    saved = None
    if action == "schedule":
        if not (week and 1 <= week <= len(plan.steps) and day):
            raise ValueError("Выбери неделю и дату повтора.")
        if active and active["week"] == week:
            saved = {
                **active, "day": day.isoformat(), "revision": token_hex(16), "repeat_id": practice_repeat_key(active),
                "calendar_sequence": active.get("calendar_sequence", 0) + 1,
                "calendar_modified_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }
        else:
            entry = current_practice_entries(plan, progress).get(week)
            if not (progress.completed_mask & (1 << (week - 1)) or entry):
                raise ValueError("Выбери выполненную неделю или неделю с записью.")
            exercise = plan.steps[week - 1]
            saved = {
                "plan_key": plan.key, "week": week, "day": day.isoformat(), "result": "", "revision": token_hex(16),
                "repeat_id": token_hex(16), "calendar_sequence": 0,
                "calendar_modified_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "exercise_title": exercise["title"], "exercise_action": exercise["action"],
                "exercise_criterion": exercise["result"], "first_result": entry["text"] if entry else "",
            }
    elif action == "finish":
        result = result.strip()
        if not result or len(result) > WEEK_RESULT_LIMIT or "\x00" in result:
            raise ValueError(f"Запиши результат повтора, до {WEEK_RESULT_LIMIT} символов.")
        saved = {**active, "result": result, "revision": token_hex(16), "repeat_id": practice_repeat_key(active)}
    if saved:
        entries.insert(0, saved)
    progress.repeat_reviews = entries or None
    if action == "finish":
        record_practice_activity(progress)
    return saved


def next_practice_finance_review(
    plan: InteractivePractice, progress: ReportPracticeProgress | None, *, now: datetime | None = None,
) -> dict | None:
    """Готовит быстрый переход в ближайшую финансовую сверку для витрины и библиотеки."""
    if not plan.finance_calendar:
        return None
    overview = finance_review_overview(plan.finance_calendar, current_practice_entries(plan, progress), now=now)
    return overview["next_review"] if overview else None


def next_practice_finance_followup(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> dict | None:
    """Поднимает в очередь только дату собственного шага, пока его итог открыт."""
    if checkin := finance_followup_checkin(plan.finance_worksheet, current_practice_entries(plan, progress)):
        return {"next_review_on": checkin["day"], "next_title": "Проверить свой финансовый шаг"}
    return None


def _child_support_key(plan_key: str, day: str, step: str) -> str:
    """Связывает итог с версией плана, выбранным способом и датой."""
    parts = json.dumps((plan_key, day, step), ensure_ascii=False)
    return hashlib.sha256(parts.encode()).hexdigest()


def child_support_outcome(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> dict | None:
    """Показывает итог выбранной сверки и ранее проверенные варианты."""
    if not plan.child_observations:
        return None
    saved = (progress.child_support_results or []) if progress else []
    checkin = child_support_checkin(plan.child_observations, current_practice_entries(plan, progress))
    if not checkin or not checkin["day"] or not checkin["step"]:
        return {"current": None, "history": saved, "next_review": None}
    key = _child_support_key(plan.key, checkin["day"], checkin["step"])
    result = next((item for item in saved if item["key"] == key), None)
    current = {"key": key, **checkin, "observed": "", "decision": "", "revision": None, **(result or {})}
    next_review = None if result else {"next_review_on": checkin["day"], "next_title": "Сверка поддержки"}
    outcome = {"current": current, "history": [item for item in saved if item["key"] != key], "next_review": next_review}
    previous = max((
        item for item in outcome["history"]
        if item["observed"] and item["day"] < checkin["day"] and item["step"] == checkin["step"]
        and item["key"] == _child_support_key(plan.key, item["day"], item["step"])
    ), key=lambda item: item["day"], default=None)
    if previous:
        outcome["comparison"] = {
            "previous": {field: previous[field] for field in ("day", "observed", "decision")},
            "question": (
                "Что было похоже в этих двух ситуациях? Какое действие взрослого стоит повторить?"
                if current["observed"] else "Что из прошлой обстановки можно повторить, чтобы сравнить отклик?"
            ),
        }
    return outcome


def next_practice_child_support(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> dict | None:
    """Возвращает выбранную дату, пока взрослый не сохранил итог повтора."""
    outcome = child_support_outcome(plan, progress)
    return outcome["next_review"] if outcome else None


def pending_finance_repeat_week(
    plan: InteractivePractice, progress: ReportPracticeProgress | None, *, measurements: dict | None = None,
) -> int | None:
    """Определяет неделю повтора, пока хотя бы у одного исходного показателя нет пары."""
    if not progress or progress.plan_key != plan.key or not plan.finance_worksheet:
        return None
    view = measurements if measurements is not None else finance_measurement_view(
        plan.finance_worksheet, current_practice_entries(plan, progress),
    )
    if not view:
        return None
    first, second = view["phases"]
    week = second["week"]
    if progress.completed_mask & (1 << (week - 1)):
        return None
    direct = view["comparison"][:len(first["fields"])]
    return week if any(row["first"] != "—" and row["second"] == "—" for row in direct) else None


def finance_repeat_target(
    plan: InteractivePractice, progress: ReportPracticeProgress | None, *, measurements: dict | None = None,
) -> dict | None:
    """Даёт номер недели и сохранённую дату незавершённого повторного замера."""
    if not (week := pending_finance_repeat_week(plan, progress, measurements=measurements)):
        return None
    review = practice_review_day(progress.starts_on, week) if progress and progress.starts_on else None
    return {"week": week, "review_on": review.isoformat() if review else None}


def practice_payload(
    plan: InteractivePractice, progress: ReportPracticeProgress | None,
    *, open_finance_followup: bool = False,
) -> dict:
    """Связывает шаги, расписание и ближайшую незавершённую неделю."""
    current = progress if progress and progress.plan_key == plan.key else None
    start = current.starts_on if current else None
    mask = current.completed_mask if current else 0
    entries = (progress.week_results or []) if progress else []
    current_entries = current_practice_entries(plan, progress)
    weeks = []
    previous_result_week = None
    for index, step in enumerate(plan.steps):
        first_day = start + timedelta(days=7 * index) if start else None
        completed = bool(mask & (1 << index))
        entry = current_entries.get(index + 1)
        weeks.append({
            **step, "number": index + 1, "completed": completed,
            "starts_on": first_day.isoformat() if first_day else None,
            "review_on": practice_review_day(start, index + 1).isoformat() if start else None,
            "entry": entry, "previous_result_week": previous_result_week if not completed else None,
        })
        if plan.product_code == CAREER_PRODUCT:
            exercise = career_exercise(index + 1, step)
            weeks[-1]["career_note"] = {
                "week": index + 1, "note_marker": exercise.marker,
                "note_template": render_exercise_note(exercise, "", [""] * len(exercise.fields)),
            }
        if entry:
            previous_result_week = index + 1
    measurements = finance_measurement_view(plan.finance_worksheet, current_entries, open_followup=open_finance_followup)
    pair_checkin = pair_checkin_view(plan.pair_conversation, current_entries)
    return {
        "plan_key": plan.key, "starts_on": start.isoformat() if start else None, "weeks": weeks,
        "has_results": bool(mask or entries or (progress and (progress.child_support_results or progress.repeat_reviews))),
        "comparison_question": plan.comparison_question,
        "previous_result_question": PRACTICE_PREVIOUS_RESULT_QUESTION,
        "entry_limit": WEEK_RESULT_LIMIT,
        "repeat_review": pending_practice_repeat(plan, progress),
        "repeat_history": [entry for entry in (progress.repeat_reviews or []) if entry["result"]] if progress else [],
        "reminders_available": settings.practice_reminders_enabled and settings.telegram_delivery_enabled,
        "reminder_timezone": progress.reminder_timezone if progress else None,
        "archived_entries": [entry for entry in entries if entry["plan_key"] != plan.key],
        "finance_calendar": finance_review_overview(plan.finance_calendar, current_entries),
        "finance_current_available": plan.finance_current_available,
        "finance_worksheet": plan.finance_worksheet,
        "finance_measurements": measurements,
        "finance_repeat": finance_repeat_target(plan, current, measurements=measurements),
        "finance_followup_review": next_practice_finance_followup(plan, current),
        "pair_conversation": plan.pair_conversation,
        "pair_checkin": pair_checkin,
        "pair_checkin_edit_revision": pair_checkin_edit_revision(plan, current_entries, pair_checkin),
        "pair_agreement": pair_agreement_view(plan.pair_conversation, plan.relationship_practice, current_entries),
        "pair_checkin_review": next_practice_pair_checkin(plan, current),
        "pair_perspectives": plan.pair_perspectives,
        "pair_cards": plan.pair_cards,
        "relationship_practice": plan.relationship_practice,
        "request_review": request_review_view(plan.relationship_practice, current_entries),
        "child_observations": plan.child_observations,
        "child_support": child_support_view(plan.child_observations, current_entries),
        "child_support_checkin": child_support_checkin(plan.child_observations, current_entries),
        "child_support_outcome": child_support_outcome(plan, progress),
        "vip_start": plan.vip_start,
        "summary": practice_summary(plan, current),
    }


async def add_practice_month_continuation(
    session: AsyncSession, report: Report, payload: dict, *, now: datetime | None = None,
) -> dict:
    """Добавляет переход из итогов в доступный месяц того же оплаченного отчёта."""
    weeks = payload["weeks"]
    acted = [week for week in weeks if week["completed"] or week["entry"]]
    if not acted:
        return payload
    months = report_months(report, include_details=False)
    if not has_report_year(months):
        return payload
    instant = now or datetime.now(UTC)
    if len(acted) != len(weeks):
        last_review = weeks[-1]["review_on"]
        if not last_review:
            return payload
        numbers, _, _ = report_month_snapshot(report)
        zone = payload["reminder_timezone"] or numbers.get("timezone")
        if date.fromisoformat(last_review) >= report_month_local_day({"timezone": zone}, instant):
            return payload
    if await paid_report_for_month_journal(session, report.bot_id, report.user_id, report.id) is None:
        return payload
    reviews = (await report_month_reviews(session, (report,), now=instant)).get(report.id)
    if reviews and (review := reviews.upcoming):
        month = next(month for month in months if month["period"] == review["period"])
        continuation = {**review, "action": month["action"], "paired": month["paired"]}
    else:
        continuation = {"period": None, "paired": months[0]["paired"]}
    return {**payload, "month_continuation": continuation}


async def practice_view(
    session: AsyncSession, report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    *, open_finance_followup: bool = False,
) -> dict:
    """Готовит закрытое представление плана вместе с продолжением из итогов."""
    payload = practice_payload(plan, progress, open_finance_followup=open_finance_followup)
    if active := payload["repeat_review"]:
        from app.services.reports.practice_repeat_reminders import repeat_reminder_view

        payload["repeat_reminder"] = await repeat_reminder_view(session, report, active)
    if payload["finance_followup_review"]:
        from app.services.reports.finance_followup_reminders import finance_followup_reminder_view

        payload["finance_followup_reminder"] = await finance_followup_reminder_view(session, report, plan, progress)
    if payload["pair_checkin_review"]:
        from app.services.reports.pair_checkin_reminders import pair_checkin_reminder_view

        payload["pair_checkin_reminder"] = await pair_checkin_reminder_view(session, report, plan, progress)
    if destination := await month_for_pair_agreement(session, report, payload["pair_agreement"]):
        payload["pair_month"] = destination
    child = (payload["child_support_outcome"] or {}).get("current")
    if destination := await month_for_child_support(session, report, child):
        payload["child_month"] = destination
    if checkin := career_checkin(plan, current_practice_entries(plan, progress)):
        payload["career_checkin"] = checkin
        payload["career_month"] = month_for_career_checkin(report, checkin)
    return await add_practice_month_continuation(session, report, payload)


def practice_summary(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> dict:
    """Готовит следующий шаг и дату сверки без чтения личных записей."""
    current = progress if progress and progress.plan_key == plan.key else None
    mask = current.completed_mask if current else 0
    upcoming = next((week for week in range(1, len(plan.steps) + 1) if not mask & (1 << (week - 1))), None)
    review = practice_review_day(current.starts_on, upcoming) if current and current.starts_on and upcoming else None
    return {
        "source": plan.source, "started": current is not None, "completed": mask.bit_count(),
        "next_week": upcoming, "next_title": plan.steps[upcoming - 1]["title"] if upcoming else None,
        "next_review_on": review.isoformat() if review else None,
    }


def practice_review_day(start: date, week: int) -> date:
    """Возвращает последний день выбранной недели практики."""
    return start + timedelta(days=7 * week - 1)


def render_practice_calendar(
    report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None, *, week: int | None,
    link: PracticeLink | None = None,
) -> str | None:
    """Собирает одно событие или весь сохранённый план без личных записей."""
    if progress is None or progress.plan_key != plan.key or progress.starts_on is None:
        return None
    start = progress.starts_on
    weeks = (week,) if week is not None else range(1, len(plan.steps) + 1)
    repeat_week = pending_finance_repeat_week(plan, progress)
    events = []
    for number in weeks:
        repeat = number == repeat_week
        if link:
            url = link.exercise_url(f"fin{number}") if repeat else link.week_url(number)
        else:
            url = None
        events.append(CalendarEvent(
            f"practice-review:{report.bot_id}:{report.id}:{plan.key}:{start.isoformat()}:{number}",
            practice_review_day(start, number),
            "Astro AI · повторный замер" if repeat else f"Astro AI · сверка недели {number}",
            "Откройте рабочий лист и повторите замер по тем же показателям." if repeat
            else "Откройте план отчёта и запишите, что получилось за неделю.",
            url,
        ))
    return render_calendar(events, label="Report Practice", created_at=report.created_at)


def practice_calendar_response(
    report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None, *, week: int | None,
    link: PracticeLink | None = None,
) -> Response | None:
    """Выдаёт календарь практики как приватное вложение."""
    body = render_practice_calendar(report, plan, progress, week=week, link=link)
    if body is None:
        return None
    filename = PRACTICE_CALENDAR_FILENAME if week is None else f"astro-ai-practice-week-{week}.ics"
    return private_calendar_attachment(body, filename=filename)


def practice_checkin_calendar(
    report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None, *,
    kind: Literal["pair", "support", "finance-followup"], link: PracticeLink | None,
) -> Response | None:
    """Выгружает полную дату сверки с переходом к упражнению владельца."""
    entries = current_practice_entries(plan, progress)
    if kind == "support":
        checkin = child_support_checkin(plan.child_observations, entries)
        key, sheet, filename, label = "support-checkin", "support", CHILD_SUPPORT_FILENAME, "Support Check-in"
        title = "Astro AI · повторная сверка поддержки"
        description = "Откройте упражнение и запишите, подошёл ли выбранный способ поддержки."
    elif kind == "finance-followup":
        checkin = finance_followup_checkin(plan.finance_worksheet, entries)
        key, sheet, filename, label = "finance-followup", "fincheck", FINANCE_FOLLOWUP_FILENAME, "Finance Follow-up"
        title = "Astro AI · сверка финансового шага"
        description = "Откройте рабочий лист, сравните факт с выбранным показателем и запишите вывод."
    else:
        checkin = pair_checkin_view(plan.pair_conversation, entries)
        key, sheet, filename, label = "pair-checkin", "agreement", PAIR_CHECKIN_FILENAME, "Pair Check-in"
        title = "Astro AI · сверка договорённости"
        description = "Откройте упражнение и запишите, что заметил каждый."
    if not checkin or not checkin["day"]:
        return None
    sequence = None
    if kind == "pair":
        sequence = entries[plan.pair_conversation["week"]].get("calendar_sequence", 0)
    event = CalendarEvent(
        f"{key}:{report.bot_id}:{report.id}", date.fromisoformat(checkin["day"]),
        title, description, link.exercise_url(sheet) if link else None, sequence=sequence,
    )
    body = render_calendar([event], label=label, created_at=datetime.now(UTC))
    return private_calendar_attachment(body, filename=filename)


async def render_practice_results(
    session: AsyncSession, report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None,
) -> str | None:
    """Собирает записи плана и все сохранённые итоги финансового календаря."""
    snapshot = practice_payload(plan, progress)
    calendar_notes = ()
    if report.product_code in FINANCE_PRODUCTS:
        calendar_notes = (await session.execute(select(
            ReportFinanceNote.day, ReportFinanceNote.topic, ReportFinanceNote.text,
        ).where(ReportFinanceNote.report_id == report.id).order_by(
            ReportFinanceNote.day, ReportFinanceNote.topic,
        ))).all()
    if not (snapshot["has_results"] or calendar_notes):
        return None
    weeks = snapshot["weeks"]
    lines = ["Итоги практики Astro AI"]
    if snapshot["has_results"]:
        lines.append(f"Выполнено {snapshot['summary']['completed']} из {len(weeks)} недель.")
    if snapshot["starts_on"]:
        start = date.fromisoformat(snapshot["starts_on"]).strftime("%d.%m.%Y")
        lines.append(f"Дата начала плана · {start}")
    if measures := snapshot["finance_measurements"]:
        compared = [row for row in measures["comparison"] if row["first"] != "—" or row["second"] != "—"]
        if compared:
            lines.extend(("", "Финансовые замеры"))
            lines.extend(f"{row['label']} · {row['first']} → {row['second']} · разница {row['delta']}"
                         for row in compared)
        control = ((measures["review"] or {}).get("control") or {}).get("comparison", ())
        observed = [row for row in control if row["second"] != "—"]
        if observed:
            lines.extend(("", "Повторный и контрольный замеры"))
            lines.extend(f"{row['label']} · {row['first']} → {row['second']} · разница {row['delta']}" for row in observed)
    for week in weeks:
        entry = week["entry"]
        if not week["completed"] and entry is None:
            continue
        lines.extend(("", f"Неделя {week['number']} · {week['title']}"))
        lines.append("Выполнено" if week["completed"] else "Неделя ещё открыта")
        if entry:
            lines.append(entry["text"])
    if support := snapshot["child_support_outcome"]:
        for result in (support["current"], *support["history"]):
            if result and result["observed"]:
                day = date.fromisoformat(result["day"]).strftime("%d.%m.%Y")
                lines.extend(("", f"Повторная сверка поддержки · {day}", f"Что решили повторить · {result['step']}",
                              f"Что заметили · {result['observed']}"))
                if result["decision"]:
                    lines.append(f"Что дальше · {result['decision']}")
    for repeat in snapshot["repeat_history"]:
        day = date.fromisoformat(repeat["day"])
        lines.extend(("", f"Повтор упражнения недели {repeat['week']} · {day:%d.%m.%Y}"))
        if repeat.get("exercise_title"):
            lines.extend((repeat["exercise_title"], repeat["exercise_action"],
                          f"Что записать · {repeat['exercise_criterion']}"))
        if original := repeat.get("first_result"):
            lines.extend(("Первый результат", original))
        lines.extend(("Результат повтора", repeat["result"]))
    if archived := snapshot["archived_entries"]:
        lines.extend(("", "Записи к прежним версиям плана"))
        for entry in archived:
            lines.extend(("", f"Неделя {entry['week']} · {entry['title']}", entry["text"]))
    if calendar_notes:
        lines.extend(("", "Итоги финансового календаря"))
        for day, topic, text in calendar_notes:
            lines.extend(("", f"{day:%d.%m.%Y} · {topic}", text))
    return "\n".join(lines) + "\n"


async def practice_results_response(
    session: AsyncSession, report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None,
) -> Response | None:
    """Выдаёт итоги практики приватным текстовым файлом."""
    body = await render_practice_results(session, report, plan, progress)
    if body is None:
        return None
    return Response(body, media_type="text/plain", headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'attachment; filename="{PRACTICE_RESULTS_FILENAME}"',
    })


def render_practice_repeat(
    report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    *, submitted_key: str, week: int, day: date, link: PracticeLink | None = None,
) -> str | None:
    """Выгружает повтор сделанного упражнения отдельным календарным событием."""
    if plan.key != submitted_key:
        raise PracticeVersionChanged("План обновился. Выбери упражнение заново.")
    if not progress or not 1 <= week <= len(plan.steps):
        return None
    step = practice_payload(plan, progress)["weeks"][week - 1]
    active = pending_practice_repeat(plan, progress)
    scheduled = active and active["week"] == week and active["day"] == day.isoformat()
    if not (step["completed"] or step["entry"] or scheduled):
        return None
    key = practice_repeat_key(active) if scheduled else None
    if link and key:
        url = link.repeat_url(key)
    else:
        url = link.week_url(week) if link else None
    note = "Откройте упражнение из отчёта и сравните новый результат с предыдущим."
    if key and url:
        note = f"Откройте назначенную сверку и сравните новый результат с предыдущим.\n{url}"
    identity = key or f"{plan.key}:{week}:{day.isoformat()}"
    event = CalendarEvent(
        f"practice-repeat:{report.bot_id}:{report.id}:{identity}", day,
        f"Astro AI · Повтор упражнения недели {week}", note, url,
        sequence=active.get("calendar_sequence", 0) if scheduled else None,
    )
    modified = active.get("calendar_modified_at") if scheduled else None
    created_at = datetime.fromisoformat(modified) if modified else report.created_at
    return render_calendar((event,), label="Practice Repeat", created_at=created_at)


def practice_repeat_response(
    report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    *, submitted_key: str | None, week: int | None, day: date | None, link: PracticeLink | None,
) -> Response:
    """Проверяет параметры и отдаёт один повтор в календарном формате."""
    if submitted_key is None or week is None or day is None:
        raise ValueError("Выбери неделю и дату повтора.")
    body = render_practice_repeat(report, plan, progress, submitted_key=submitted_key, week=week, day=day, link=link)
    if body is None:
        raise ValueError("Выбери выполненную неделю или неделю с записью.")
    return private_calendar_attachment(body, filename=PRACTICE_REPEAT_FILENAME)


def progress_for_update(
    session: AsyncSession, *, report_id: int, plan: InteractivePractice, submitted_key: str,
    progress: ReportPracticeProgress | None,
) -> ReportPracticeProgress:
    """Фиксирует текущий план при первой записи и проверяет версию формы."""
    if plan.key != submitted_key:
        raise PracticeVersionChanged("План обновился. Повтори действие с новой версией.")
    if progress is None:
        progress = ReportPracticeProgress(report_id=report_id, plan_key=plan.key, completed_mask=0)
        session.add(progress)
    elif progress.plan_key != plan.key:
        progress.plan_key = plan.key
        progress.starts_on = None
        progress.completed_mask = 0
    progress.extra_steps = plan.steps if plan.source == "additional" else None
    return progress


def record_practice_activity(progress: ReportPracticeProgress, *, now: datetime | None = None) -> None:
    """Фиксирует первое действие и один возврат через сутки в пределах недели."""
    instant = now or datetime.now(UTC)
    first = progress.first_activity_at
    if first is None:
        progress.first_activity_at = instant
    elif progress.week_return_at is None:
        first = first if first.tzinfo else first.replace(tzinfo=UTC)
        if timedelta(days=1) <= instant - first <= PRACTICE_RETURN_WINDOW:
            progress.week_return_at = instant


def schedule_practice(progress: ReportPracticeProgress, day: date) -> None:
    """Сохраняет новую дату начала и учитывает только состоявшееся изменение."""
    if progress.starts_on != day:
        progress.starts_on = day
        record_practice_activity(progress)


async def set_practice_reminder(
    session: AsyncSession, *, report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    submitted_key: str, timezone: str | None,
) -> None:
    """Сохраняет согласие владельца для текущего расписания под блокировкой отчёта."""
    if timezone is not None:
        if not settings.practice_reminders_enabled or not settings.telegram_delivery_enabled:
            raise PracticeReminderUnavailable("Напоминания сейчас недоступны.")
        if not progress or progress.plan_key != plan.key or submitted_key != plan.key or not progress.starts_on:
            raise PracticeReminderUnavailable("Сначала сохрани дату начала текущего плана.")
        paid = await session.scalar(select(Order.id).where(
            Order.id == report.order_id, Order.user_id == report.user_id, Order.bot_id == report.bot_id,
            Order.status == "completed", Order.amount > 0,
        ))
        if paid is None:
            raise PracticeReminderOrderUnavailable("План пока недоступен.")
        try:
            ZoneInfo(timezone)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError("Не удалось определить часовой пояс устройства.") from exc
    if progress is not None:
        progress.reminder_timezone = timezone


def mark_practice_week(progress: ReportPracticeProgress, week: int, completed: bool) -> None:
    """Ставит или снимает отметку конкретной недели."""
    flag = 1 << (week - 1)
    before = progress.completed_mask
    progress.completed_mask = before | flag if completed else before & ~flag
    if completed and progress.completed_mask != before:
        record_practice_activity(progress)


def save_practice_result(
    session: AsyncSession, *, report_id: int, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    submitted_key: str, week: int, text: str, revision: str | None,
) -> ReportPracticeProgress | None:
    """Сохраняет запись под блокировкой отчёта и защищает её версию от перезаписи."""
    if len(text) > WEEK_RESULT_LIMIT or "\x00" in text:
        raise ValueError(f"В записи можно сохранить до {WEEK_RESULT_LIMIT} символов.")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if text and submitted_key != plan.key:
        raise PracticeVersionChanged("Упражнение обновилось. Проверь предыдущие записи и новый план.")
    entries = (progress.week_results or []) if progress else []
    current = next(
        (entry for entry in entries if entry["plan_key"] == submitted_key and entry["week"] == week), None,
    )
    if text == (current["text"] if current else ""):
        return progress
    if revision != (current["revision"] if current else None):
        raise PracticeResultChanged("Запись изменилась в другом окне. Сверь обе версии.")
    remaining = [entry for entry in entries if entry is not current]
    if text:
        progress = progress_for_update(
            session, report_id=report_id, plan=plan, submitted_key=submitted_key, progress=progress,
        )
        entry = {
            "plan_key": plan.key, "week": week, "title": plan.steps[week - 1]["title"],
            "text": text, "revision": token_hex(16),
        }
        if plan.pair_conversation and week == plan.pair_conversation["week"]:
            entry["calendar_sequence"] = (current or {}).get("calendar_sequence", 0) + 1
        remaining.insert(0, entry)
        record_practice_activity(progress)
    if progress is not None:
        progress.week_results = remaining or None
    return progress


async def save_paid_practice_result(
    session: AsyncSession, *, report_id: int, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    submitted_key: str, week: int, text: str, revision: str | None,
    agreement_answers: list[str] | None = None,
) -> ReportPracticeProgress | None:
    """Сохраняет запись недели и отзывает согласие после парной сверки."""
    relationship = plan.relationship_practice
    pair_week = bool(plan.pair_conversation and relationship and week == relationship["activity"]["week"])
    if agreement_answers is not None:
        if submitted_key != plan.key:
            raise PracticeVersionChanged("План обновился. Открой сверку заново.")
        if not pair_week:
            raise ValueError("Для этой недели парная сверка недоступна.")
        sheet = relationship_exercise(relationship, PAIR_AGREEMENT)
        answers = [" ".join(value.split()) for value in agreement_answers]
        if len(answers) != len(sheet.fields) or any(
            len(value) > PAIR_AGREEMENT_FIELD_LIMIT or "\x00" in value for value in answers
        ):
            raise ValueError(f"Для каждого из пяти полей доступно до {PAIR_AGREEMENT_FIELD_LIMIT} символов.")
        previous = current_practice_entries(plan, progress).get(week, {}).get("text", "")
        text = replace_exercise_answers(sheet, previous, answers)
    saved = save_practice_result(
        session, report_id=report_id, plan=plan, progress=progress, submitted_key=submitted_key,
        week=week, text=text, revision=revision,
    )
    if pair_week and pair_agreement_finished(relationship, current_practice_entries(plan, saved)):
        await session.execute(update(ReportCheckinReminder).where(
            ReportCheckinReminder.report_id == report_id, ReportCheckinReminder.exercise_key == PAIR_AGREEMENT,
            ReportCheckinReminder.timezone.is_not(None),
        ).values(timezone=None))
    return saved


async def save_pair_checkin_day(
    session: AsyncSession, *, report_id: int, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    submitted_key: str, day: date, revision: str,
) -> ReportPracticeProgress:
    """Переносит только дату открытой сверки и отзывает напоминание для прежнего срока."""
    if not 1900 <= day.year <= 2100:
        raise ValueError("Укажи дату с 1900 по 2100 год.")
    if submitted_key != plan.key:
        raise PracticeVersionChanged("План обновился. Открой сверку заново.")
    entries = current_practice_entries(plan, progress)
    conversation = plan.pair_conversation
    checkin = pair_checkin_view(conversation, entries)
    current_revision = pair_checkin_edit_revision(plan, entries, checkin)
    if current_revision is None:
        raise PracticeResultChanged("Дата этой сверки больше недоступна для изменения.")
    if checkin["day"] == day.isoformat():
        return progress
    if current_revision != revision:
        raise PracticeResultChanged("Разговор изменился в другом окне. Проверь сохранённую дату и договорённость.")
    week = conversation["week"]
    text = replace_pair_checkin_day(conversation, entries[week]["text"], day, checkin["criterion"])
    saved = save_practice_result(
        session, report_id=report_id, plan=plan, progress=progress, submitted_key=submitted_key,
        week=week, text=text, revision=revision,
    )
    await session.execute(update(ReportCheckinReminder).where(
        ReportCheckinReminder.report_id == report_id, ReportCheckinReminder.exercise_key == PAIR_AGREEMENT,
        ReportCheckinReminder.timezone.is_not(None),
    ).values(timezone=None))
    return saved


def save_finance_measurement(
    session: AsyncSession, *, report_id: int, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    submitted_key: str, week: int, values: list[str], revision: str | None, control: bool = False,
) -> ReportPracticeProgress | None:
    """Заменяет только числовой блок в той же записи оплаченной недели."""
    if submitted_key != plan.key:
        raise PracticeVersionChanged("План обновился. Открой рабочий лист заново.")
    sheets = finance_measurement_exercises(plan.finance_worksheet) if plan.finance_worksheet else ()
    entry = current_practice_entries(plan, progress).get(week, {})
    note = entry.get("text", "")
    sheet = next((item for item in sheets if item.week == week), None)
    if control:
        sheet = finance_control_exercise(sheet, note) if sheet and sheet == sheets[-1] else None
    if sheet is None:
        raise ValueError("Для этой недели числовой замер недоступен.")
    text = merge_finance_measurement(sheet, note, values)
    return save_practice_result(session, report_id=report_id, plan=plan, progress=progress,
                                submitted_key=submitted_key, week=week, text=text, revision=revision)


def save_finance_followup(
    session: AsyncSession, *, report_id: int, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    submitted_key: str, week: int, values: list[str], revision: str | None,
) -> ReportPracticeProgress | None:
    """Сохраняет сверку рядом с замером, защищая остальной итог недели."""
    if submitted_key != plan.key:
        raise PracticeVersionChanged("План обновился. Открой сверку заново.")
    sheet = finance_followup_exercise(plan.finance_worksheet)
    if sheet is None or sheet.week != week:
        raise ValueError("Для этой недели финансовая сверка недоступна.")
    answers = [" ".join(value.split()) for value in values]
    if len(answers) != len(sheet.fields) or any(len(answer) > FINANCE_FOLLOWUP_FIELD_LIMIT for answer in answers):
        raise ValueError(f"Для сверки нужны четыре поля по {FINANCE_FOLLOWUP_FIELD_LIMIT} символов каждое.")
    entry = current_practice_entries(plan, progress).get(week, {})
    saved_text = replace_exercise_answers(sheet, entry.get("text", ""), answers)
    return save_practice_result(session, report_id=report_id, plan=plan, progress=progress,
                                submitted_key=submitted_key, week=week, text=saved_text, revision=revision)


def save_child_support_outcome(
    plan: InteractivePractice, progress: ReportPracticeProgress | None, *,
    checkin_key: str, observed: str, decision: str, revision: str | None,
) -> None:
    """Сохраняет наблюдение к той же дате и выбранному способу поддержки."""
    outcome = child_support_outcome(plan, progress)
    current = outcome["current"] if outcome else None
    if progress is None or current is None or current["key"] != checkin_key:
        raise PracticeVersionChanged("Сверка изменилась. Открой текущий шаг и дату.")
    observed, decision = observed.strip(), decision.strip()
    if any(len(value) > CHILD_SUPPORT_OUTCOME_LIMIT or "\x00" in value for value in (observed, decision)):
        raise ValueError(f"Для каждого поля доступно до {CHILD_SUPPORT_OUTCOME_LIMIT} символов.")
    if decision and not observed:
        raise ValueError("Сначала запиши, что заметили при повторе.")
    if (observed, decision) == (current["observed"], current["decision"]):
        return
    if current["revision"] != revision:
        raise PracticeResultChanged("У итога уже есть новая редакция. Сверь обе записи.")
    history = outcome["history"]
    if observed:
        history = [{**current, "observed": observed, "decision": decision, "revision": token_hex(16)}, *history]
        record_practice_activity(progress)
    progress.child_support_results = history or None
