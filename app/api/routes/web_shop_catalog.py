"""Каталог, создание заказа и сохранение проб в браузере."""

import asyncio
import re
from datetime import UTC, date, datetime
from secrets import token_hex, token_urlsafe

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.api.routes.web_shop_base import (
    PRIVATE_HEADERS,
    WebOrderForm,
    _browser_trial,
    _comparison_pair,
    _order_path,
    _render,
    _require_form,
    _shop_practice_queue,
    _shop_product,
    _token,
    shop_bot,
)
from app.api.trial_worksheet import trial_pdf_response
from app.config import settings
from app.database import get_session
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot
from app.models.order import Order
from app.models.saved_report_trial import SavedReportTrial
from app.repositories.products import ProductRepository
from app.services.astro.local_birth_time import BirthTimeSelectionError
from app.services.astro.locations import PlaceSelectionError
from app.services.astro.solar_options import SOLAR_PRODUCTS, SolarSelection, compare_solar_locations
from app.services.bot_flow import BirthProfileInput, birth_profile_fields
from app.services.payments.web_checkout import (
    WebPlaceSelection,
    available_web_methods,
    create_web_order,
    web_customer,
)
from app.services.reports.aspect_notes import pending_aspect_reviews
from app.services.reports.calendar_export import (
    ASPECT_REVIEWS_FILENAME,
    NO_ASPECT_REVIEWS,
    NO_TRIAL_REVIEWS,
    TRIAL_REVIEW_FILENAME,
    TRIAL_REVIEWS_FILENAME,
    aspect_reviews_ical,
    private_calendar_attachment,
    render_calendar,
    trial_review_calendar_event,
    trial_reviews_ical,
)
from app.services.reports.catalog import PAIR_PRODUCT, REPORT_EDITIONS
from app.services.reports.child_observations import CHILD_PRODUCT
from app.services.reports.finance_focus import FINANCE_PRODUCT
from app.services.reports.finance_trial import CONTINUE_FINANCE_TRIAL, saved_finance_exercise
from app.services.reports.practice_links import ASPECT_KEY_PATTERN
from app.services.reports.practice_queue import trial_reviews_in_queue
from app.services.reports.saved_trials import (
    SAVED_TRIAL_NOTE_LIMIT,
    pending_trial_reviews,
    update_saved_trial_review,
)
from app.services.reports.trial import TRIAL_STEPS, build_report_trial
from app.services.reports.trial_focus import TRIAL_FOCUS_OPTIONS
from app.services.reports.trial_pdf import (
    INVALID_WEB_TRIAL,
    TRIAL_WORKSHEET_TOKEN_LIMIT,
    issue_web_trial_worksheet_token,
    verify_web_trial_worksheet_token,
)
from app.services.reports.web_trials import (
    find_web_trial,
    save_web_trial,
    trial_resume_fields,
    web_trial_form,
    web_trial_key,
    web_trial_page,
    write_web_trial_note,
)
from app.utils.dates import (
    BIRTH_TIME_REQUIRED,
    BirthInputError,
    parse_birth_date,
    parse_birth_time,
    parse_birth_time_with_offset,
    split_birth_form_fields,
)

router = APIRouter()


@router.get("/{bot_id:int}")
async def shop_catalog(request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session)):
    """Отдаёт независимую витрину и предыдущие заказы покупателя."""
    token = _token(request) or token_urlsafe(32)
    products = await ProductRepository(session).list_for_bot(bot.id, include_free=False)
    products = [p for p in products if p.code in REPORT_EDITIONS and p.currency == "RUB" and p.price > 0]
    left, right = request.query_params.get("compare_left"), request.query_params.get("compare_right")
    customer = await web_customer(session, bot.id, token)
    orders = []
    if customer is not None:
        orders = (await session.scalars(
            select(Order).where(Order.bot_id == bot.id, Order.user_id == customer.id, Order.web_payment_method.is_not(None))
            .options(joinedload(Order.product)).order_by(Order.id.desc()).limit(30)
        )).all()
    trials, more_trials = await web_trial_page(session, customer, None, size=3)
    return _render(
        request, "catalog.html", bot, token, products=products, orders=orders, editions=REPORT_EDITIONS,
        comparison=_comparison_pair(products, left, right), comparison_open=left is not None or right is not None,
        practice_queue=await _shop_practice_queue(session, orders, bot_id=bot.id, user_id=customer.id) if customer else [],
        trials=trials, more_trials=more_trials, checkout_available=bool(await available_web_methods(session, bot.id)),
    )


@router.get("/{bot_id:int}/aspect-reviews.ics")
async def shop_aspect_reviews_calendar(
    request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
    order_id: int | None = Query(None, ge=1, le=2_147_483_647),
    aspect: str | None = Query(None, pattern=f"^{ASPECT_KEY_PATTERN}$"),
):
    """Выдаёт назначенные сверки только браузеру, в котором оформлены покупки."""
    if aspect and order_id is None:
        raise HTTPException(422, "Укажи заказ для этого аспекта.", headers=PRIVATE_HEADERS)
    token = _token(request)
    customer = await web_customer(session, bot.id, token) if token else None
    reviews = await pending_aspect_reviews(session, bot_id=bot.id, user_id=customer.id,
                                           order_id=order_id, aspect_key=aspect, web=True) if customer else []
    content = aspect_reviews_ical(bot, reviews, created_at=datetime.now(UTC))
    if content is None:
        raise HTTPException(404, NO_ASPECT_REVIEWS, headers=PRIVATE_HEADERS)
    return private_calendar_attachment(content, filename=ASPECT_REVIEWS_FILENAME)


@router.get("/{bot_id:int}/products/{product_id:int}")
async def shop_product(
    product_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
    from_trial: int | None = Query(None, gt=0, le=2_147_483_647),
):
    """Показывает состав отчёта, анкету и доступные способы оплаты."""
    product = await _shop_product(session, bot, product_id)
    fields = {"request_key": token_urlsafe(16)}
    continuation = None
    if from_trial is not None:
        _, record = await _browser_trial(request, session, bot, from_trial)
        if record.product_id != product.id:
            raise HTTPException(404, INVALID_WEB_TRIAL, headers=PRIVATE_HEADERS)
        fields.update(record.snapshot["web_fields"], from_trial=str(from_trial))
        if settings.astro_ephemeris_enabled and product.code == FINANCE_PRODUCT:
            continuation = saved_finance_exercise(record)
            if continuation:
                fields["finance_focus"] = CONTINUE_FINANCE_TRIAL
    return _render(
        request, "product.html", bot, _token(request) or token_urlsafe(32), product=product,
        edition=REPORT_EDITIONS[product.code], methods=await available_web_methods(session, bot.id),
        solar=settings.astro_ephemeris_enabled and product.code in SOLAR_PRODUCTS,
        show_partner=settings.astro_ephemeris_enabled and product.code == PAIR_PRODUCT,
        show_trial=settings.astro_ephemeris_enabled and product.code in TRIAL_STEPS,
        fields=fields, choices=(), finance_continuation=continuation,
    )


async def _preview_birth_profile(birth: BirthProfileInput, *, prefix: str = "") -> BirthProfile:
    """Приводит анкету к расчётным полям без записи и указывает, что исправить в форме."""
    try:
        return BirthProfile(**await birth_profile_fields(birth))
    except PlaceSelectionError as exc:
        raise WebPlaceSelection(exc, f"{prefix}geonames_id") from exc
    except BirthTimeSelectionError as exc:
        raise BirthTimeSelectionError(str(exc), choices=exc.choices, field=f"{prefix}{exc.field}") from exc
    except BirthInputError as exc:
        raise BirthInputError(str(exc), field=f"{prefix}{exc.field}", suggestions=exc.suggestions) from exc


def _apply_birth_field_choice(fields: dict[str, str], value: str, *, partner_enabled: bool) -> str:
    """Применяет уточнение к форме, оставляя пользователю решение о покупке."""
    key, _, selected = value.partition(":")
    prefix = "partner_" if key.startswith("partner_") else ""
    parsers = {"birth_date": parse_birth_date, "birth_time": parse_birth_time}
    parser = parsers.get(key.removeprefix(prefix))
    if parser is not None and (not prefix or partner_enabled):
        try:
            parser(fields.get(key, ""))
        except BirthInputError as exc:
            if selected in exc.suggestions:
                fields[key] = selected
                fields.pop(prefix + "birth_utc_offset_seconds", None)
                return f"Выбрано · {selected}"
    raise ValueError("Уточнение устарело. Проверь значение в поле анкеты.")


def _split_web_birth_fields(form: WebOrderForm, fields: dict[str, str], prefix: str = "") -> None:
    """Сохраняет распознанные данные нужной анкеты перед показом уточнений."""
    date_key, time_key, city_key = prefix + "birth_date", prefix + "birth_time", prefix + "birth_city"
    day, clock, city = getattr(form, date_key), getattr(form, time_key) or "", getattr(form, city_key) or ""
    if not day:
        return
    try:
        day, clock, city = split_birth_form_fields(day, clock, city)
    except BirthInputError as exc:
        raise BirthInputError(str(exc), field=f"{prefix}{exc.field}") from exc
    fields[date_key], fields[time_key], fields[city_key] = day, clock, city
    if not clock.strip():
        raise BirthInputError(BIRTH_TIME_REQUIRED, field=time_key)
    if len(city.strip()) < 2:
        raise BirthInputError("Укажи место рождения, например «Новосибирск».", field=city_key)
    setattr(form, date_key, day)
    setattr(form, time_key, clock)
    setattr(form, city_key, city)


@router.post("/{bot_id:int}/products/{product_id:int}")
async def shop_create_order(
    product_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Проверяет анкету и фиксирует сумму, способ оплаты и режим заказа."""
    raw = await request.form(max_files=0, max_fields=25)
    token = _require_form(request, bot, str(raw.get("csrf", "")))
    product = await _shop_product(session, bot, product_id)
    methods = await available_web_methods(session, bot.id)
    solar_enabled = settings.astro_ephemeris_enabled and product.code in SOLAR_PRODUCTS
    partner_enabled = settings.astro_ephemeris_enabled and product.code == PAIR_PRODUCT
    trial_enabled = settings.astro_ephemeris_enabled and product.code in TRIAL_STEPS
    fields = {key: value for key, value in raw.items() if key in WebOrderForm.model_fields and isinstance(value, str)}
    options = {"product": product, "edition": REPORT_EDITIONS[product.code], "methods": methods,
               "solar": solar_enabled, "show_partner": partner_enabled, "show_trial": trial_enabled,
               "fields": fields, "choices": ()}
    try:
        sample_actions = [key for key in ("sample_finance_focus", "sample_child_focus") if key in raw]
        if sample_actions:
            field, labels = TRIAL_FOCUS_OPTIONS.get(product.code, ("", {}))
            task = raw.get(sample_actions[0])
            if not trial_enabled or sample_actions != [f"sample_{field}"] or task not in labels:
                raise ValueError("Выбери задачу из примеров этой программы.")
            fields[field] = task
            caption = "Ситуация" if product.code == CHILD_PRODUCT else "Задача"
            return _render(request, "product.html", bot, token, **options,
                           sample_selection_label=f"{caption} из примера · {labels[task]}")
        if time_field := raw.get("set_unknown_birth_time"):
            available_fields = {"birth_time", "partner_birth_time"} if partner_enabled else {"birth_time"}
            if not settings.astro_ephemeris_enabled or solar_enabled or time_field not in available_fields:
                raise ValueError("Для этой анкеты нужно указать точное время рождения.")
            prefix = time_field.removesuffix("birth_time")
            date_field, city_field = prefix + "birth_date", prefix + "birth_city"
            try:
                day, clock, city = split_birth_form_fields(
                    fields.get(date_field, ""), fields.get(time_field, ""), fields.get(city_field, ""),
                    use_unknown_time=True,
                )
            except BirthInputError as exc:
                raise BirthInputError(str(exc), field=f"{prefix}{exc.field}") from exc
            fields[date_field], fields[time_field], fields[city_field] = day, clock, city
            fields.pop(prefix + "birth_utc_offset_seconds", None)
            return _render(request, "product.html", bot, token, **options, birth_selection="Время рождения неизвестно.")
        if choice := raw.get("apply_birth_choice"):
            confirm = _apply_birth_field_choice(fields, str(choice), partner_enabled=partner_enabled)
            return _render(request, "product.html", bot, token, **options, birth_selection=confirm)
        form = WebOrderForm.model_validate({key: value for key, value in fields.items() if value})
        continuation_record = None
        if trial_enabled and product.code == FINANCE_PRODUCT and form.from_trial is not None:
            customer = await web_customer(session, bot.id, token)
            record = await find_web_trial(session, customer, form.from_trial) if customer else None
            if record is not None and record.product_id == product.id and (continuation := saved_finance_exercise(record)):
                continuation_record = record
                options["finance_continuation"] = continuation
        continue_trial = form.finance_focus == CONTINUE_FINANCE_TRIAL
        _split_web_birth_fields(form, fields)
        if partner_enabled:
            _split_web_birth_fields(form, fields, "partner_")
        birth = BirthProfileInput(
            form.name, form.birth_date, form.birth_time, form.birth_city, geonames_id=form.geonames_id,
            birth_utc_offset_seconds=form.birth_utc_offset_seconds,
        )
        solar = SolarSelection(form.solar_year, form.solar_city, form.solar_geonames_id) if solar_enabled else None
        if raw.get("preview_solar") == "1":
            if solar is None:
                raise ValueError("Сравнение городов доступно для соляра и VIP.")
            profile = await _preview_birth_profile(birth)
            try:
                preview = await asyncio.to_thread(compare_solar_locations, profile, solar)
            except PlaceSelectionError as exc:
                raise WebPlaceSelection(exc, "solar_geonames_id") from exc
            fields["solar_year"] = str(preview["year"])
            return _render(request, "product.html", bot, token, **options, solar_preview=preview)
        partner = None
        partner_fields = (form.partner_name, form.partner_birth_date, form.partner_birth_time, form.partner_birth_city)
        if any(values is not None for values in (*partner_fields, form.partner_geonames_id, form.partner_birth_utc_offset_seconds)):
            if not partner_enabled:
                raise ValueError("Сравнение двух анкет доступно в отчёте «Отношения».")
            if not all(partner_fields):
                raise ValueError("Заполни имя, дату, время и место рождения второй анкеты. Если время неизвестно, укажи «не знаю».")
            partner = BirthProfileInput(
                *partner_fields, geonames_id=form.partner_geonames_id,
                birth_utc_offset_seconds=form.partner_birth_utc_offset_seconds,
            )
        save_trial = raw.get("save_trial") == "1"
        if continue_trial and (raw.get("preview_trial") == "1" or save_trial):
            if continuation_record is None:
                raise ValueError("Открой сохранённую пробу в этом браузере, чтобы её продолжить.")
            if save_trial:
                raise ValueError("Эта проба уже сохранена. Открой её, чтобы изменить запись.")
            original = continuation_record.snapshot["web_fields"]
            birth_fields = ("name", "birth_date", "birth_time", "birth_city", "geonames_id", "birth_utc_offset_seconds")
            if any(fields.get(key, "") != original.get(key, "") for key in birth_fields):
                raise ValueError("Чтобы продолжить эту пробу, открой её и выбери исходную анкету.")
            return _render(
                request, "product.html", bot, token, **options,
                report_trial=continuation_record.snapshot["trial"], saved_preview_id=continuation_record.id,
            )
        if raw.get("preview_trial") == "1" or save_trial:
            if not trial_enabled:
                raise ValueError("Персональная проба пока недоступна.")
            profile = await _preview_birth_profile(birth)
            second = await _preview_birth_profile(partner, prefix="partner_") if partner else None
            if save_trial:
                worksheet_token = str(raw.get("trial_save_token", ""))
                if not 1 <= len(worksheet_token) <= TRIAL_WORKSHEET_TOKEN_LIMIT:
                    raise ValueError(INVALID_WEB_TRIAL)
                snapshot = verify_web_trial_worksheet_token(
                    worksheet_token, bot_id=bot.id, product_id=product.id, browser_token=token,
                )
                resume = trial_resume_fields(fields)
                if snapshot.get("form_key") != web_trial_key(resume):
                    raise ValueError("Данные изменились. Открой пробу для новой анкеты и сохрани её.")
                customer = await web_customer(session, bot.id, token, create=True)
                record = await save_web_trial(session, customer, product, snapshot, resume, profile, second)
                await session.commit()
                return RedirectResponse(f"/shop/{bot.id}/trials/{record.id}", status_code=303, headers=PRIVATE_HEADERS)
            try:
                trial = await asyncio.to_thread(
                    build_report_trial, product.code, profile, partner=second,
                    finance_focus=form.finance_focus, child_focus=form.child_focus, solar_selection=solar,
                )
            except PlaceSelectionError as exc:
                raise WebPlaceSelection(exc, "solar_geonames_id") from exc
            if trial.solar_year is not None:
                fields["solar_year"] = str(trial.solar_year)
            worksheet_token = issue_web_trial_worksheet_token(
                trial, bot_id=bot.id, product_id=product.id, browser_token=token, title=product.title,
                paired=second is not None, form_key=web_trial_key(trial_resume_fields(fields)),
            )
            return _render(request, "product.html", bot, token, **options, report_trial=trial,
                           trial_worksheet_token=worksheet_token)
        method = methods.get(form.method)
        if method is None:
            raise ValueError("Выбери доступный способ оплаты.")
        async with session.begin_nested():
            customer = await web_customer(session, bot.id, token, create=True)
            order = await create_web_order(
                session, customer=customer, product=product, request_key=form.request_key, method=method,
                birth=birth, solar=solar,
                cover_theme=form.cover_theme,
                finance_focus=None if continue_trial else form.finance_focus,
                child_focus=form.child_focus,
                partner_birth=partner,
                terms_accepted_url=form.terms_accepted_url,
                trial_id=form.from_trial,
                continue_finance_trial=continue_trial,
            )
    except WebPlaceSelection as exc:
        return _render(request, "product.html", bot, token, status=409, **{
            **options, "choices": exc.choices, "choice_field": exc.field, "error": str(exc),
        })
    except BirthTimeSelectionError as exc:
        offset_field = "partner_birth_utc_offset_seconds" if exc.field.startswith("partner_") else "birth_utc_offset_seconds"
        fields.pop(offset_field, None)
        if exc.choices:
            local_clock, typed_offset = parse_birth_time_with_offset(fields[exc.field])
            if typed_offset is not None:
                fields[exc.field] = local_clock.strftime("%H:%M")
        return _render(
            request, "product.html", bot, token, status=409 if exc.choices else 422, **options,
            error=str(exc), birth_field=exc.field, time_choices=exc.choices,
        )
    except BirthInputError as exc:
        if exc.field in ("birth_time", "partner_birth_time"):
            fields.pop(exc.field.removesuffix("time") + "utc_offset_seconds", None)
        return _render(
            request, "product.html", bot, token, status=422, **options, error=str(exc),
            birth_field=exc.field, birth_suggestions=exc.suggestions,
        )
    except ValueError as exc:
        message = "Проверь поля анкеты и условия заказа." if isinstance(exc, ValidationError) else str(exc)
        return _render(request, "product.html", bot, token, status=422, **options, error=message)
    await session.commit()
    return RedirectResponse(_order_path(order), status_code=303, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/products/{product_id:int}/trial-worksheet.pdf")
async def shop_trial_worksheet(
    product_id: int, request: Request, csrf: str = Form(""),
    worksheet_token: str = Form(min_length=1, max_length=TRIAL_WORKSHEET_TOKEN_LIMIT),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Скачивает показанный рабочий лист в браузере владельца пробы."""
    browser_token = _require_form(request, bot, csrf)
    product = await _shop_product(session, bot, product_id)
    if not settings.astro_ephemeris_enabled or product.code not in TRIAL_STEPS:
        raise HTTPException(404, INVALID_WEB_TRIAL, headers=PRIVATE_HEADERS)
    try:
        snapshot = verify_web_trial_worksheet_token(
            worksheet_token, bot_id=bot.id, product_id=product.id, browser_token=browser_token,
        )
    except ValueError as exc:
        raise HTTPException(404, INVALID_WEB_TRIAL, headers=PRIVATE_HEADERS) from exc
    return await trial_pdf_response(request, session, snapshot, private_headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/trials")
async def shop_trials(
    request: Request, before: int | None = Query(None, gt=0, le=2_147_483_647),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Показывает историю бесплатных проб текущего браузера."""
    token = _token(request)
    customer = await web_customer(session, bot.id, token) if token else None
    trials, more_trials = await web_trial_page(session, customer, before)
    reviews = await pending_trial_reviews(session, bot_id=bot.id, user_id=customer.id, web=True) if (
        customer and before is None
    ) else []
    return _render(
        request, "trials.html", bot, token or token_urlsafe(32), trials=trials, more_trials=more_trials,
        trial_reviews=trial_reviews_in_queue(reviews),
    )


@router.get("/{bot_id:int}/trials/calendar.ics")
async def shop_trial_calendar(
    request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Отдаёт приватный файл назначенных дат открытых проб покупателя."""
    token = _token(request)
    customer = await web_customer(session, bot.id, token) if token else None
    reviews = await pending_trial_reviews(
        session, bot_id=bot.id, user_id=customer.id, web=True, calendar_details=True,
    ) if customer else []
    content = trial_reviews_ical(bot, reviews, created_at=datetime.now(UTC), web=True)
    if content is None:
        raise HTTPException(404, NO_TRIAL_REVIEWS, headers=PRIVATE_HEADERS)
    return private_calendar_attachment(content, filename=TRIAL_REVIEWS_FILENAME)


async def _render_browser_trial(
    request: Request, session: AsyncSession, bot: Bot, token: str, record: SavedReportTrial, **options,
):
    """Возвращает запись и ссылку на покупку, если программа доступна."""
    product = None
    if record.product_id:
        try:
            product = await _shop_product(session, bot, record.product_id)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
    return _render(
        request, "trial.html", bot, token, record=record, product=product,
        note_form=web_trial_form(record.snapshot["trial"], record.text, draft=options.get("draft")),
        note_limit=SAVED_TRIAL_NOTE_LIMIT, **options,
    )


async def _trial_return_navigation(
    session: AsyncSession, bot: Bot, record: SavedReportTrial, order_id: int | None, week: int | None,
) -> dict | None:
    """Разрешает возврат к оплаченной неделе только владельцу исходной пробы."""
    if order_id is None or week is None:
        return None
    order = await session.scalar(select(Order.id).where(
        Order.id == order_id, Order.bot_id == bot.id, Order.user_id == record.user_id,
        Order.product_id == record.product_id, Order.birth_profile_id == record.profile_id,
        Order.partner_profile_id.is_not_distinct_from(record.partner_id),
        Order.web_payment_method.is_not(None), Order.status == "completed", Order.paid_at >= record.created_at,
        func.coalesce(Order.source_trial_id, Order.finance_trial["trial_id"].as_integer()) == record.id,
    ))
    if order is None:
        return None
    return {
        "url": f"/shop/{bot.id}/orders/{order}/practice?write_week={week}#result-{week}",
        "query": f"return_order={order}&return_week={week}",
        "week": week,
    }


@router.get("/{bot_id:int}/trials/{trial_id:int}")
async def shop_trial(
    trial_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
    return_order: int | None = Query(None, gt=0, le=2_147_483_647),
    return_week: int | None = Query(None, ge=1, le=4),
):
    """Открывает сохранённую карточку и заметки автора."""
    token, record = await _browser_trial(request, session, bot, trial_id)
    visit = await _trial_return_navigation(session, bot, record, return_order, return_week)
    return await _render_browser_trial(request, session, bot, token, record, return_visit=visit)


@router.post("/{bot_id:int}/trials/{trial_id:int}")
async def shop_update_trial(
    trial_id: int, request: Request, csrf: str = Form(""), revision: str = Form(pattern=r"^[0-9a-f]{32}$"),
    text: str = Form("", max_length=SAVED_TRIAL_NOTE_LIMIT), review_date: str = Form("", max_length=10),
    review_text: str = Form("", max_length=SAVED_TRIAL_NOTE_LIMIT), delete: bool = Form(False),
    worksheet_values: list[str] | None = Form(None),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
    return_order: int | None = Query(None, gt=0, le=2_147_483_647),
    return_week: int | None = Query(None, ge=1, le=4),
):
    """Сохраняет наблюдение и сверку с проверкой версии исходной записи."""
    _require_form(request, bot, csrf)
    token, record = await _browser_trial(request, session, bot, trial_id, write=True)
    visit = await _trial_return_navigation(session, bot, record, return_order, return_week)
    draft = {"text": text, "review_date": review_date, "review_text": review_text, "worksheet_values": worksheet_values}
    if revision != record.revision:
        return await _render_browser_trial(
            request, session, bot, token, record, status=409, draft=None if delete else draft, return_visit=visit,
            error="Проба уже изменилась в другом окне. Сверь запись перед следующим действием.",
        )
    if delete:
        await session.delete(record)
        await session.commit()
        return RedirectResponse(visit["url"] if visit else f"/shop/{bot.id}/trials", status_code=303, headers=PRIVATE_HEADERS)
    try:
        if review_date and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", review_date):
            raise ValueError("Укажи действительную дату сверки.")
        try:
            day = date.fromisoformat(review_date) if review_date else None
        except ValueError as exc:
            raise ValueError("Укажи действительную дату сверки.") from exc
        if "\0" in text or "\0" in review_text:
            raise ValueError("Убери непечатаемый символ из записи.")
        note = write_web_trial_note(record.snapshot["trial"], text, worksheet_values)
        if len(note) > SAVED_TRIAL_NOTE_LIMIT:
            raise ValueError("Сократи запись до 600 символов.")
    except ValueError as exc:
        return await _render_browser_trial(
            request, session, bot, token, record, status=422, draft=draft, error=str(exc), return_visit=visit,
        )
    if (note, day, review_text.strip() or None) != (record.text, record.review_on, record.review_text):
        update_saved_trial_review(record, day, review_text.strip() or None)
        record.text = note
        record.revision = token_hex(16)
        await session.commit()
    destination = f"/shop/{bot.id}/trials/{record.id}?saved=1"
    if visit:
        destination += f'&{visit["query"]}#trial-notes'
    return RedirectResponse(destination, status_code=303, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/trials/{trial_id:int}/review.ics")
async def shop_single_trial_calendar(
    trial_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Выгружает одну незавершённую сверку в браузере, сохранившем пробу."""
    _, record = await _browser_trial(request, session, bot, trial_id)
    if record.review_on is None or record.review_text:
        raise HTTPException(404, NO_TRIAL_REVIEWS, headers=PRIVATE_HEADERS)
    event = trial_review_calendar_event(
        bot, record.id, record.review_on, web=True, sequence=record.review_calendar_sequence,
        updated_at=record.review_calendar_updated_at or record.created_at,
    )
    content = render_calendar([event], label="Trial Review", created_at=datetime.now(UTC))
    return private_calendar_attachment(content, filename=TRIAL_REVIEW_FILENAME)


@router.get("/{bot_id:int}/trials/{trial_id:int}/worksheet.pdf")
async def shop_saved_trial_pdf(
    trial_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Печатает исходный рабочий лист сохранённой пробы."""
    _, record = await _browser_trial(request, session, bot, trial_id)
    worksheet = {key: record.snapshot[key] for key in ("title", "trial", "paired")}
    return await trial_pdf_response(request, session, worksheet, private_headers=PRIVATE_HEADERS)
