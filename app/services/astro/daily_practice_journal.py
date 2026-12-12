"""Сохраняет дневное наблюдение и его исходную практику для Mini App и Telegram."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from secrets import token_hex

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.birth_profile import BirthProfile
from app.models.daily_practice_note import DailyPracticeNote
from app.services.astro.numerology import personal_practice_zone, recent_day_practices

DAILY_PRACTICE_NOTE_LIMIT = 600
WEEK_REVIEW_QUESTION = "Что стоит повторить и по какому признаку ты заметишь пользу?"


class DailyPracticeNoteConflict(ValueError):
    """Запись обновлена после открытия редактора."""


@dataclass(frozen=True, slots=True)
class DailyPracticeWeek:
    """Хранит календарные границы, наблюдения и переходы для одной анкеты."""

    on: date
    start: date
    end: date
    earliest: date
    today: date
    previous: date | None
    following: date | None
    previous_with_notes: date | None
    following_with_notes: date | None
    notes: tuple[DailyPracticeNote, ...]

    @property
    def available_days(self) -> int:
        """Считает прошедшие дни недели, начиная с доступной даты анкеты."""
        return (min(self.end, self.today) - max(self.start, self.earliest)).days + 1

    @property
    def review_month(self) -> str | None:
        """Выбирает месяц последней записи этой календарной недели."""
        return self.notes[-1].day.isoformat()[:7] if self.notes else None


async def daily_practice_week(
    session: AsyncSession, profile: BirthProfile, on: date | None = None, *, now: datetime | None = None,
) -> DailyPracticeWeek:
    """Читает местную календарную неделю и даты соседних недель с наблюдениями."""
    today = (now or datetime.now(UTC)).astimezone(personal_practice_zone(profile.timezone)).date()
    earliest = max(profile.birth_date, date(1900, 1, 1))
    if today < earliest:
        raise ValueError("Проверь дату рождения в анкете.")
    on = on or today
    if not earliest <= on <= today:
        raise ValueError("Выбери день от даты рождения до сегодня.")
    start = on - timedelta(days=on.weekday())
    end = start + timedelta(days=6)
    day = DailyPracticeNote.day
    notes = tuple(await session.scalars(select(DailyPracticeNote).where(
        DailyPracticeNote.birth_profile_id == profile.id,
        day.between(max(start, earliest), min(end, today)),
    ).order_by(day)))
    previous = max(start - timedelta(days=7), earliest) if earliest < start else None
    following = end + timedelta(days=1) if end < today else None
    before, after = None, None
    if previous or following:
        allowed = select(day).where(DailyPracticeNote.birth_profile_id == profile.id, day.between(earliest, today))
        earlier = allowed.where(day < start).order_by(day.desc()).limit(1).scalar_subquery()
        later = allowed.where(day > end).order_by(day).limit(1).scalar_subquery()
        before, after = (await session.execute(select(earlier, later))).one()
    return DailyPracticeWeek(
        on=on, start=start, end=end, earliest=earliest, today=today, previous=previous, following=following,
        previous_with_notes=before if before and previous and before < previous else None,
        following_with_notes=after if after and following and (after - following).days >= 7 else None, notes=notes,
    )


async def save_daily_practice_note(
    session: AsyncSession, profile: BirthProfile, day: date, text: str, revision: str | None,
    *, now: datetime | None = None,
) -> DailyPracticeNote | None:
    """Обновляет запись под блокировкой анкеты, взятой вызывающим кодом."""
    if "\x00" in text or len(text) > DAILY_PRACTICE_NOTE_LIMIT:
        raise ValueError(f"Проверь текст дневной записи. В ней может быть до {DAILY_PRACTICE_NOTE_LIMIT} символов.")
    text = text.strip()
    note = await session.get(DailyPracticeNote, (profile.id, day), populate_existing=True)
    if text == (note.text if note else ""):
        return note
    if revision != (note.revision if note else None):
        raise DailyPracticeNoteConflict("Запись изменилась в другом окне. Обнови её перед сохранением.")
    if not text and note is not None:
        await session.delete(note)
        return None
    if note is None:
        plan = recent_day_practices(profile.birth_date, profile.timezone, now=now)
        practice = next((item for item in plan["days"] if item["day"] == day.isoformat()), None)
        if not practice:
            raise ValueError("Новая запись доступна за последние семь дней.")
        note = DailyPracticeNote(birth_profile_id=profile.id, day=day, practice=practice)
        session.add(note)
    note.text = text
    note.revision = token_hex(16)
    return note
