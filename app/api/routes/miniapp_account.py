"""Личный кабинет, история заказов и восстановление оплаченных отчётов."""

from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from app.api.routes.miniapp_base import (
    PRIVATE_HEADERS,
    account_profile,
    account_report,
    current_user,
    get_miniapp_bot,
    logger,
)
from app.config import settings
from app.database import get_session
from app.models.bot import Bot
from app.models.report import Report
from app.models.report_practice import ReportPracticeProgress
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.reports import ReportRepository
from app.services.payments.stars_checkout import resumable_telegram_payments
from app.services.reports.aspect_notes import pending_aspect_reviews
from app.services.reports.calendar_export import (
    ASPECT_REVIEWS_FILENAME,
    NO_ASPECT_REVIEWS,
    aspect_reviews_ical,
    private_calendar_attachment,
)
from app.services.reports.house_notes import pending_house_reviews
from app.services.reports.month_journal import report_month_reviews
from app.services.reports.order_history import buyer_orders, can_restore_pdf, existing_report_pdf
from app.services.reports.order_report_service import OrderReportService, ReportGenerationError
from app.services.reports.practice_links import ASPECT_KEY_PATTERN, telegram_order_resume_url
from app.services.reports.saved_trials import pending_trial_reviews
from app.services.reports.solar_goal_measurements import next_solar_measurements
from app.services.reports.solar_journal import next_solar_reviews
from app.services.reports.solar_review import get_solar_months
from app.services.telegram_delivery import TelegramDeliveryService

router = APIRouter()


async def account_report_cards(session: AsyncSession, reports: list[Report]) -> list[dict]:
    """Собирает действия и ближайшие сверки для одной страницы личной библиотеки."""
    if not reports:
        return []
    rows = await session.scalars(
        select(ReportPracticeProgress).where(ReportPracticeProgress.report_id.in_(report.id for report in reports))
        .options(load_only(
            ReportPracticeProgress.plan_key, ReportPracticeProgress.starts_on,
            ReportPracticeProgress.completed_mask, ReportPracticeProgress.extra_steps,
            ReportPracticeProgress.week_results, ReportPracticeProgress.child_support_results,
            ReportPracticeProgress.repeat_reviews,
        ))
    )
    progress = {row.report_id: row for row in rows}
    saved_solar_planners = {item.id: planner for item in reports if (planner := get_solar_months(item))}
    solar_planners = {
        item.id: saved_solar_planners[item.id] for item in reports if item.id in saved_solar_planners
        and item.order and item.order.amount > 0 and item.order.status in {"paid", "completed"}
    }
    solar_reviews = await next_solar_reviews(session, solar_planners)
    measurement_reviews = await next_solar_measurements(session, solar_planners)
    month_reviews = await report_month_reviews(session, (
        item for item in reports if item.order and item.order.status in {"completed", "pdf_failed"} and item.order.amount > 0
    ))
    return [
        account_report(
            item, progress.get(item.id), solar_next_review=solar_reviews.get(item.id),
            has_solar_months=item.id in saved_solar_planners, month_reviews=month_reviews.get(item.id),
            solar_measurement_review=measurement_reviews.get(item.id),
        )
        for item in reports
    ]


@router.get("/{bot_id:int}/account")
async def miniapp_account(
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    report: int | None = Query(None, ge=1, le=2_147_483_647),
    before_report: int | None = Query(None, ge=1, le=2_147_483_647),
):
    """Показывает аккаунт либо следующую страницу отчётов того же владельца."""
    if user is not None and user.is_anonymized:
        user = None
    repository = ReportRepository(session)
    page = await repository.pdf_library_page(
        bot_id=bot.id, user_id=user.id, before=before_report,
        include_report_id=report if before_report is None else None,
    ) if user else None
    if before_report is not None and page is None:
        raise HTTPException(404, "Страница отчётов недоступна. Открой список заново.", headers=PRIVATE_HEADERS)
    reports, next_before, linked_id = page or ([], None, None)
    report_cards = await account_report_cards(session, reports)
    if before_report is not None:
        return JSONResponse({"reports": report_cards, "next_report_before": next_before}, headers=PRIVATE_HEADERS)

    profiles = await BirthProfileRepository(session).list_for_user(bot_id=bot.id, user_id=user.id) if user else []
    mini_profiles = await repository.mini_report_profile_ids(bot_id=bot.id, user_id=user.id) if user and profiles else set()
    details = [account_profile(profile, has_mini_report=profile.id in mini_profiles) for profile in profiles]
    house_reviews = await pending_house_reviews(
        session, bot_id=bot.id, user_id=user.id, profile_names={profile.id: profile.name for profile in profiles},
    ) if user else []
    aspects = await pending_aspect_reviews(session, bot_id=bot.id, user_id=user.id) if user else []
    trials = await pending_trial_reviews(session, bot_id=bot.id, user_id=user.id) if user else []
    legacy_keys = ("name", "birth_date", "birth_time", "birth_city")
    body = {
        "brand": bot.brand_name,
        "profile": {key: details[0][key] for key in legacy_keys} if details else None,
        "profiles": details,
        "house_reviews": house_reviews,
        "aspect_reviews": [item["aspect_review"] for item in aspects],
        "trial_reviews": trials,
        "reports": report_cards,
        "next_report_before": next_before,
        "linked_report_id": linked_id,
    }
    return JSONResponse(body, headers={"Cache-Control": "no-store"})


@router.get("/{bot_id:int}/calendar/aspect-reviews.ics")
async def miniapp_aspect_reviews_calendar(
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    report_id: int | None = Query(None, ge=1, le=2_147_483_647),
    aspect: str | None = Query(None, pattern=f"^{ASPECT_KEY_PATTERN}$"),
) -> Response:
    """Выдаёт календарь назначенных сверок владельца в Mini App."""
    if aspect and report_id is None:
        raise HTTPException(422, "Укажи отчёт для этого аспекта.", headers=PRIVATE_HEADERS)
    reviews = await pending_aspect_reviews(session, bot_id=bot.id, user_id=user.id,
                                           report_id=report_id, aspect_key=aspect) if user and not user.is_anonymized else []
    content = aspect_reviews_ical(bot, reviews, created_at=datetime.now(UTC))
    if content is None:
        raise HTTPException(404, NO_ASPECT_REVIEWS, headers=PRIVATE_HEADERS)
    return private_calendar_attachment(content, filename=ASPECT_REVIEWS_FILENAME)


@router.get("/{bot_id:int}/orders")
async def miniapp_orders(
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session), before: int | None = Query(None, ge=1, le=2_147_483_647),
    order: int | None = Query(None, ge=1, le=2_147_483_647),
) -> Response:
    """Показывает историю заказов в текущем аккаунте Telegram."""
    data = {"orders": [], "next_before": None}
    if user is not None and not user.is_anonymized:
        data = await buyer_orders(session, bot_id=bot.id, user_id=user.id, before=before, order_id=order)
        if bot.telegram_username:
            pending = await resumable_telegram_payments(
                session, user=user, order_ids=[entry["id"] for entry in data["orders"] if entry["status"] == "awaiting_payment"],
            )
            for entry in data["orders"]:
                if entry["id"] in pending and (url := telegram_order_resume_url(bot, entry["id"])):
                    _, payment = pending[entry["id"]]
                    entry["payment_resume"] = {
                        "url": url,
                        "test": payment.provider == "mock" or settings.telegram_api_test_environment,
                    }
    return JSONResponse(data, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/restore-pdf")
async def miniapp_restore_pdf(
    order_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Собирает оплаченный PDF из сохранённого текста по запросу владельца."""
    if user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    if user is None or user.is_anonymized:
        raise HTTPException(404, "Заказ не найден.", headers=PRIVATE_HEADERS)
    try:
        report = await OrderReportService(session).restore_paid_pdf(order_id=order_id, bot_id=bot.id, user_id=user.id)
    except ReportGenerationError as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    if report is None:
        raise HTTPException(404, "Заказ не найден.", headers=PRIVATE_HEADERS)
    if report.status != "ready" or existing_report_pdf(report.pdf_file_path) is None:
        await session.commit()
        raise HTTPException(503, "Пока не удалось собрать PDF. Попробуй позже или обратись в поддержку.",
                            headers=PRIVATE_HEADERS)
    report_id = report.id
    await session.commit()
    return JSONResponse({"report_id": report_id}, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/resume-report")
async def miniapp_resume_report(
    order_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Даёт владельцу возобновить прерванную подготовку по записанной квитанции."""
    if user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    if user is None or user.is_anonymized:
        raise HTTPException(404, "Заказ не найден.", headers=PRIVATE_HEADERS)
    try:
        report = await OrderReportService(session).finish_paid_report(
            order_id=order_id, bot_id=bot.id, user_id=user.id, buyer_retry=True,
        )
    except ReportGenerationError as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    if report is None:
        raise HTTPException(404, "Заказ не найден.", headers=PRIVATE_HEADERS)
    report_id = report.id if report.status == "ready" and report.pdf_file_path else None
    status = "needs_help"
    if report_id:
        status = "ready"
    elif can_restore_pdf(report.status, report.quality_status, bool(report.content_text)):
        status = "restore_pdf"
    deliver = report_id is not None and report.telegram_pdf_delivery == "pending"
    await session.commit()
    if deliver:
        try:
            await TelegramDeliveryService(session).deliver_pending_pdf(report_id)
        except Exception as exc:  # noqa: BLE001 - the file is available even if Telegram is down
            await session.rollback()
            logger.error("Could not deliver resumed report id=%s error_type=%s", report_id, type(exc).__name__)
    return JSONResponse({"report_id": report_id, "status": status}, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/calendar/practice.ics")
def miniapp_practice_calendar(
    day: str = Query(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"), bot: Bot = Depends(get_miniapp_bot),
):
    """Отдаёт событие на выбранный день с общим названием и подсказкой для дневника."""
    try:
        selected = date.fromisoformat(day)
    except ValueError as exc:
        raise HTTPException(422, "Выбери дату проверки в календаре.") from exc
    calendar_day = selected.isoformat().replace("-", "")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    body = "\r\n".join((
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Astro AI//Practice Review//RU",
        "BEGIN:VEVENT",
        f"UID:practice-{bot.id}-{calendar_day}@astro-ai.invalid",
        f"DTSTAMP:{stamp}",
        f"DTSTART;VALUE=DATE:{calendar_day}",
        "SUMMARY:Astro AI — проверить практику",
        "DESCRIPTION:Запиши результат в дневнике Astro AI.",
        "CLASS:PRIVATE",
        "TRANSP:TRANSPARENT",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ))
    return Response(body, media_type="text/calendar", headers={
        "Content-Disposition": 'attachment; filename="astro-ai-review.ics"',
        "Access-Control-Allow-Origin": "https://web.telegram.org",
        "X-Content-Type-Options": "nosniff",
    })
