"""Связывает недельное упражнение мини-разбора с личной записью и календарём."""

import re
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256

from fastapi import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.birth_profile import BirthProfile
from app.models.order import Order
from app.models.report import Report
from app.models.report_practice import PracticeReminderDelivery, ReportPracticeProgress
from app.models.user import User
from app.services.reports.calendar_export import (
    CalendarEvent,
    private_calendar_attachment,
    render_calendar,
)
from app.services.reports.interactive_practice import (
    InteractivePractice,
    PracticeVersionChanged,
    current_practice_entries,
    progress_for_update,
    save_practice_result,
    schedule_practice,
)
from app.services.reports.month_journal import report_month_local_day, report_month_zone
from app.services.reports.practice_exercises import (
    PracticeExercise,
    exercise_answers,
    render_exercise_note,
)
from app.services.reports.reminder_recipient import REVIEW_HOUR

MINI_WEEK_START_PREFIX = "miniweek_"
MINI_WEEK_FILENAME = "astro-ai-mini-week.ics"
MINI_FIELD_LIMIT = 150
MINI_START_MINUTES_LIMIT = 1440
MINI_REVIEW_OFFSET = timedelta(days=6)
MINI_REVIEW_UNTIL_HOUR = 21
MINI_HISTORY_PAGE_SIZE = 5
TITLE = "Проба на 7 дней"
RESULT = "Сравни, сколько минут заняло включиться и что получилось за первые 10 минут."
DEFAULT_ACTION = ("Выбери две похожие задачи. Одну начни привычным способом, во второй заранее запиши первый шаг. "
                  + RESULT + " В конце недели реши, какой способ стоит повторить.")
FIELDS = (
    ("Обычный подход", "Какая была задача? Что получилось за первые 10 минут работы?"),
    ("Новый подход", "Что изменил в похожей задаче? Что получилось за первые 10 минут работы?"),
    ("Итог недели", "Какой способ стоит повторить? Что в результате повлияло на твой выбор?"),
)
SHEET = PracticeExercise("mini-week", 1, TITLE, "Мини-разбор · Проба на 7 дней", (), FIELDS)
TIMING_FIELDS = (
    ("Минуты до старта · обычный подход", "Сколько целых минут прошло до первого действия?"),
    ("Минуты до старта · новый подход", "Сколько целых минут прошло до первого действия?"),
)
TIMING_SHEET = PracticeExercise("mini-week-timing", 1, "Время до старта", "Мини-разбор · Замеры", (), (("Обычный", ""), ("Новый", "")))
SECTION = re.compile(r"^#{1,6}\s+Проба на 7 дней\s*\n(.*?)(?=^#{1,6}\s|\Z)", re.MULTILINE | re.DOTALL)


def _start_minutes(note: str) -> list[int | None]:
    """Читает отдельно записанные минуты, оставляя старые текстовые заметки как есть."""
    _, values = exercise_answers(TIMING_SHEET, note)
    return [int(value) if value else None for value in values]


def _timing_payload(note: str) -> dict:
    """Готовит два замера и сравнение для обоих личных интерфейсов."""
    minutes = _start_minutes(note)
    ordinary, new = minutes
    comparison = None
    if ordinary is not None and new is not None:
        if ordinary == new:
            comparison = "Оба подхода заняли одинаковое время до первого действия."
        else:
            direction = "меньше" if new < ordinary else "больше"
            comparison = f"С новым подходом до первого действия ушло на {abs(new - ordinary)} мин {direction}."
        comparison += " Сравни также, что получилось за первые 10 минут работы."
    return {
        "timings": [{"label": label, "prompt": prompt, "value": value}
                    for (label, prompt), value in zip(TIMING_FIELDS, minutes, strict=True)],
        "comparison": comparison,
    }


def mini_practice_callback(report_id: int, starts_on: date | str | None = None) -> str:
    """Открывает упражнение по сохранённому мини-разбору."""
    callback = f"mweek:{report_id}"
    return f"{callback}:{starts_on}" if starts_on else callback


@dataclass(slots=True)
class MiniPractice:
    """Объединяет готовый мини-разбор, его анкету и текущую запись."""

    report: Report
    profile: BirthProfile
    plan: InteractivePractice
    progress: ReportPracticeProgress | None
    can_remind: bool
    reminder_attempted: bool = False

    @property
    def review_on(self) -> date | None:
        """Возвращает тот же день для упражнения, календаря и напоминания."""
        return self.progress.starts_on + MINI_REVIEW_OFFSET if self.progress and self.progress.starts_on else None

    def today(self, now: datetime | None = None) -> date:
        """Берёт местную дату той же анкеты, по которой началась практика."""
        return report_month_local_day({"timezone": self.profile.timezone}, now or datetime.now(UTC))

    def can_repeat(self, today: date) -> bool:
        """Разрешает новую попытку в другой день после итога или конца недели."""
        if not self.progress or not self.progress.starts_on or self.progress.starts_on >= today:
            return False
        return today > self.progress.starts_on + MINI_REVIEW_OFFSET or mini_practice_finished(self.plan, self.progress)

    def archived_entries(self) -> list[dict]:
        """Сохраняет порядок архива от новой попытки к старой."""
        entries = (self.progress.week_results or []) if self.progress else []
        return [entry for entry in entries if entry.get("starts_on") and entry["plan_key"] != self.plan.key]

    def payload(self) -> dict:
        """Показывает заметки, замеры и дату итоговой сверки личному интерфейсу."""
        entry = current_practice_entries(self.plan, self.progress).get(1, {})
        note = entry.get("text", "")
        _, answers = exercise_answers(SHEET, note)
        starts = self.progress.starts_on if self.progress else None
        review = self.review_on
        return {
            "report_id": self.report.id, "profile_id": self.profile.id, "profile_name": self.profile.name, "title": TITLE,
            "plan_key": self.plan.key, "action": self.plan.steps[0]["action"],
            "starts_on": starts.isoformat() if starts else None,
            "review_on": review.isoformat() if review else None,
            "fields": [{"label": label, "prompt": prompt, "value": answer}
                       for (label, prompt), answer in zip(FIELDS, answers, strict=True)],
            "revision": entry.get("revision"), "field_limit": MINI_FIELD_LIMIT, "reminder": self.reminder(),
            "can_repeat": self.can_repeat(self.today()), "history_count": len(self.archived_entries()),
            "minute_limit": MINI_START_MINUTES_LIMIT,
            "can_compare_reports": bool(answers[-1] and settings.astro_ephemeris_enabled),
            **_timing_payload(note),
        }

    def reminder(self, *, now: datetime | None = None) -> dict:
        """Показывает согласие и возможность поставить одно напоминание."""
        zone = report_month_zone({"timezone": (self.progress.reminder_timezone if self.progress else None)
                                  or self.profile.timezone})
        local = (now or datetime.now(UTC)).astimezone(zone)
        day = self.review_on
        upcoming = day is not None and (day > local.date() or (day == local.date() and local.hour < MINI_REVIEW_UNTIL_HOUR))
        eligible = self.can_remind and upcoming and not self.reminder_attempted and not mini_practice_finished(
            self.plan, self.progress,
        )
        return {
            "available": eligible and settings.practice_reminders_enabled and settings.telegram_delivery_enabled,
            "enabled": bool(eligible and self.progress and self.progress.reminder_timezone),
            "timezone": str(zone), "from_hour": REVIEW_HOUR, "until_hour": MINI_REVIEW_UNTIL_HOUR,
        }


def mini_practice_finished(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> bool:
    """Проверяет, что пользователь записал итог, в том числе до дня сверки."""
    entry = current_practice_entries(plan, progress).get(1, {})
    return bool(exercise_answers(SHEET, entry.get("text", ""))[1][-1])


def _mini_plan_key(step: dict) -> str:
    """Сохраняет ключ первой недели и добавляет дату к ключу повторов."""
    seed = f"mini-week\n{step['action']}"
    if day := step.get("repeat_on"):
        seed += f"\n{day}"
    return sha256(seed.encode()).hexdigest()


def mini_practice_plan(report: Report, progress: ReportPracticeProgress | None) -> InteractivePractice:
    """Оставляет формулировку из выданного текста и фиксирует её при старте."""
    if progress and progress.extra_steps:
        steps = progress.extra_steps
    else:
        match = SECTION.search(report.content_text or "")
        action = " ".join(match[1].split()) if match else ""
        steps = [{"title": TITLE, "action": action[:1000] or DEFAULT_ACTION, "result": RESULT}]
    return InteractivePractice(steps=steps, source="additional", key=_mini_plan_key(steps[0]), comparison_question=FIELDS[-1][1])


def mini_attempt_history(practice: MiniPractice, page: int, *, page_size: int = MINI_HISTORY_PAGE_SIZE) -> dict:
    """Возвращает личные ответы за выбранную страницу архива."""
    entries = practice.archived_entries()
    offset = page * page_size
    return {
        "page": page, "has_older": offset + page_size < len(entries),
        "attempts": [_archived_attempt(entry) for entry in entries[offset:offset + page_size]],
    }


def _archived_attempt(entry: dict) -> dict:
    """Показывает даты, заметки и замеры закрытой попытки без служебных ключей."""
    first = date.fromisoformat(entry["starts_on"])
    note = entry.get("text", "")
    _, answers = exercise_answers(SHEET, note)
    return {
        "starts_on": first.isoformat(), "review_on": (first + MINI_REVIEW_OFFSET).isoformat(),
        "fields": [{"label": label, "value": value} for (label, _), value in zip(FIELDS, answers, strict=True)],
        **_timing_payload(note),
    }


def mini_attempt_at(practice: MiniPractice, starts_on: str) -> dict | None:
    """Находит попытку, на которую указывает ссылка из календаря или чата."""
    for entry in practice.archived_entries():
        if entry["starts_on"] == starts_on:
            return _archived_attempt(entry)
    return None


async def load_mini_practice(
    session: AsyncSession, *, bot_id: int, user: User | None, report_id: int, for_update: bool = False,
) -> MiniPractice | None:
    """Проверяет право на мини-разбор и сериализует запись, если она нужна."""
    if for_update and user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    if not user or user.is_anonymized or user.bot_id != bot_id:
        return None
    eligible_order = (Order.amount == 0) & Order.web_payment_method.is_(None)
    query = (select(Report, BirthProfile, eligible_order).join(Order, Report.order_id == Order.id)
             .join(BirthProfile, Order.birth_profile_id == BirthProfile.id).where(
        Report.id == report_id, Report.bot_id == bot_id, Report.user_id == user.id,
        Report.product_code == "free_mini_report", Report.status.in_(("ready", "completed")),
        Report.content_text.is_not(None), Report.content_text != "", Order.bot_id == bot_id,
        Order.user_id == user.id, Order.status == "completed", BirthProfile.bot_id == bot_id, BirthProfile.user_id == user.id,
    ))
    if for_update:
        query = query.with_for_update(of=Report, key_share=True).execution_options(populate_existing=True)
    row = (await session.execute(query)).one_or_none()
    if row is None:
        return None
    report, profile, eligible = row
    progress = await session.get(ReportPracticeProgress, report_id, populate_existing=for_update)
    practice = MiniPractice(report, profile, mini_practice_plan(report, progress), progress,
                            bool(eligible and user.telegram_id and user.telegram_id > 0))
    if practice.review_on and practice.can_remind:
        practice.reminder_attempted = await session.get(
            PracticeReminderDelivery, (report_id, 1, practice.review_on), populate_existing=for_update,
        ) is not None
    return practice


def start_mini_practice(session: AsyncSession, practice: MiniPractice, key: str, *, now: datetime | None = None) -> None:
    """Сохраняет первый местный день упражнения при явном старте."""
    progress = progress_for_update(
        session, report_id=practice.report.id, plan=practice.plan, submitted_key=key, progress=practice.progress,
    )
    if progress.starts_on is None:
        schedule_practice(progress, practice.today(now))
    practice.progress = progress


def repeat_mini_practice(
    session: AsyncSession, practice: MiniPractice, key: str, *, now: datetime | None = None,
) -> None:
    """Под блокировкой закрывает текущие ответы и начинает одну новую попытку."""
    today = practice.today(now)
    progress = practice.progress
    if key != practice.plan.key or not progress or not practice.can_repeat(today):
        raise PracticeVersionChanged("Новая неделя доступна после итога или окончания текущей пробы, с новой даты.")
    current = current_practice_entries(practice.plan, progress).get(1, {})
    archive = {**current, "plan_key": key, "week": 1, "starts_on": progress.starts_on.isoformat()}
    progress.week_results = [archive, *practice.archived_entries()]
    step = {**practice.plan.steps[0], "repeat_on": today.isoformat()}
    practice.plan = replace(practice.plan, steps=[step], key=_mini_plan_key(step))
    progress_for_update(session, report_id=practice.report.id, plan=practice.plan,
                        submitted_key=practice.plan.key, progress=progress)
    progress.reminder_timezone = None
    schedule_practice(progress, today)
    practice.reminder_attempted = False


def save_mini_practice(
    session: AsyncSession, practice: MiniPractice, key: str, answers: list[str], revision: str | None,
    *, start_minutes: list[int | None] | None = None,
) -> None:
    """Сохраняет поля одной недели из чата или Mini App с проверкой редакции."""
    if not practice.progress or not practice.progress.starts_on or key != practice.plan.key:
        raise PracticeVersionChanged("Открой текущую пробу и начни неделю.")
    if len(answers) != len(FIELDS) or any(len(answer) > MINI_FIELD_LIMIT or "\x00" in answer for answer in answers):
        raise ValueError(f"В каждом поле можно сохранить до {MINI_FIELD_LIMIT} символов.")
    cleaned = [" ".join(answer.split()) for answer in answers]
    note = render_exercise_note(SHEET, "", cleaned) if any(cleaned) else ""
    if start_minutes is None:
        entry = current_practice_entries(practice.plan, practice.progress).get(1, {})
        start_minutes = _start_minutes(entry.get("text", ""))
    if len(start_minutes) != len(TIMING_FIELDS) or any(
        value is not None and (type(value) is not int or not 0 <= value <= MINI_START_MINUTES_LIMIT)
        for value in start_minutes
    ):
        raise ValueError(f"Укажи целое число минут от 0 до {MINI_START_MINUTES_LIMIT}.")
    if any(value is not None for value in start_minutes):
        note = render_exercise_note(TIMING_SHEET, note, ["" if value is None else str(value) for value in start_minutes])
    practice.progress = save_practice_result(
        session, report_id=practice.report.id, plan=practice.plan, progress=practice.progress,
        submitted_key=key, week=1, text=note, revision=revision,
    )
    if cleaned[-1] and practice.progress:
        practice.progress.reminder_timezone = None


def set_mini_practice_reminder(
    practice: MiniPractice, *, enabled: bool, key: str, now: datetime | None = None,
) -> None:
    """Сохраняет явное согласие или отключает его под блокировкой отчёта."""
    if key != practice.plan.key:
        raise PracticeVersionChanged("Открой текущую пробу, чтобы изменить напоминание.")
    if enabled:
        view = practice.reminder(now=now)
        if not practice.progress or practice.progress.plan_key != key or not view["available"]:
            raise PracticeVersionChanged("Напоминание для этой пробы сейчас недоступно.")
        practice.progress.reminder_timezone = view["timezone"]
    elif practice.progress:
        practice.progress.reminder_timezone = None


def mini_practice_calendar(practice: MiniPractice, username: str | None) -> Response | None:
    """Выгружает только день итоговой сверки и ссылку на личный чат."""
    day = practice.review_on
    if not day:
        return None
    username = (username or "").removeprefix("@")
    starts = practice.progress.starts_on
    url = (f"https://t.me/{username}?start={MINI_WEEK_START_PREFIX}{practice.report.id}_{starts}"
           if re.fullmatch(r"[A-Za-z0-9_]{5,32}", username) else None)
    uid = f"mini-week:{practice.report.bot_id}:{practice.report.id}"
    if practice.plan.steps[0].get("repeat_on"):
        uid += f":{starts}"
    event = CalendarEvent(uid, day,
                          "Astro AI · Итог пробной недели", "Сравни две похожие задачи и выбери следующий шаг.", url)
    body = render_calendar((event,), label="Mini Report Practice", created_at=practice.report.created_at)
    return private_calendar_attachment(body, filename=MINI_WEEK_FILENAME)
