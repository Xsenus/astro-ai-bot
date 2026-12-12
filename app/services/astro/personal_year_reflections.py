"""Сохраняет итог года и следующий шаг в личном дневнике анкеты."""

from datetime import UTC, datetime
from secrets import token_hex

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.birth_profile import BirthProfile
from app.models.personal_year_reflection import PersonalYearReflection
from app.services.astro.numerology import personal_practice_zone, personal_year_cycle

YEAR_REFLECTION_LIMIT = 600


class PersonalYearReflectionConflict(ValueError):
    """Итог уже изменился в другом редакторе."""


def year_reflection_view(note: PersonalYearReflection) -> dict:
    """Возвращает сохранённый текст и формулу, на которой был основан итог."""
    return {"year": note.year, "summary": note.summary, "next_step": note.next_step,
            "revision": note.revision, "practice": note.practice}


async def personal_year_reflections(
    session: AsyncSession, profile: BirthProfile, *, archive_through: int | None = None,
) -> list[PersonalYearReflection]:
    """Читает итоги только выбранной анкеты для архива или выгрузки."""
    query = select(PersonalYearReflection).where(PersonalYearReflection.birth_profile_id == profile.id)
    if archive_through is not None:
        query = query.where(PersonalYearReflection.year.between(profile.birth_date.year, archive_through))
    return list(await session.scalars(query.order_by(PersonalYearReflection.year)))


async def save_personal_year_reflection(
    session: AsyncSession, profile: BirthProfile, year: int, summary: str, next_step: str, revision: str | None,
    *, now: datetime | None = None,
) -> PersonalYearReflection | None:
    """Сохраняет оба поля под блокировкой анкеты и проверяет редакцию владельца."""
    today = (now or datetime.now(UTC)).astimezone(personal_practice_zone(profile.timezone)).date()
    if year < max(1000, profile.birth_date.year) or year > today.year:
        raise ValueError("Итог доступен за текущий или прошедший год анкеты.")
    if any(len(value) > YEAR_REFLECTION_LIMIT or "\x00" in value for value in (summary, next_step)):
        raise ValueError(f"В каждом поле можно сохранить до {YEAR_REFLECTION_LIMIT} символов.")
    summary, next_step = summary.strip(), next_step.strip()
    note = await session.get(PersonalYearReflection, (profile.id, year), populate_existing=True)
    if (summary, next_step) == ((note.summary, note.next_step) if note else ("", "")):
        return note
    if revision != (note.revision if note else None):
        raise PersonalYearReflectionConflict("Итог года изменился в другом окне. Сверь обе версии.")
    if not summary and not next_step:
        await session.delete(note)
        return None
    if note is None:
        cycle = personal_year_cycle(profile.birth_date, year)
        practice = next(item for item in cycle["years"] if item["year"] == year)
        note = PersonalYearReflection(birth_profile_id=profile.id, year=year, practice=practice)
        session.add(note)
    note.summary, note.next_step, note.revision = summary, next_step, token_hex(16)
    return note


def year_reflection_export_text(note: PersonalYearReflection, *, include_practice: bool) -> str:
    """Выгружает итог и следующий шаг вместе с исходной формулой по выбору владельца."""
    lines = [f"Итог личного года · {note.year}"]
    if include_practice:
        practice = note.practice
        lines.extend((f"Исходная практика · число {practice['number']} · {practice['theme']}",
                      f"Расчёт года · {practice['formula']}", practice["question"]))
    if note.summary:
        lines.append(f"Что сработало\n{note.summary}")
    if note.next_step:
        lines.append(f"Что беру дальше\n{note.next_step}")
    return "\n\n".join(lines)
