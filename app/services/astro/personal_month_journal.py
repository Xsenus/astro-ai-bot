"""Читает и сохраняет личный дневник для Telegram и Mini App."""

from datetime import UTC, date, datetime
from hashlib import sha256
from secrets import token_hex

from sqlalchemy import extract, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.birth_profile import BirthProfile
from app.models.daily_practice_note import DailyPracticeNote
from app.models.month_note import MonthNote
from app.services.astro.numerology import (
    MONTH_NAMES, month_review_day, numerology_snapshot, personal_month_practice, personal_practice_zone,
    personal_year_cycle,
)
from app.services.astro.personal_year_reflections import personal_year_reflections, year_reflection_view
from app.utils.dates import MONTH_NAMES as RUSSIAN_MONTH_FORMS


PERSONAL_MONTH_NOTE_LIMIT = 1200
PERSONAL_MONTH_REVIEW_QUESTION = "Что из прошлой записи стоит повторить или изменить в этом месяце?"
SAME_NUMBER_REVIEW_QUESTION = "Что тогда получилось и по какому признаку ты проверишь, сработает ли это снова?"
DAILY_MONTH_REVIEW_QUESTION = "Какое наблюдение стоит повторить в следующем месяце и по какому признаку ты проверишь результат?"
YEAR_MONTH_COMPARISON_QUESTION = (
    "Что изменилось между этими записями? Какой шаг стоит повторить и по какому признаку ты проверишь результат?"
)


class PersonalMonthNoteConflict(ValueError):
    """Другой редактор уже сохранил свою версию этой записи."""


def _local_day(profile: BirthProfile, now: datetime | None) -> date:
    """Определяет сегодня в часовом поясе анкеты."""
    return (now or datetime.now(UTC)).astimezone(personal_practice_zone(profile.timezone)).date()


def month_note_practice(note: MonthNote) -> dict | None:
    """Возвращает исходный расчёт записи при наличии предусмотренных полей."""
    practice = note.practice
    fields = ("label", "theme", "formula", "year_formula", "action", "question")
    if (isinstance(practice, dict) and practice.get("period") == note.period
            and type(practice.get("number")) is int and 1 <= practice["number"] <= 9
            and all(isinstance(practice.get(key), str) for key in fields)):
        return practice
    return None


def month_note_practice_text(note: MonthNote) -> str | None:
    """Форматирует сохранённое упражнение для сообщения или выгрузки."""
    if practice := month_note_practice(note):
        return (
            f"Исходная практика · число {practice['number']} · {practice['theme']}\n"
            f"Расчёт года · {practice['year_formula']}\nРасчёт месяца · {practice['formula']}\n"
            f"{practice['action']}\n{practice['question']}"
        )
    return None


async def recent_daily_note_months(
    session: AsyncSession, profile: BirthProfile, *, limit: int, now: datetime | None = None,
) -> list[str]:
    """Добавляет месяцы с дневными записями в список редактора личного месяца."""
    year = extract("year", DailyPracticeNote.day)
    month = extract("month", DailyPracticeNote.day)
    rows = await session.execute(select(year, month).where(
        DailyPracticeNote.birth_profile_id == profile.id,
        DailyPracticeNote.day.between(profile.birth_date, _local_day(profile, now)),
    ).distinct().order_by(year.desc(), month.desc()).limit(limit))
    return [f"{int(y):04d}-{int(m):02d}" for y, m in rows]


async def personal_month_daily_notes(
    session: AsyncSession, profile: BirthProfile, period: str, *, now: datetime | None = None, limit: int | None = None,
) -> list[DailyPracticeNote]:
    """Читает наблюдения только за выбранный месяц по местным датам анкеты."""
    start = date.fromisoformat(f"{period}-01")
    end = month_review_day(period)
    today = _local_day(profile, now)
    if end < profile.birth_date or start > today:
        raise ValueError("Выбери месяц от даты рождения до текущего месяца.")
    notes = await session.scalars(select(DailyPracticeNote).where(
        DailyPracticeNote.birth_profile_id == profile.id,
        DailyPracticeNote.day.between(max(start, profile.birth_date), min(end, today)),
    ).order_by(DailyPracticeNote.day).limit(limit))
    return list(notes)


def personal_month_daily_excerpt(note: DailyPracticeNote) -> str:
    """Подписывает цитату по дате в том же формате, что использовал редактор Mini App."""
    day = note.day
    return f"{day.day} {RUSSIAN_MONTH_FORMS[day.month - 1][1]} {day.year} г.\n{note.text}"


def personal_month_daily_draft(source: DailyPracticeNote, target: MonthNote | None) -> tuple[str, str] | None:
    """Составляет итог для просмотра и привязывает подтверждение к обеим редакциям."""
    excerpt = personal_month_daily_excerpt(source)
    existing = target.text if target else ""
    if excerpt in existing:
        return None
    draft = "\n\n".join(filter(None, (existing, excerpt)))
    if len(draft) > PERSONAL_MONTH_NOTE_LIMIT:
        raise ValueError("В итоге не хватает места. Сократи месячную запись и попробуй снова.")
    revision = sha256(f"{source.revision}:{target.revision if target else ''}".encode()).hexdigest()[:16]
    return draft, revision


def _month_reference_view(note: MonthNote, *, same_number: bool) -> dict:
    """Показывает заметку вместе с упражнением, сохранённым при записи."""
    original = month_note_practice(note)
    return {
        "period": note.period,
        "label": f"{MONTH_NAMES[int(note.period[5:]) - 1]} {note.period[:4]}",
        "text": note.text,
        "same_number": same_number,
        "question": SAME_NUMBER_REVIEW_QUESTION if same_number else PERSONAL_MONTH_REVIEW_QUESTION,
        "practice": {key: original[key] for key in ("action", "question")} if original else None,
    }


async def personal_month_comparison_source(
    session: AsyncSession, profile: BirthProfile, period: str, month: dict,
) -> dict | None:
    """Открывает именно тот предыдущий месяц, который выбрал владелец."""
    if not profile.birth_date.isoformat()[:7] <= period < month["period"]:
        return None
    note = await session.get(MonthNote, (profile.id, period))
    if note is None or not note.text:
        return None
    original = month_note_practice(note)
    if original is None:
        year, calendar_month = map(int, period.split("-"))
        original = personal_month_practice(profile.birth_date, year, calendar_month)
    if original["number"] != month["number"]:
        return None
    return _month_reference_view(note, same_number=True)


async def personal_month_references(
    session: AsyncSession, profile: BirthProfile, period: str, month_number: int, *, now: datetime | None = None,
) -> tuple[dict | None, dict | None]:
    """Находит последнюю запись и последнее наблюдение по той же теме у одной анкеты."""
    saved_periods = (await session.execute(
        select(MonthNote.period, MonthNote.practice["number"].as_integer()).where(
            MonthNote.birth_profile_id == profile.id,
            MonthNote.period >= profile.birth_date.isoformat()[:7],
            MonthNote.period < period,
            MonthNote.period <= _local_day(profile, now).isoformat()[:7],
            MonthNote.text != "",
        ).order_by(MonthNote.period.desc())
    )).all()
    if not saved_periods:
        return None, None
    nearest = saved_periods[0].period
    same_number = None
    for saved_period, number in saved_periods:
        year, month = map(int, saved_period.split("-"))
        if number is None:
            number = personal_month_practice(profile.birth_date, year, month)["number"]
        if number == month_number:
            same_number = saved_period
            break
    wanted = {nearest} if same_number is None else {nearest, same_number}
    rows = await session.scalars(select(MonthNote).where(
        MonthNote.birth_profile_id == profile.id, MonthNote.period.in_(wanted), MonthNote.text != "",
    ))
    entries = {note.period: _month_reference_view(note, same_number=note.period == same_number) for note in rows}
    return entries.get(nearest), entries.get(same_number) if same_number != nearest else None


async def personal_year_review(
    session: AsyncSession, profile: BirthProfile, period: str, *, now: datetime | None = None,
) -> dict:
    """Связывает годы цикла с месяцами, где у владельца уже есть наблюдения."""
    today = _local_day(profile, now)
    reference_year = int(period[:4])
    plan = personal_year_cycle(profile.birth_date, reference_year)
    first_year = min(plan["start_year"], reference_year - 1)
    first_period = max(f"{first_year:04d}-01", profile.birth_date.isoformat()[:7])
    last_period = min(f"{plan['end_year']:04d}-12", today.isoformat()[:7])
    saved_periods = select(MonthNote.period).where(
        MonthNote.birth_profile_id == profile.id, MonthNote.text != "",
        MonthNote.period.between(profile.birth_date.isoformat()[:7], today.isoformat()[:7]),
    )
    periods = await session.scalars(saved_periods.where(
        MonthNote.period.between(first_period, last_period),
    ).order_by(MonthNote.period.desc()))
    activity = {}
    for saved_period in periods:
        year, month = map(int, saved_period.split("-"))
        item = {"period": saved_period, "label": f"{MONTH_NAMES[month - 1]} {year}"}
        summary = activity.setdefault(year, {**item, "count": 0, "periods": []})
        summary["count"] += 1
        summary["periods"].append(item)
    for year in plan["years"]:
        year["journal"] = activity.get(year["year"])
    reflections = await personal_year_reflections(session, profile, archive_through=today.year)
    by_year = {note.year: note for note in reflections}
    for year in plan["years"]:
        note = by_year.get(year["year"])
        year["reflection"] = year_reflection_view(note) if note else None
        prior = next((item for item in reversed(reflections) if item.year < year["year"] and item.next_step), None)
        year["previous_reflection"] = {"year": prior.year, "next_step": prior.next_step} if prior else None
    plan["previous_journal"] = activity.get(reference_year - 1)
    older = await session.scalar(saved_periods.where(
        MonthNote.period < first_period,
    ).order_by(MonthNote.period.desc()).limit(1))
    newer = await session.scalar(saved_periods.where(
        MonthNote.period > last_period,
    ).order_by(MonthNote.period.asc()).limit(1))
    archived = {int(item[:4]): item for item in (older, newer) if item}
    archived.update({year: entry["period"] for year, entry in activity.items()})
    for note in reflections:
        month = profile.birth_date.month if note.year == profile.birth_date.year else 1
        archived.setdefault(note.year, f"{note.year:04d}-{month:02d}")
    archive = sorted(archived.values())
    for year in plan["years"]:
        year["journal_navigation"] = {
            "older": next((item for item in reversed(archive) if int(item[:4]) < year["year"]), None),
            "newer": next((item for item in archive if int(item[:4]) > year["year"]), None),
        }
    plan["current_period"] = today.isoformat()[:7]
    plan["has_reflections"] = bool(reflections)
    return plan


async def personal_year_month_comparison(
    session: AsyncSession, profile: BirthProfile, year: int, *, now: datetime | None = None,
    periods: tuple[str, str] | None = None,
) -> dict | None:
    """Сравнивает две месячные записи выбранного года той же анкеты."""
    today = _local_day(profile, now)
    if not max(1000, profile.birth_date.year) <= year <= today.year:
        raise ValueError("Выбери текущий или прошедший год анкеты.")
    start = max(f"{year:04d}-01", profile.birth_date.isoformat()[:7])
    end = min(f"{year:04d}-12", today.isoformat()[:7])
    notes = (await session.scalars(select(MonthNote).where(
        MonthNote.birth_profile_id == profile.id, MonthNote.period.between(start, end), MonthNote.text != "",
    ).order_by(MonthNote.period))).all()
    by_period = {note.period: note for note in notes}
    if periods is not None and (periods[0] == periods[1] or any(period not in by_period for period in periods)):
        raise ValueError("Выбери два разных месяца с записями в этом году.")
    if len(notes) < 2:
        return None
    selected = [by_period[period] for period in sorted(periods)] if periods else [notes[0], notes[-1]]
    labels = {note.period: f"{MONTH_NAMES[int(note.period[5:]) - 1]} {year}" for note in notes}
    entries = []
    for note in selected:
        original = month_note_practice(note)
        excerpt = note.text if len(note.text) <= 360 else note.text[:360].rstrip() + "…"
        entries.append({
            "period": note.period, "label": labels[note.period], "excerpt": excerpt,
            "theme": original["theme"] if original else None,
        })
    return {
        "year": year, "entries": entries, "question": YEAR_MONTH_COMPARISON_QUESTION,
        "months": [{"period": period, "label": label} for period, label in labels.items()],
    }


async def save_personal_month_note(
    session: AsyncSession, profile: BirthProfile, period: str, text: str, revision: str | None,
) -> MonthNote | None:
    """Сохраняет запись после проверки версии под блокировкой анкеты."""
    current = numerology_snapshot(profile.birth_date, profile.timezone)
    if current is None or period > current["months"][0]["period"]:
        raise ValueError("Запись доступна за текущий или прошедший месяц.")
    if len(text) > PERSONAL_MONTH_NOTE_LIMIT or "\x00" in text:
        raise ValueError(f"В заметке должно быть не больше {PERSONAL_MONTH_NOTE_LIMIT} символов.")
    cleaned = text.strip()
    note = await session.get(MonthNote, (profile.id, period))
    if cleaned == (note.text if note else ""):
        return note
    if revision != (note.revision if note else None):
        raise PersonalMonthNoteConflict("Запись уже изменилась в другом окне. Обнови её перед сохранением.")
    if not cleaned and note is not None:
        await session.delete(note)
        return None
    if note is None:
        if period < profile.birth_date.isoformat()[:7]:
            raise ValueError("Выбери месяц от даты рождения до текущего месяца.")
        year, month = map(int, period.split("-"))
        note = MonthNote(birth_profile_id=profile.id, period=period,
                         practice=personal_month_practice(profile.birth_date, year, month))
        session.add(note)
    note.text = cleaned
    note.revision = token_hex(16)
    return note
