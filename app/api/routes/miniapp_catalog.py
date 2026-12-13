"""Витрина Mini App и общедоступный календарь событий."""

from dataclasses import replace
from datetime import UTC, datetime, time
from functools import lru_cache
from hashlib import sha256
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.miniapp_base import ASSETS, MONTH_PATTERN, SKY_DATE_PATTERN, get_miniapp_bot
from app.config import settings
from app.localization import LANGUAGES, LOCALES
from app.database import get_session
from app.services.bots.appearance import interface_theme
from app.models.bot import Bot
from app.repositories.products import ProductRepository
from app.services.astro.local_birth_time import BirthTimeSelectionError, resolve_birth_time
from app.services.astro.locations import PlaceSelectionError, select_birth_place
from app.services.astro.planet_stations import StationCalendar, station_calendar
from app.services.astro.sky import (
    SkySnapshot,
    daylight_for_place,
    lunar_month,
    parse_sky_day,
    sky_snapshot,
)
from app.services.astro.sky_year import (
    SKY_YEAR_MAX,
    SKY_YEAR_MIN,
    SkyYear,
    local_solar_calendar,
    sky_year,
)
from app.services.astro.solar_options import SOLAR_PRODUCTS
from app.services.payments.checkout_terms import purchase_terms_required, purchase_terms_url
from app.services.payments.stars_checkout import available_star_prices
from app.services.reports.calendar_export import (
    CalendarEvent,
    planet_stations_ical,
    public_calendar_attachment,
    render_calendar,
    sky_year_ical,
)
from app.services.reports.catalog import (
    PAIR_PRODUCT,
    REPORT_EDITIONS,
    birth_profile_requirement,
    checkout_contents_variants,
    finance_method_example,
    moon_method_comparison_params,
    report_methodology,
)
from app.services.reports.child_observations import (
    CHILD_FOCUS_LABELS,
    CHILD_PRODUCT,
    child_observation_examples,
)
from app.services.reports.finance_focus import FINANCE_FOCUS_LABELS, FINANCE_PRODUCT
from app.services.reports.practice_links import telegram_report_trial_url
from app.services.reports.samples import (
    PAIR_SAMPLE,
    child_sample_views,
    date_only_sample_view,
    finance_sample_views,
    report_sample_pages,
    report_sample_reading,
    report_sample_url,
)
from app.services.reports.themes import COVER_THEMES
from app.services.reports.trial import TRIAL_STEPS

router = APIRouter()


SCRIPT_PARTS = (
    "01-sky.js", "02-profiles.js", "03-personal-plan.js", "04-transits-journal.js",
    "05-checkout.js", "06-products.js", "07-trials.js", "08-reader.js", "09-library.js",
    "10-report-months.js", "11-solar.js", "12-practice.js", "13-exercises.js", "14-start.js",
)


@lru_cache(maxsize=1)
def client_script() -> tuple[bytes, str]:
    """Собирает один скрипт в исходном порядке, с общей областью видимости и строгим режимом."""
    files = [ASSETS / "miniapp.js", *(ASSETS / "features" / name for name in SCRIPT_PARTS)]
    content = b"".join(path.read_bytes() for path in files)
    return content, f'"{sha256(content).hexdigest()}"'


@router.get("/assets/{filename}", include_in_schema=False)
def miniapp_asset(filename: str, request: Request):
    """Отдаёт стили и скрипт приложения из ограниченного списка."""
    if filename in {"language.js", "language.css"} or filename in {
        f"locale-{code}.json" for code in LANGUAGES if code != "ru"
    }:
        path = LOCALES / filename[7:] if filename.startswith("locale-") else ASSETS / filename
        return FileResponse(path, headers={"Cache-Control": "public, no-cache", "X-Content-Type-Options": "nosniff"})
    if filename == "miniapp.js":
        content, etag = client_script()
        headers = {"ETag": etag, "Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        return Response(content, media_type="text/javascript", headers=headers)
    if filename != "miniapp.css":
        raise HTTPException(404)
    return FileResponse(ASSETS / filename, headers={"X-Content-Type-Options": "nosniff"})


@router.get("/{bot_id:int}", include_in_schema=False)
async def miniapp_page(bot: Bot = Depends(get_miniapp_bot)):
    """Отдаёт окно Mini App и браузерный просмотр витрины."""
    return FileResponse(ASSETS / "index.html", headers={
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": (
            "default-src 'self'; script-src 'self' https://telegram.org; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'"
        ),
    })


@router.get("/{bot_id:int}/catalog")
async def miniapp_catalog(bot: Bot = Depends(get_miniapp_bot), session: AsyncSession = Depends(get_session)):
    """Возвращает программу отчётов и цены, указанные в админке."""
    items = await ProductRepository(session).list_for_bot(bot.id)
    prices = await available_star_prices(session, bot)
    example = finance_method_example()
    return {
        "interface_theme": await interface_theme(session, bot.id),
        "brand": bot.brand_name, "username": bot.telegram_username,
        "privacy_url": purchase_terms_url(bot.privacy_url), "support_url": purchase_terms_url(bot.support_url),
        "products": [{
            "id": p.id, "code": p.code, "title": p.title, "description": p.description or "",
            "price": str(p.price), "currency": p.currency, "stars": prices.get(p.code),
            "edition": REPORT_EDITIONS.get(p.code),
            "sample_pdf": report_sample_url(p.code),
            "sample_pages": report_sample_pages(p.code),
            "sample_reading": bool(report_sample_reading(p.code)),
            "date_only_sample": date_only_sample_view(p.code) if settings.astro_ephemeris_enabled else None,
            "pair_sample_pdf": report_sample_url(PAIR_SAMPLE) if p.code == PAIR_PRODUCT and settings.astro_ephemeris_enabled else None,
            "pair_sample_pages": report_sample_pages(PAIR_SAMPLE) if p.code == PAIR_PRODUCT and settings.astro_ephemeris_enabled else None,
            "pair_sample_reading": p.code == PAIR_PRODUCT and settings.astro_ephemeris_enabled and bool(report_sample_reading(PAIR_SAMPLE)),
            "pair_date_only_sample": date_only_sample_view(PAIR_SAMPLE)
            if p.code == PAIR_PRODUCT and settings.astro_ephemeris_enabled else None,
            "has_solar_options": settings.astro_ephemeris_enabled and p.code in SOLAR_PRODUCTS,
            "finance_focuses": FINANCE_FOCUS_LABELS if p.code == FINANCE_PRODUCT else None,
            "finance_samples": [
                {**sample, "trial_url": telegram_report_trial_url(bot, p.id, finance_focus=sample["focus"])}
                for sample in finance_sample_views()
            ] if p.code == FINANCE_PRODUCT and settings.astro_ephemeris_enabled else [],
            "child_focuses": CHILD_FOCUS_LABELS if p.code == CHILD_PRODUCT else None,
            "child_samples": [
                {**sample, "trial_url": telegram_report_trial_url(bot, p.id, child_focus=sample["focus"])}
                for sample in child_sample_views()
            ] if p.code == CHILD_PRODUCT and settings.astro_ephemeris_enabled else [],
            "child_examples": child_observation_examples()
            if p.code == CHILD_PRODUCT and settings.astro_ephemeris_enabled else [],
            "child_example_trial_urls": {
                focus: telegram_report_trial_url(bot, p.id, child_focus=focus) for focus in CHILD_FOCUS_LABELS
            } if p.code == CHILD_PRODUCT and settings.astro_ephemeris_enabled else {},
            "has_partner_option": settings.astro_ephemeris_enabled and p.code == PAIR_PRODUCT,
            "has_trial": settings.astro_ephemeris_enabled and p.code in TRIAL_STEPS,
            "trial_url": telegram_report_trial_url(bot, p.id) if settings.astro_ephemeris_enabled and p.code in TRIAL_STEPS else None,
            "profile_requirement": birth_profile_requirement(p.code),
            "checkout_contents": checkout_contents_variants(p.code),
        } for p in items],
        "methodology": report_methodology(),
        "methodology_moon_comparison": f"view=sky&{moon_method_comparison_params()}",
        "methodology_example_sky": example.sky_query if example else None,
        "methodology_example_comparison": example.comparison_query if example else None,
        "ephemeris_enabled": settings.astro_ephemeris_enabled,
        "covers": COVER_THEMES,
        "terms": {
            "url": purchase_terms_url(bot.terms_url),
            "required": purchase_terms_required(bot.terms_url, live_payment=not settings.telegram_api_test_environment),
        },
    }


@router.get("/{bot_id:int}/sky", response_model=SkySnapshot)
def miniapp_sky(
    response: Response,
    _bot: Bot = Depends(get_miniapp_bot),
    on: str | None = Query(default=None, pattern=SKY_DATE_PATTERN),
    at: str | None = Query(default=None, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$"),
    city: str | None = Query(default=None, min_length=1, max_length=255),
    place_id: int | None = Query(default=None, ge=1, le=2_147_483_647),
    utc_offset_seconds: int | None = Query(default=None, gt=-86400, lt=86400),
) -> SkySnapshot | Response:
    """Считает снимок неба и события у горизонта для выбранного города."""
    response.headers["Cache-Control"] = "no-store"
    try:
        day = parse_sky_day(on) if on is not None else None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if at is not None and day is None:
        raise HTTPException(422, "Выбери дату для этого времени.")
    if utc_offset_seconds is not None and (at is None or city is None):
        raise HTTPException(422, "Выбери дату, местное время и город для смещения UTC.")
    clock = time.fromisoformat(at) if at is not None else time(12)
    moment = datetime.combine(day, clock, UTC) if day else datetime.now(UTC)
    if city is None:
        if place_id is not None:
            raise HTTPException(422, "Укажи название города.")
        return sky_snapshot(moment)
    local_moment = None
    try:
        place = select_birth_place(city, place_id)
        if day is not None and at is not None:
            zone = ZoneInfo(place.timezone)
            moment = resolve_birth_time(day, clock, zone, utc_offset_seconds)
            local_moment = moment.astimezone(zone)
        daylight = daylight_for_place(place, moment, day)
    except PlaceSelectionError as exc:
        message = str(exc)
        places = [{"id": choice.geonames_id, "label": choice.label} for choice in exc.choices]
        return JSONResponse({"message": message, "places": places}, status_code=422,
                            headers={"Cache-Control": "no-store"})
    except BirthTimeSelectionError as exc:
        if exc.field == "birth_date":
            message = "Этой местной даты в выбранном городе не было. Выбери соседнюю дату."
        elif exc.choices and utc_offset_seconds is not None:
            message = "Выбранное смещение UTC не подходит для этого времени и города. Выбери доступное смещение."
        elif exc.choices:
            message = "Из-за перевода часов уточни смещение для выбранного местного времени."
        else:
            message = "Такого местного времени не было из-за перевода часов. Выбери другое время."
        utc_offsets = [{"seconds": choice.seconds, "label": choice.label} for choice in exc.choices]
        return JSONResponse({"detail": message, "utc_offsets": utc_offsets}, status_code=422,
                            headers={"Cache-Control": "no-store"})
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(422, "Часовой пояс города не найден.") from exc
    return replace(
        sky_snapshot(moment, place=place), daylight=daylight, local_calculated_at=local_moment,
        place_id=place.geonames_id,
    )


@router.get("/{bot_id:int}/sky/moon")
def miniapp_moon_calendar(
    _bot: Bot = Depends(get_miniapp_bot),
    month: str = Query(pattern=MONTH_PATTERN),
    timezone: str = Query(default="UTC", min_length=1, max_length=64),
    format: Literal["json", "ics"] = "json",
) -> Response:
    """Отдаёт общедоступный лунный календарь или файл точных дат выбранного месяца."""
    try:
        day = parse_sky_day(f"{month}-01")
        zone = ZoneInfo(timezone)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise HTTPException(422, "Проверь месяц и часовой пояс.") from exc
    snapshot = lunar_month(day.year, day.month, zone)
    headers = {"Cache-Control": "no-store"}
    if format == "ics":
        events = (
            CalendarEvent(f"moon:{event.name}:{event.at.date()}", event.at, event.name,
                          "Основная фаза Луны. Расчёт Astronomy Engine.")
            for event in snapshot.events
        )
        return public_calendar_attachment(render_calendar(events, label="Moon Phases", created_at=datetime.now(UTC)),
                                          filename=f"astro-ai-moon-{month}.ics")
    return JSONResponse(jsonable_encoder({
        "month": month,
        "timezone": zone.key,
        "days": snapshot.days,
        "events": [{"name": event.name, "icon": event.icon, "at": event.at.astimezone(zone)}
                   for event in snapshot.events],
        "sign_changes": [{"sign": event.sign, "at": event.at.astimezone(zone)}
                         for event in snapshot.sign_changes],
    }), headers=headers)


@router.get("/{bot_id:int}/sky/stations", response_model=StationCalendar)
def miniapp_planet_stations(
    response: Response,
    _bot: Bot = Depends(get_miniapp_bot),
    after: AwareDatetime | None = None,
    format: Literal["json", "ics"] = "json",
) -> StationCalendar | Response:
    """Показывает развороты и переходы от момента, выбранного на вкладке «Небо»."""
    now = datetime.now(UTC)
    try:
        calendar = station_calendar(after or now)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(422, "Выбери момент с часовым поясом в диапазоне 1900–2100 годов.") from exc
    response.headers["Cache-Control"] = "no-store"
    if format == "ics":
        return public_calendar_attachment(
            planet_stations_ical(calendar, created_at=now), filename="astro-ai-planet-stations.ics",
        )
    return calendar


@router.get("/{bot_id:int}/sky/year", response_model=SkyYear)
def miniapp_sky_year(
    response: Response,
    _bot: Bot = Depends(get_miniapp_bot),
    year: int = Query(ge=SKY_YEAR_MIN, le=SKY_YEAR_MAX),
    format: Literal["json", "ics"] = "json",
    city: str | None = Query(default=None, min_length=1, max_length=255),
    place_id: int | None = Query(default=None, gt=0),
) -> SkyYear | Response:
    """Показывает глобальные события и по городу рассчитывает местные солнечные затмения."""
    calendar = sky_year(year)
    response.headers["Cache-Control"] = "no-store"
    if format == "ics":
        return public_calendar_attachment(sky_year_ical(calendar, created_at=datetime.now(UTC)),
                                          filename=f"astro-ai-sky-{year}.ics")
    if city is None:
        if place_id is not None:
            raise HTTPException(422, "Укажи название города.")
        return calendar
    try:
        local = local_solar_calendar(year, select_birth_place(city, place_id))
    except PlaceSelectionError as exc:
        return JSONResponse(
            {"message": str(exc), "places": [{"id": item.geonames_id, "label": item.label} for item in exc.choices]},
            status_code=422, headers={"Cache-Control": "no-store"},
        )
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(422, "Часовой пояс города не найден.") from exc
    return replace(calendar, local_solar=local)
