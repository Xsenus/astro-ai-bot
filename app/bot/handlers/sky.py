"""Показывает астрономические данные по запросу в Telegram."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, time, timedelta
from typing import TYPE_CHECKING

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from app.bot.handlers.common import is_shared_chat
from app.bot.keyboards.main import BTN_SKY
from app.config import settings
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.users import UserRepository
from app.services.astro.ephemeris import birth_profile_context, weekly_transits
from app.services.astro.planet_stations import STATION_TIME_NOTE, STATION_WINDOW_DAYS, station_calendar
from app.services.astro.sky import parse_sky_day, sky_snapshot
from app.services.astro.sky_year import (
    ECLIPSE_VISIBILITY,
    ELONGATION_NOTE,
    OPPOSITION_NOTE,
    SKY_YEAR_MAX,
    SKY_YEAR_MIN,
    sky_year,
)
from app.services.astro.transit_practice import transit_practice_text
from app.services.reports.calendar_export import planet_stations_ical, sky_year_ical
from app.services.reports.practice_links import (
    miniapp_sky_url,
    miniapp_transit_url,
    parse_sky_start,
    parse_transit_start,
)
from app.utils.dates import normalize_birth_input, parse_birth_time

if TYPE_CHECKING:
    from aiogram.filters import CommandObject
    from sqlalchemy.ext.asyncio import AsyncSession


SKY_DATE_HINT = "Для другой даты отправь <code>/sky 01.12.2026 15:30</code>. Время указывается в UTC."
SKY_NOW_ACTION = "sky:now"
SKY_YEAR_EXPORT = "sky_year_export:"
SKY_YEAR_HINT = f"Укажи год с {SKY_YEAR_MIN} по {SKY_YEAR_MAX}. Например, /skyyear 2027."
STATIONS_EXPORT = "stations_export:"
STATIONS_TIMESTAMP = "%Y%m%dT%H%M%S"
STATIONS_DATE_HINT = "Для другой даты отправь /stations 02.12.2026. Отсчёт начнётся в 00:00 UTC."


async def show_linked_sky(message: Message, bot_id: int, locator: str) -> None:
    """Открывает сохранённый момент из отчёта прямо в чате."""
    try:
        moment = parse_sky_start(locator)
    except ValueError:
        await message.answer(f"Не получилось открыть эту дату.\n{SKY_DATE_HINT}", parse_mode="HTML")
        return
    await show_sky(message, bot_id, moment=moment)


async def show_linked_transit(message: Message, session: AsyncSession, bot_id: int, locator: str) -> None:
    """Открывает выбранный транзит владельцу анкеты в личном чате."""
    if is_shared_chat(message):
        await message.answer("Открой событие календаря в личном чате с ботом.")
        return
    unavailable = "Этот транзит недоступен. Открой личный календарь и выбери дату."
    try:
        target = parse_transit_start(locator)
    except ValueError:
        await message.answer(unavailable)
        return
    if not settings.astro_ephemeris_enabled or not message.from_user:
        await message.answer(unavailable)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id, message.from_user.id)
    profile = await BirthProfileRepository(session).get_for_user(
        bot_id=bot_id, user_id=user.id, profile_id=target.profile_id,
    ) if user and not user.is_anonymized else None
    if not profile or not profile.birth_time:
        await message.answer(unavailable)
        return
    try:
        snapshot = await asyncio.to_thread(
            weekly_transits, birth_profile_context(profile), start_on=target.start_on, weeks=target.weeks,
        )
    except ValueError:
        await message.answer(unavailable)
        return
    event = next((
        event for period in snapshot.get("periods", (snapshot,)) for event in period.get("events", ())
        if event["key"] == target.key
    ), None)
    if event is None:
        await message.answer(unavailable)
        return
    keyboard = None
    if url := miniapp_transit_url(bot_id, target):
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Открыть в личном календаре", web_app=WebAppInfo(url=url)),
        ]])
    local = datetime.fromisoformat(event["local_time"])
    practice = transit_practice_text(event.get("practice"))
    content = (
        f"🪐 {local:%d.%m.%Y, %H:%M} · {snapshot['timezone']}\n"
        f"{event['transit']} · {event['aspect']} ({event['degrees']}°) · {event['natal']} в карте рождения\n\n"
        f"Вопрос для дневника\n{event['question']}"
    )
    await message.answer(
        f"{content}\n\n{practice}" if practice else content,
        reply_markup=keyboard,
    )


async def show_sky(
    message: Message, bot_id: int, command: CommandObject | None = None, *, moment: datetime | None = None,
) -> None:
    """Присылает фазу Луны и положения небесных тел сейчас или на указанную дату."""
    if command and command.args and command.args.strip():
        day_text, _, clock_text = normalize_birth_input(command.args).partition(" ")
        try:
            day = parse_sky_day(day_text)
        except ValueError as exc:
            await message.answer(f"{exc}\n{SKY_DATE_HINT}", parse_mode="HTML")
            return
        clock = time(12)
        if clock_text:
            try:
                parsed_clock = parse_birth_time(clock_text)
            except ValueError:
                parsed_clock = None
            if parsed_clock is None:
                await message.answer(f"Проверь время.\n{SKY_DATE_HINT}", parse_mode="HTML")
                return
            clock = parsed_clock
        moment = datetime.combine(day, clock, UTC)
    sky = sky_snapshot(moment)
    illumination = f"{sky.illuminated_percent:.1f}".replace(".", ",")
    distance = f"{sky.moon_distance_km:,}".replace(",", "\u202f")
    lines = [
        "🌙 <b>Небо на выбранную дату</b>" if moment else "🌙 <b>Небо сегодня</b>",
        f"{sky.calculated_at:%d.%m.%Y, %H:%M} UTC",
        "",
        f"{sky.icon} {sky.phase}. Освещено {illumination} % диска.",
        f"До Луны около {distance} км от центра Земли.",
    ]
    if change := sky.moon_sign_change:
        rounded = change.at + timedelta(seconds=30)
        lines.append(f"Следующая смена знака Луны · {change.sign} · {rounded:%d.%m.%Y, %H:%M} UTC")
    lines.extend([
        "",
        "<b>Ближайшие фазы · время UTC</b>",
        *(
            f"{event.name} · {event.at + timedelta(seconds=30):%d.%m.%Y, %H:%M}"
            for event in sky.events
        ),
        "",
        "<b>Положения на момент расчёта</b>",
        *(
            f"{position.name} · {position.sign} · {position.longitude:.2f}°".replace(".", ",")
            + (" · ретроградное движение" if position.retrograde else "")
            for position in sky.positions
        ),
        "",
        f"Тропические знаки и долготы от 0 до 360°. Расчёт {sky.source} из центра Земли.",
        "При ретроградном движении видимая с Земли долгота планеты уменьшается.",
        "",
        "Чтобы посмотреть небо сейчас, отправь /sky." if moment else SKY_DATE_HINT,
        "Затмения, времена года и противостояния планет · /skyyear",
        "Ближайшие развороты планет · /stations",
    ])
    keyboard = None
    if message.chat.type == "private":
        sky_url = miniapp_sky_url(bot_id, moment=moment)
        moon_url = miniapp_sky_url(bot_id, view="moon")
        if sky_url and moon_url:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🌙 Календарь Луны", web_app=WebAppInfo(url=moon_url))],
                [InlineKeyboardButton(
                    text="📍 Открыть этот момент в Mini App" if moment else "📍 Небо по городу",
                    web_app=WebAppInfo(url=sky_url),
                )],
            ])
    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=keyboard)


async def show_planet_stations(message: Message, command: CommandObject) -> None:
    """Показывает предстоящие развороты и предлагает сохранить их в календарь."""
    start = datetime.now(UTC).replace(microsecond=0)
    if command.args:
        try:
            day = parse_sky_day(command.args.strip())
        except ValueError as exc:
            await message.answer(f"{exc}\n{STATIONS_DATE_HINT}")
            return
        start = datetime.combine(day, time.min, UTC)
    calendar = await asyncio.to_thread(station_calendar, start)
    lines = [
        f"<b>Развороты планет на {STATION_WINDOW_DAYS} дней</b>",
        f"С {calendar.start:%d.%m.%Y, %H:%M} по {calendar.end:%d.%m.%Y, %H:%M} UTC",
        "",
    ]
    keyboard = None
    if calendar.events:
        lines.extend(
            f"{event.at + timedelta(seconds=30):%d.%m, %H:%M} · {event.planet} · {event.direction}"
            for event in calendar.events
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Скачать события (.ics)",
                                 callback_data=f"{STATIONS_EXPORT}{start:{STATIONS_TIMESTAMP}}"),
        ]])
    else:
        lines.append("В этот период разворотов нет.")
    lines.extend(("", STATION_TIME_NOTE, f"Расчёт {calendar.source}.", "", STATIONS_DATE_HINT))
    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=keyboard)


async def download_planet_stations(callback: CallbackQuery) -> None:
    """Отдаёт события для того периода, который был показан в сообщении."""
    if not isinstance(callback.message, Message) or not callback.data:
        await callback.answer("Открой развороты командой /stations.")
        return
    try:
        start = datetime.strptime(callback.data.removeprefix(STATIONS_EXPORT), STATIONS_TIMESTAMP).replace(tzinfo=UTC)
        parse_sky_day(start.date().isoformat())
    except ValueError:
        await callback.answer("Открой развороты командой /stations.")
        return
    await callback.answer()
    calendar = await asyncio.to_thread(station_calendar, start)
    if calendar.events:
        content = planet_stations_ical(calendar, created_at=datetime.now(UTC))
        await callback.message.answer_document(
            BufferedInputFile(content.encode("utf-8"), "astro-ai-planet-stations.ics"),
        )


async def show_sky_year(message: Message, command: CommandObject) -> None:
    """Показывает годовой календарь и предлагает скачать те же события."""
    now = datetime.now(UTC)
    value = (command.args or str(now.year)).strip()
    if len(value) != 4 or not value.isascii() or not value.isdecimal():
        await message.answer(SKY_YEAR_HINT)
        return
    try:
        calendar = await asyncio.to_thread(sky_year, int(value))
    except ValueError:
        await message.answer(SKY_YEAR_HINT)
        return
    lines = [f"<b>События неба · {calendar.year}</b>", "Время UTC", ""]
    for event in calendar.events:
        lines.append(f"{event.at + timedelta(seconds=30):%d.%m · %H:%M} · {event.name}")
        if event.detail:
            lines.append(event.detail)
    lines.extend(("", ECLIPSE_VISIBILITY, OPPOSITION_NOTE, ELONGATION_NOTE, f"Расчёт {calendar.source}."))
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Скачать события (.ics)", callback_data=f"{SKY_YEAR_EXPORT}{calendar.year}"),
    ]])
    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=keyboard)


async def show_current_sky(callback: CallbackQuery, bot_id: int) -> None:
    """Показывает текущие положения по кнопке без анкеты."""
    await callback.answer()
    if isinstance(callback.message, Message):
        await show_sky(callback.message, bot_id)


async def download_sky_year(callback: CallbackQuery) -> None:
    """Отправляет iCalendar по кнопке под общедоступным списком событий."""
    if not isinstance(callback.message, Message) or not callback.data:
        await callback.answer("Открой календарь командой /skyyear.")
        return
    await callback.answer()
    year = int(callback.data.removeprefix(SKY_YEAR_EXPORT))
    calendar = await asyncio.to_thread(sky_year, year)
    content = sky_year_ical(calendar, created_at=datetime.now(UTC))
    await callback.message.answer_document(BufferedInputFile(content.encode("utf-8"), f"astro-ai-sky-{year}.ics"))


def build_router() -> Router:
    """Подключает команду и кнопку календаря к Telegram-меню."""
    router = Router(name="sky")
    router.message.register(show_sky, Command("sky"))
    router.message.register(show_sky, F.text == BTN_SKY)
    router.callback_query.register(show_current_sky, F.data == SKY_NOW_ACTION)
    router.message.register(show_planet_stations, Command("stations"))
    router.callback_query.register(download_planet_stations, F.data.regexp(r"^stations_export:[0-9]{8}T[0-9]{6}$"))
    router.message.register(show_sky_year, Command("skyyear"))
    router.callback_query.register(download_sky_year, F.data.regexp(r"^sky_year_export:(?:19[0-9]{2}|20[0-9]{2}|2100)$"))
    return router
