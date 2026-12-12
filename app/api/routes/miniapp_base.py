"""Авторизация Telegram, проверка прав и общие сведения о профиле."""

import hashlib
import hmac
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot
from app.models.report import Report
from app.models.report_practice import ReportPracticeProgress
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.users import UserRepository
from app.services.astro.local_birth_time import format_utc_offset
from app.services.astro.numerology import numerology_snapshot
from app.services.bot_flow import TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from app.services.reports.calculation_facts import report_calculation_at
from app.services.reports.catalog import is_child_profile
from app.services.reports.interactive_practice import (
    finance_repeat_target,
    interactive_practice,
    next_practice_child_support,
    next_practice_finance_followup,
    next_practice_finance_review,
    next_practice_pair_checkin,
    pending_practice_repeat,
    practice_summary,
    restored_child_sheet,
)
from app.services.reports.month_journal import ReportMonthReviews, can_add_report_month_plan
from app.services.reports.order_history import (
    can_read_saved_report,
    can_rebuild_unavailable_pdf,
    existing_report_pdf,
)
from app.services.reports.solar_review import has_solar_reviews

logger = logging.getLogger(__name__)
ASSETS = Path(__file__).resolve().parents[3] / "templates/miniapp"
MONTH_PATTERN = r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$"
SKY_DATE_PATTERN = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
OBSERVATION_MINUTE_PATTERN = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}Z$"
PRIVATE_HEADERS = {"Cache-Control": "private, no-store"}
JOURNAL_PAGE_SIZE = 12


def account_profile(profile: BirthProfile, *, has_mini_report: bool = False) -> dict:
    """Показывает владельцу анкеты данные, достаточные для осознанного выбора."""
    offset = profile.birth_utc_offset_seconds
    numbers = numerology_snapshot(profile.birth_date, profile.timezone)
    return {
        "id": profile.id, "name": profile.name, "birth_date": profile.birth_date.isoformat(),
        "birth_time": profile.birth_time.strftime("%H:%M") if profile.birth_time else "",
        "birth_city": profile.birth_city or "", "is_child": is_child_profile(profile),
        "birth_utc_offset_seconds": offset,
        "birth_utc_offset_label": format_utc_offset(offset) if offset is not None else None,
        "personal_month": numbers["months"][0] if numbers else None,
        "has_mini_report": has_mini_report,
    }


def account_report(
    report: Report, progress: ReportPracticeProgress | None = None, *,
    has_solar_months: bool, solar_next_review: dict | None = None, month_reviews: ReportMonthReviews | None = None,
    solar_measurement_review: dict | None = None,
) -> dict:
    """Показывает название PDF и позволяет различить документы разных анкет."""
    profile = report.order.birth_profile if report.order else None
    partner = report.order.partner_profile if report.order else None
    offset = profile.birth_utc_offset_seconds if profile else None
    ready = report.status == "ready" and existing_report_pdf(report.pdf_file_path) is not None
    has_text = bool(report.content_text and report.content_text.strip())
    restore_order_id = None
    if not ready and report.order and report.order.amount > 0 and report.order.status in {"paid", "completed", "pdf_failed"}:
        if can_rebuild_unavailable_pdf(report.status, report.quality_status, has_text):
            restore_order_id = report.order.id
    child_sheet = (
        restored_child_sheet(report, profile.birth_date, profile.timezone, report.order.child_focus)
        if profile and profile.bot_id == report.bot_id and profile.user_id == report.user_id else None
    )
    plan = interactive_practice(
        report, progress, paired=bool(report.order and report.order.partner_profile_id), child_sheet=child_sheet,
    )
    repeat = pending_practice_repeat(plan, progress) if (
        plan and report.order and report.order.amount > 0 and report.order.status in {"paid", "completed"}
    ) else None
    month_next_review = month_reviews.upcoming if month_reviews else None
    paired_months = bool(month_reviews and month_reviews.paired)
    return {
        "id": report.id, "title": report.title, "ready": ready, "has_practice": plan is not None,
        "restore_order_id": restore_order_id,
        "readable": report.product_code != "free_mini_report" and can_read_saved_report(
            report.order.status if report.order else None, report.status, report.quality_status,
            has_text,
        ),
        "has_solar_reviews": has_solar_reviews(report),
        "has_solar_months": has_solar_months,
        "has_report_months": month_reviews is not None,
        "can_add_month_plan": bool(report.order and can_add_report_month_plan(
            report, report.order, has_months=month_reviews is not None,
        )),
        "additional_month_plan": bool(month_reviews and month_reviews.additional),
        "solar_next_review": solar_next_review,
        "solar_measurement_review": solar_measurement_review,
        "month_next_review": month_next_review,
        "month_year_due": month_reviews.year_due if month_reviews else None,
        "month_year_followup": month_reviews.year_followup if month_reviews else None,
        "month_unfinished_review": month_reviews.unfinished[0] if month_reviews and month_reviews.unfinished else None,
        "pair_next_review": month_next_review if paired_months else None,
        "paired_months": paired_months,
        "finance_next_review": next_practice_finance_review(plan, progress) if plan else None,
        "finance_followup_review": next_practice_finance_followup(plan, progress) if plan else None,
        "pair_checkin_review": next_practice_pair_checkin(plan, progress) if plan else None,
        "finance_repeat": finance_repeat_target(plan, progress) if (
            plan and progress and progress.starts_on and report.order and report.order.amount > 0
            and report.order.status in {"paid", "completed"}
        ) else None,
        "child_support_review": next_practice_child_support(plan, progress) if plan else None,
        "practice_summary": practice_summary(plan, progress) if plan else None,
        "practice_repeat_review": {"week": repeat["week"], "day": repeat["day"]} if repeat else None,
        "profile_id": profile.id if profile else None,
        "partner_profile_id": partner.id if partner else None,
        "profile_name": profile.name if profile else None,
        "partner_name": partner.name if partner else None,
        "profile_birth_date": profile.birth_date.isoformat() if profile else None,
        "profile_birth_utc_offset_label": format_utc_offset(offset) if offset is not None else None,
        "issued_on": (report_calculation_at(report.chart_data) or report.created_at).date().isoformat(),
    }


def verify_init_data(raw: str, token: str) -> dict:
    """Проверяет подпись Telegram и возраст данных авторизации."""
    if not raw or len(raw) > 8192:
        raise ValueError("Telegram data missing or oversized")
    pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True, max_num_fields=32)
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Repeated Telegram field")
    signature = fields.pop("hash", "")
    secret = hmac.digest(b"WebAppData", token.encode(), "sha256")
    check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        raise ValueError("Invalid Telegram signature")
    age = datetime.now(UTC).timestamp() - int(fields.get("auth_date", "0"))
    if not -60 <= age <= 3600:
        raise ValueError("Expired Telegram data")
    user = json.loads(fields.get("user") or "null")
    if not isinstance(user, dict) or type(user.get("id")) is not int or not 0 < user["id"] < 2**52:
        raise ValueError("Telegram user missing")
    return user


async def get_miniapp_bot(bot_id: int, session: AsyncSession = Depends(get_session)) -> Bot:
    """Загружает активного бота по идентификатору маршрута."""
    bot = await session.get(Bot, bot_id)
    if bot is None or bot.status != "active":
        raise HTTPException(404, "Бот не найден.")
    return bot


async def get_telegram_user(
    bot: Bot = Depends(get_miniapp_bot), x_telegram_init_data: str = Header(""),
) -> TelegramUserData:
    """Принимает только подписанную Telegram анкету пользователя этого бота."""
    try:
        token = TokenCrypto().decrypt(bot.telegram_token_encrypted or "")
        if not token:
            raise ValueError("Bot token missing")
        data = verify_init_data(x_telegram_init_data, token)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            401, "Открой приложение из чата с ботом или запусти его заново.", headers=PRIVATE_HEADERS,
        ) from exc
    return TelegramUserData(
        telegram_id=data["id"],
        username=str(data.get("username") or "")[:255] or None,
        first_name=str(data.get("first_name") or "")[:255] or None,
        last_name=str(data.get("last_name") or "")[:255] or None,
    )


async def current_user(
    bot: Bot = Depends(get_miniapp_bot), identity: TelegramUserData = Depends(get_telegram_user),
    session: AsyncSession = Depends(get_session),
) -> User | None:
    """Ищет пользователя только среди аккаунтов выбранного бота."""
    return await UserRepository(session).get_by_telegram_id(bot.id, identity.telegram_id)


async def owned_miniapp_profile(
    session: AsyncSession, *, profile_id: int, bot: Bot, user: User | None,
    for_update: bool = False,
) -> BirthProfile:
    """Проверяет принадлежность анкеты подписанному пользователю этого бота."""
    profile = None
    if user is not None and not user.is_anonymized:
        profile = await BirthProfileRepository(session).get_for_user(
            bot_id=bot.id, user_id=user.id, profile_id=profile_id, for_update=for_update,
        )
    if profile is None:
        raise HTTPException(404, "Анкета не найдена.", headers=PRIVATE_HEADERS)
    return profile
