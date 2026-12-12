"""Анкета, оформление покупки и скачивание PDF."""

from aiogram import Bot as TelegramBot
from aiogram.exceptions import TelegramAPIError
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.miniapp_base import (
    account_profile,
    current_user,
    get_miniapp_bot,
    get_telegram_user,
)
from app.api.routes.miniapp_forms import BirthForm, CheckoutForm
from app.database import get_session
from app.models.bot import Bot
from app.models.user import User
from app.repositories.products import ProductRepository
from app.repositories.reports import ReportRepository
from app.services.astro.local_birth_time import BirthTimeSelectionError
from app.services.astro.locations import PlaceSelectionError
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.checkout_terms import PurchaseTermsError
from app.services.payments.stars_checkout import prepare_stars_invoice
from app.services.reports.chart_figure import has_natal_chart
from app.services.reports.order_history import existing_report_pdf
from app.services.telegram.api_session import telegram_session_options
from app.utils.dates import (
    BIRTH_TIME_REQUIRED,
    BirthInputError,
    TimeParseError,
    parse_birth_time_with_offset,
    split_birth_form_fields,
)

router = APIRouter()


@router.post("/{bot_id:int}/profile")
async def miniapp_profile(
    form: BirthForm, bot: Bot = Depends(get_miniapp_bot), identity: TelegramUserData = Depends(get_telegram_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет анкету через общую логику бота."""
    flow = BotFlowService(session)
    correction = {}
    try:
        day, clock, city = split_birth_form_fields(
            form.birth_date, form.birth_time, form.birth_city, use_unknown_time=form.use_unknown_time,
        )
        if (day, clock, city) != (form.birth_date, form.birth_time, form.birth_city):
            correction["birth_values"] = {"birth_date": day, "birth_time": clock}
            if city != form.birth_city:
                correction["birth_values"]["birth_city"] = city
        if not clock.strip():
            raise TimeParseError(BIRTH_TIME_REQUIRED)
        if len(city.strip()) < 2:
            raise BirthInputError("Укажи место рождения, например «Новосибирск».", field="birth_city")
        user = await flow.upsert_user(bot.id, identity=identity)
        result = await flow.create_birth_profile_and_mini_report(
            bot_id=bot.id, user=user, payload=BirthProfileInput(**{
                **form.model_dump(exclude={"use_unknown_time"}), "birth_date": day, "birth_time": clock, "birth_city": city,
            }),
        )
    except PlaceSelectionError as exc:
        return JSONResponse({"message": str(exc), "birth_field": "birth_city", "places": [
            {"id": place.geonames_id, "label": place.label} for place in exc.choices
        ], **correction}, status_code=409, headers={"Cache-Control": "no-store"})
    except BirthTimeSelectionError as exc:
        if exc.choices:
            local_clock, typed_offset = parse_birth_time_with_offset(clock)
            if typed_offset is not None:
                correction.setdefault("birth_values", {})["birth_time"] = local_clock.strftime("%H:%M")
        return JSONResponse({
            "message": str(exc), "birth_field": exc.field,
            "birth_time_options": [{"seconds": choice.seconds, "label": choice.label} for choice in exc.choices],
            **correction,
        }, status_code=409 if exc.choices else 422, headers={"Cache-Control": "no-store"})
    except BirthInputError as exc:
        return JSONResponse(
            {"detail": str(exc), "birth_field": exc.field, "birth_suggestions": exc.suggestions, **correction},
            status_code=422, headers={"Cache-Control": "no-store"},
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    await session.commit()
    return JSONResponse(
        {"mini_report": result.report.content_text, "mini_report_id": result.report.id,
         "has_mini_chart": has_natal_chart(result.report.chart_data),
         "profile": account_profile(result.profile, has_mini_report=bool(result.report.content_text))},
        headers={"Cache-Control": "no-store"},
    )


@router.post("/{bot_id:int}/checkout/{product_id}")
async def miniapp_checkout(
    product_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session), form: CheckoutForm | None = None,
):
    """Подготавливает ссылку на счёт через Telegram и серверный каталог."""
    if user is None:
        raise HTTPException(409, "Сначала заполни анкету.")
    product = await ProductRepository(session).get(product_id)
    if product is None or product.bot_id not in (None, bot.id):
        raise HTTPException(404, "Отчёт недоступен.")
    try:
        selection = form.solar_selection() if form else None
        _, payment = await prepare_stars_invoice(
            session, user=user, product=product, birth_profile_id=form.birth_profile_id if form else None,
            solar_selection=selection,
            cover_theme=form.cover_theme if form else None,
            finance_focus=form.finance_focus if form else None,
            child_focus=form.child_focus if form else None,
            partner_profile_id=form.partner_profile_id if form else None,
            terms_accepted_url=form.terms_accepted_url if form else None,
            **({"finance_trial_id": form.finance_trial_id} if form and form.finance_trial_id else {}),
            **({"source_trial_id": form.source_trial_id} if form and form.source_trial_id else {}),
        )
    except PurchaseTermsError as exc:
        return JSONResponse(
            {"message": str(exc), "terms_url": exc.url}, status_code=409, headers={"Cache-Control": "no-store"},
        )
    except PlaceSelectionError as exc:
        return JSONResponse({"message": str(exc), "places": [
            {"id": place.geonames_id, "label": place.label} for place in exc.choices
        ]}, status_code=409, headers={"Cache-Control": "no-store"})
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    await session.commit()
    try:
        token = TokenCrypto().decrypt(bot.telegram_token_encrypted or "")
        async with TelegramBot(token, **telegram_session_options()) as telegram:
            url = await telegram.create_invoice_link(**payment.raw_payload["invoice"])
    except TelegramAPIError as exc:
        raise HTTPException(502, "Telegram не открыл счёт. Попробуй ещё раз.") from exc
    return {"invoice_url": url}


@router.get("/{bot_id:int}/reports/{report_id}")
async def miniapp_download(
    report_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Отдаёт готовый PDF только его владельцу из хранилища отчётов."""
    report = await ReportRepository(session).get_for_user(report_id=report_id, bot_id=bot.id, user_id=user.id) if user else None
    path = existing_report_pdf(report.pdf_file_path) if report and report.status == "ready" else None
    if path is None:
        raise HTTPException(404, "PDF пока недоступен.")
    return FileResponse(path, media_type="application/pdf", filename=f"astro-report-{report.id}.pdf",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
