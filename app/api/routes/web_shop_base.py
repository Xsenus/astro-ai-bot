"""Настройки витрины, проверка браузерной сессии и доступ к заказам."""

import hmac
import re
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.config import settings
from app.database import get_session
from app.services.bots.appearance import DEFAULT_THEME, interface_theme
from app.models.bot import Bot
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.report import Report
from app.models.saved_report_trial import SavedReportTrial
from app.repositories.products import ProductRepository
from app.services.payments.checkout_terms import purchase_terms_url
from app.services.payments.web_checkout import METHODS, web_customer
from app.services.reports.aspect_notes import pending_aspect_reviews
from app.services.reports.catalog import (
    REPORT_EDITIONS,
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
from app.services.reports.finance_trial import CONTINUE_FINANCE_TRIAL
from app.services.reports.month_journal import report_months
from app.services.reports.order_history import latest_payment_status
from app.services.reports.practice_queue import (
    collect_practice_queue,
    practice_queue_query,
    sort_practice_queue,
    trial_reviews_in_queue,
)
from app.services.reports.samples import (
    PAIR_SAMPLE,
    child_sample_views,
    date_only_sample_code,
    finance_sample_views,
    report_sample_pages,
    report_sample_reading,
    report_sample_url,
    report_sample_worksheet_url,
)
from app.services.reports.saved_trials import pending_trial_reviews
from app.services.reports.solar_goal_measurements import SOLAR_MEASUREMENT_LABELS
from app.services.reports.themes import COVER_THEMES
from app.services.reports.web_trials import find_web_trial
from app.utils.dates import MAX_BIRTH_DETAILS_INPUT_LENGTH, MAX_BIRTH_TIME_INPUT_LENGTH

template_root = Path(__file__).resolve().parents[3] / "templates"
templates = Jinja2Templates(directory=[template_root / "shop", template_root / "reports"])
templates.env.globals["report_sample_url"] = report_sample_url
templates.env.globals["report_sample_reading"] = report_sample_reading
templates.env.globals["report_sample_worksheet_url"] = report_sample_worksheet_url
templates.env.globals["report_sample_pages"] = report_sample_pages

templates.env.globals["pair_sample_code"] = PAIR_SAMPLE
templates.env.globals["date_only_sample_code"] = date_only_sample_code
templates.env.globals["report_methodology"] = report_methodology
templates.env.globals["finance_method_example"] = finance_method_example
templates.env.globals["moon_method_comparison_params"] = moon_method_comparison_params
templates.env.globals["cover_themes"] = COVER_THEMES
templates.env.globals["finance_focuses"] = FINANCE_FOCUS_LABELS
templates.env.globals["continue_finance_trial"] = CONTINUE_FINANCE_TRIAL
templates.env.globals["finance_sample_views"] = finance_sample_views
templates.env.globals["child_sample_views"] = child_sample_views
templates.env.globals["finance_product_code"] = FINANCE_PRODUCT
templates.env.globals["child_focuses"] = CHILD_FOCUS_LABELS
templates.env.globals["child_observation_examples"] = child_observation_examples
templates.env.globals["child_product_code"] = CHILD_PRODUCT
templates.env.globals["solar_measurement_labels"] = SOLAR_MEASUREMENT_LABELS
COOKIE = "astro_shop_session"
SECURE_COOKIE = "__Host-astro_shop_session"
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
PRIVATE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self'; frame-ancestors 'none'; object-src 'none'; "
        "form-action 'self'; base-uri 'none'"
    ),
}


class WebOrderForm(BaseModel):
    """Ограничивает поля заказа до проверки анкеты и цены."""

    request_key: str = Field(pattern=r"^[A-Za-z0-9_-]{22}$")
    from_trial: int | None = Field(default=None, gt=0, le=2_147_483_647)
    method: str | None = Field(default=None, max_length=32)
    name: str = Field(min_length=2, max_length=100)
    birth_date: str = Field(min_length=4, max_length=MAX_BIRTH_DETAILS_INPUT_LENGTH)
    birth_time: str = Field(default="", max_length=MAX_BIRTH_TIME_INPUT_LENGTH)
    birth_city: str = Field(default="", max_length=255)
    geonames_id: int | None = Field(default=None, gt=0, le=9_999_999_999)
    birth_utc_offset_seconds: int | None = Field(default=None, gt=-86400, lt=86400)
    solar_year: int | None = Field(default=None, ge=1000, le=9999)
    solar_city: str | None = Field(default=None, min_length=2, max_length=255)
    solar_geonames_id: int | None = Field(default=None, gt=0, le=9_999_999_999)
    cover_theme: str | None = Field(default=None, max_length=24)
    finance_focus: str | None = Field(default=None, max_length=24)
    child_focus: str | None = Field(default=None, max_length=24)
    partner_name: str | None = Field(default=None, min_length=2, max_length=100)
    partner_birth_date: str | None = Field(default=None, min_length=4, max_length=MAX_BIRTH_DETAILS_INPUT_LENGTH)
    partner_birth_time: str | None = Field(default=None, min_length=1, max_length=MAX_BIRTH_TIME_INPUT_LENGTH)
    partner_birth_city: str | None = Field(default=None, min_length=2, max_length=255)
    partner_geonames_id: int | None = Field(default=None, gt=0, le=9_999_999_999)
    partner_birth_utc_offset_seconds: int | None = Field(default=None, gt=-86400, lt=86400)
    terms_accepted_url: str | None = Field(default=None, min_length=1, max_length=500)


async def shop_bot(bot_id: int, request: Request, session: AsyncSession = Depends(get_session)) -> Bot:
    """Разрешает доступ к включённой витрине активного проекта."""
    bot = await session.get(Bot, bot_id) if settings.web_shop_enabled else None
    if bot is None or bot.status != "active":
        raise HTTPException(404, "Витрина пока недоступна.")
    request.state.interface_theme = await interface_theme(session, bot.id)
    return bot


def _secure_shop() -> bool:
    """Выбирает защищённое имя cookie и режим HTTPS по настройкам сайта."""
    return settings.is_production or urlsplit(settings.base_url).scheme == "https"


def _token(request: Request) -> str | None:
    """Читает только cookie ожидаемого формата."""
    candidate = request.cookies.get(SECURE_COOKIE if _secure_shop() else COOKIE, "")
    return candidate if TOKEN.fullmatch(candidate) else None


def _csrf(token: str, bot_id: int) -> str:
    """Привязывает подтверждение формы к браузеру и магазину."""
    return hmac.digest(settings.secret_key.encode(), f"shop:{bot_id}:{token}".encode(), "sha256").hex()


def _require_form(request: Request, bot: Bot, supplied: str) -> str:
    """Проверяет, что действие отправлено покупателем с открытой витрины."""
    token = _token(request)
    if not token or len(supplied) != 64 or not supplied.isascii() or not hmac.compare_digest(_csrf(token, bot.id), supplied):
        raise HTTPException(403, "Открой страницу заказа заново.", headers=PRIVATE_HEADERS)
    return token


def _render(request: Request, name: str, bot: Bot, token: str, *, status: int = 200, refresh_session: bool = False, **context):
    """Показывает приватную страницу и сохраняет сессию браузера."""
    response = templates.TemplateResponse(
        request=request, name=name, status_code=status, headers=PRIVATE_HEADERS,
        context={
            "interface_theme": getattr(request.state, "interface_theme", DEFAULT_THEME),
            "bot": bot, "csrf": _csrf(token, bot.id), "method_names": METHODS,
            "checkout_terms": purchase_terms_url(bot.terms_url),
            "privacy_link": purchase_terms_url(bot.privacy_url), "help_link": purchase_terms_url(bot.support_url),
            "ephemeris_enabled": settings.astro_ephemeris_enabled,
            **context,
        },
    )
    if context.get("direct_form"):
        policy = PRIVATE_HEADERS["Content-Security-Policy"]
        response.headers["Content-Security-Policy"] = policy.replace(
            "form-action 'self';", "form-action 'self' https://yoomoney.ru;"
        )
    if _token(request) != token or refresh_session:
        secure = _secure_shop()
        response.set_cookie(
            SECURE_COOKIE if secure else COOKIE, token, max_age=180 * 86400,
            path="/" if secure else "/shop", httponly=True, samesite="lax", secure=secure,
        )
    return response


async def _shop_product(session: AsyncSession, bot: Bot, product_id: int) -> Product:
    """Загружает продаваемый отчёт и цену из серверного каталога."""
    product = await ProductRepository(session).get(product_id)
    if not product or not product.is_active or product.bot_id not in (None, bot.id):
        raise HTTPException(404, "Отчёт недоступен.")
    if product.code not in REPORT_EDITIONS or product.price <= 0 or product.currency != "RUB":
        raise HTTPException(404, "Отчёт недоступен.")
    return product


async def _browser_trial(
    request: Request, session: AsyncSession, bot: Bot, trial_id: int, *, write: bool = False,
) -> tuple[str, SavedReportTrial]:
    """Открывает сохранённую пробу в сессии её владельца."""
    token = _token(request)
    customer = await web_customer(session, bot.id, token, for_update=write) if token else None
    record = await find_web_trial(session, customer, trial_id, for_update=write) if customer else None
    if record is None:
        raise HTTPException(404, "Проба недоступна в этом браузере.", headers=PRIVATE_HEADERS)
    return token, record


async def _get_order(
    session: AsyncSession, bot: Bot, token: str | None, order_id: int, *, lock_owner: bool = False,
) -> Order:
    """Показывает заказ только браузеру, в котором его оформили."""
    customer = await web_customer(session, bot.id, token, for_update=lock_owner) if token else None
    order = await session.scalar(select(Order).where(
        Order.id == order_id, Order.bot_id == bot.id,
        Order.user_id == customer.id, Order.web_payment_method.is_not(None),
    ).options(joinedload(Order.product), joinedload(Order.birth_profile), joinedload(Order.partner_profile))) if customer else None
    if order is None:
        raise HTTPException(404, "Заказ недоступен в этом браузере.", headers=PRIVATE_HEADERS)
    return order


def _order_path(order: Order) -> str:
    """Формирует постоянный адрес заказа без секретов сессии."""
    return f"/shop/{order.bot_id}/orders/{order.id}"


def _rubles(value) -> str:
    """Форматирует точную цену в рублях для карточки и заказа."""
    return f"{value:,.2f}".replace(",", " ").replace(".", ",").removesuffix(",00")


templates.env.filters["rubles"] = _rubles


def _practice_day(value: str) -> str:
    """Показывает календарное число в привычном формате сайта."""
    return date.fromisoformat(value).strftime("%d.%m.%Y")


templates.env.filters["practice_day"] = _practice_day


def _paid_report(order: Order, payment: Payment | None, report: Report | None) -> Report | None:
    """Применяет одну проверку готовности к PDF и его плану."""
    if order.status != "completed" or payment is None or payment.status != "succeeded":
        return None
    if report is None or report.user_id != order.user_id or report.status != "ready" or not report.pdf_file_path:
        return None
    return report


def _paid_report_months(order: Order, payment: Payment | None, report: Report | None) -> list[dict]:
    """Открывает сохранённый дневник покупателю с подтверждённой оплатой."""
    if order.amount <= 0 or order.status not in {"completed", "pdf_failed"} or payment is None or payment.status != "succeeded":
        return []
    return report_months(report) if report is not None and report.user_id == order.user_id else []


async def _shop_practice_queue(
    session: AsyncSession, orders: Sequence[Order], *, bot_id: int, user_id: int, order_id: int | None = None,
) -> list[dict]:
    """Собирает ближайшие сверки упражнений, календарей и дневников покупателя."""
    paid_orders = [order.id for order in orders if order.status in {"completed", "pdf_failed"}]
    queue = await pending_aspect_reviews(session, bot_id=bot_id, user_id=user_id, web=True, order_id=order_id)
    if paid_orders:
        query = practice_queue_query().where(Order.id.in_(paid_orders), latest_payment_status() == "succeeded")
        queue.extend(await collect_practice_queue(session, (await session.execute(query)).all()))
    if order_id is None:
        trials = await pending_trial_reviews(session, bot_id=bot_id, user_id=user_id, web=True)
        queue.extend(trial_reviews_in_queue(trials))
    return sort_practice_queue(queue)


def _comparison_pair(products: list[Product], left: str | None, right: str | None) -> tuple[Product, ...]:
    """Выбирает два разных отчёта из доступных на этой витрине."""
    if len(products) < 2:
        return ()
    by_id = {str(product.id): product for product in products}
    by_code = {product.code: product for product in products}
    first = by_id.get(left) or by_code.get("solar_year_report") or products[0]
    second = by_id.get(right) or by_code.get("vip_all_reports")
    if second is None or second.id == first.id:
        second = next(product for product in products if product.id != first.id)
    return first, second
