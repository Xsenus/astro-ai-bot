"""Собирает приватные выгрузки iCalendar для сверок и точных транзитов."""

import hmac
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Iterable, Literal

from fastapi import Response

from app.config import settings
from app.models.bot import Bot
from app.services.astro.planet_stations import STATION_TIME_NOTE, StationCalendar
from app.services.astro.sky_year import ECLIPSE_VISIBILITY, ELONGATION_NOTE, OPPOSITION_NOTE, SkyYear
from app.services.astro.transit_practice import transit_practice_text
from app.services.reports.practice_links import (
    PersonalTransitLink, report_practice_link, telegram_transit_url, telegram_trial_review_url, web_trial_review_url,
)

ASPECT_REVIEWS_FILENAME = "astro-ai-aspect-reviews.ics"
NO_ASPECT_REVIEWS = "Нет назначенных сверок по аспектам."
TRIAL_REVIEWS_FILENAME = "astro-ai-trial-reviews.ics"
TRIAL_REVIEW_FILENAME = "astro-ai-trial-review.ics"
NO_TRIAL_REVIEWS = "Нет назначенных дат незавершённых проб."


@dataclass(frozen=True, slots=True)
class CalendarEvent:
    """Поля одного события до экранирования и переноса строк."""

    identity: str
    starts_at: date | datetime
    title: str
    note: str
    url: str | None = None
    sequence: int | None = None
    updated_at: datetime | None = None


def _escape(value: str) -> str:
    """Экранирует текстовые свойства события по формату iCalendar."""
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    return text.replace("\\", "\\\\").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def _fold(line: str) -> str:
    """Делит длинные строки по 75 байт без разрыва кодовой точки."""
    parts = []
    part = ""
    size = 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            parts.append(part)
            part, size = " ", 1
        part += char
        size += width
    return "\r\n".join((*parts, part))


def _calendar_stamp(instant: datetime) -> str:
    """Форматирует момент изменения календарного события в UTC."""
    utc = instant.replace(tzinfo=UTC) if instant.tzinfo is None else instant.astimezone(UTC)
    return utc.strftime("%Y%m%dT%H%M%SZ")


def render_calendar(events: Iterable[CalendarEvent], *, label: str, created_at: datetime) -> str:
    """Записывает даты сверок и точные моменты в UTC, присваивая событиям непрозрачные UID."""
    key = settings.secret_key.encode()
    default_stamp = _calendar_stamp(created_at)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//Astro AI//{label}//RU", "CALSCALE:GREGORIAN"]
    for event in events:
        stamp = _calendar_stamp(event.updated_at) if event.updated_at else default_stamp
        uid = hmac.digest(key, event.identity.encode(), "sha256").hex()
        start = event.starts_at
        if isinstance(start, datetime):
            start_property = start.astimezone(UTC).strftime("DTSTART:%Y%m%dT%H%M%SZ")
        else:
            start_property = "DTSTART;VALUE=DATE:" + start.isoformat().replace("-", "")
        lines.extend((
            "BEGIN:VEVENT", f"UID:{uid}@astro-ai.invalid", f"DTSTAMP:{stamp}",
            start_property, "SUMMARY:" + _escape(event.title),
            "DESCRIPTION:" + _escape(event.note),
        ))
        if event.url:
            lines.append("URL:" + event.url)
        if event.sequence is not None:
            lines.append(f"SEQUENCE:{event.sequence}")
        lines.extend(("CLASS:PRIVATE", "TRANSP:TRANSPARENT", "END:VEVENT"))
    return "\r\n".join(_fold(line) for line in (*lines, "END:VCALENDAR", ""))


def aspect_reviews_ical(bot: Bot, items: list[dict], *, created_at: datetime) -> str | None:
    """Экспортирует сроки с переходом к записи, сохраняя личные поля в отчёте."""
    events = []
    for item in items:
        review = item["aspect_review"]
        report_id, key = review["report_id"], review["aspect_key"]
        destination = report_practice_link(bot, item["order"], report_id)
        url = destination.aspect_url(key) if destination else None
        description = "Вернись к практике по аспекту и запиши результат."
        if url:
            description += "\n" + url
        events.append(CalendarEvent(
            f"aspect-review:{bot.id}:{report_id}:{key}",
            date.fromisoformat(review["next_review_on"]),
            f"Astro AI · {review['next_title']} · {review['chart_title']}",
            description,
            url,
        ))
    return render_calendar(events, label="Aspect Reviews", created_at=created_at) if events else None


def trial_review_calendar_event(
    bot: Bot, trial_id: int, day: date, *, web: bool = False, sequence: int = 0, updated_at: datetime | None = None,
) -> CalendarEvent:
    """Сохраняет один UID для отдельной сверки и общего файла."""
    link = web_trial_review_url(bot, trial_id) if web else telegram_trial_review_url(bot, trial_id)
    note = "Вернись к упражнению и сравни результат с первым наблюдением."
    if link:
        note += "\n" + link
    return CalendarEvent(f"trial-review:{bot.id}:{trial_id}", day, "Astro AI · Сверка пробы", note, link,
                         sequence=sequence, updated_at=updated_at)


def trial_reviews_ical(bot: Bot, items: list[dict], *, created_at: datetime, web: bool = False) -> str | None:
    """Экспортирует открытые даты проб и ссылки с проверкой владельца."""
    events = [
        trial_review_calendar_event(
            bot, item["id"], date.fromisoformat(item["review_on"]), web=web,
            sequence=item.get("calendar_sequence", 0), updated_at=item.get("calendar_updated_at"),
        )
        for item in items
    ]
    return render_calendar(events, label="Trial Reviews", created_at=created_at) if events else None


def personal_transits_ical(
    snapshot: dict, *, bot_id: int, profile_id: int, created_at: datetime,
    telegram_username: str | None = None, weeks: Literal[1, 4, 12] = 1,
) -> str | None:
    """Выгружает точные события из уже рассчитанного периода."""
    events = []
    start_on = date.fromisoformat(snapshot["start_date"]) if telegram_username and snapshot.get("start_date") else None
    for period in snapshot.get("periods", (snapshot,)):
        for transit in period.get("events", ()):
            moment = datetime.fromisoformat(transit["local_time"])
            degrees = transit["degrees"]
            planet, natal = transit["transit"], transit["natal"]
            link = None
            if start_on and (key := transit.get("key")):
                link = telegram_transit_url(telegram_username, PersonalTransitLink(profile_id, start_on, weeks, key))
            hint = (f"Записать наблюдение об этом событии\n{link}" if link
                    else "Записать наблюдение можно в разделе «Небо» Astro AI.")
            text = "\n\n".join(filter(None, (transit["question"], transit_practice_text(transit.get("practice")), hint)))
            events.append(CalendarEvent(
                f"transit:{bot_id}:{profile_id}:{moment.date()}:{planet}:{natal}:{degrees}",
                moment,
                f"Astro AI · {planet} — {transit['aspect']} ({degrees}°) — {natal} в карте рождения",
                text,
                link,
            ))
    return render_calendar(events, label="Personal Transits", created_at=created_at) if events else None


def sky_year_ical(calendar: SkyYear, *, created_at: datetime) -> str:
    """Сохраняет те же моменты, которые показаны в годовом календаре."""
    events = []
    for event in calendar.events:
        identity = f"sky-year:{event.kind}:{event.at.date()}"
        note = f"Расчёт {calendar.source}."
        if event.kind == "opposition":
            identity += f":{event.name}"
            note += f" {OPPOSITION_NOTE}"
        elif event.kind == "elongation":
            identity += f":{event.name}"
            note += f" {event.detail} {ELONGATION_NOTE}"
        elif event.kind in {"solar_eclipse", "lunar_eclipse"}:
            note += f" {ECLIPSE_VISIBILITY}"
        events.append(CalendarEvent(identity, event.at, event.name, note))
    return render_calendar(events, label="Sky Year", created_at=created_at)


def planet_stations_ical(calendar: StationCalendar, *, created_at: datetime) -> str:
    """Сохраняет развороты с одинаковыми UID в перекрывающихся окнах."""
    events = (
        CalendarEvent(
            f"planet-station:{event.planet}:{event.at.date()}:{event.retrograde}", event.at,
            f"Astro AI · {event.planet} · {event.direction}",
            f"{STATION_TIME_NOTE} Расчёт {calendar.source}.",
        )
        for event in calendar.events
    )
    return render_calendar(events, label="Planet Stations", created_at=created_at)


def public_calendar_attachment(content: str, *, filename: str) -> Response:
    """Выдаёт публичный календарь, доступный для загрузчика Telegram Web."""
    return Response(content, media_type="text/calendar", headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        "Access-Control-Allow-Origin": "https://web.telegram.org",
        "Content-Disposition": f'attachment; filename="{filename}"',
    })


def private_calendar_attachment(content: str, *, filename: str) -> Response:
    """Выдаёт файл без сохранения в общем кэше."""
    return Response(content, media_type="text/calendar", headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'attachment; filename="{filename}"',
    })
