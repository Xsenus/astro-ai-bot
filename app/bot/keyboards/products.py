"""Русский комментарий: модуль `app/bot/keyboards/products.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from decimal import Decimal
from ipaddress import ip_address
from typing import Iterable, Self
from urllib.parse import urlsplit

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from pydantic import AliasChoices, Field

from app.models.product import Product
from app.models.report import Report
from app.services.reports.catalog import REPORT_EDITIONS
from app.services.reports.practice_links import miniapp_orders_url
from app.services.reports.trial_focus import TrialFocus
from app.services.telegram.report_actions import (
    report_action_buttons,
    report_exercise_button,
    report_finance_button,
    report_month_button,
)


class TrialCheckoutChoice(CallbackData, prefix="trial_order"):
    """Передаёт анкеты и задачу из пробы в начало оформления."""

    product_id: int
    profile_id: int
    partner_id: int = 0
    focus: TrialFocus | None = Field(default=None, validation_alias=AliasChoices("focus", "finance_focus"))

    @classmethod
    def unpack(cls, value: str) -> Self:
        """Принимает также ранее отправленные кнопки без задачи."""
        if value.count(cls.__separator__) == len(cls.model_fields) - 1:
            value += cls.__separator__
        return super().unpack(value)


class SavedFinanceCheckoutChoice(CallbackData, prefix="trial_fin_buy"):
    """Открывает настройки заказа из сохранённой финансовой пробы."""

    trial_id: int


def price_text(price: Decimal, currency: str) -> str:
    """Показывает точную цену и добавляет дробную часть при наличии копеек."""
    value = Decimal(price)
    if value == 0:
        return "бесплатно"
    amount = f"{value:.2f}" if value != value.to_integral_value() else f"{value:.0f}"
    return f"{amount.replace('.', ',')} {currency}"


def product_price_text(product: Product, prices_xtr: dict[str, int] | None = None) -> str:
    """Отображает цену выбранной кассы или цену товара в каталоге."""
    if prices_xtr and product.code in prices_xtr:
        return f"{prices_xtr[product.code]} ⭐"
    return price_text(product.price, product.currency)


def products_keyboard(
    products: Iterable, prices_xtr: dict[str, int] | None = None, *, cover_theme: str | None = None,
) -> InlineKeyboardMarkup:
    """Русский комментарий: функция `products_keyboard` в `app/bot/keyboards/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    rows = []
    for product in products:
        edition = REPORT_EDITIONS.get(getattr(product, "code", ""))
        icon = edition.icon if edition else "✦"
        price = product_price_text(product, prices_xtr)
        callback = f"product:{product.id}"
        if cover_theme:
            callback += f":{cover_theme}"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{icon} {product.title} · {price}",
                    callback_data=callback,
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def chat_payment_url(payment) -> str | None:
    """Скрывает адрес локальной тестовой кассы из сообщения для пользователя Telegram."""
    url = payment.payment_url
    if not url or payment.provider != "mock":
        return url
    host = (urlsplit(url).hostname or "").rstrip(".").lower()
    if not host or host == "localhost" or host.endswith(".localhost"):
        return None
    try:
        address = ip_address(host)
    except ValueError:
        return url
    return None if address.is_loopback or address.is_unspecified else url


def payment_keyboard(payment) -> InlineKeyboardMarkup:
    """Русский комментарий: функция `payment_keyboard` в `app/bot/keyboards/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    rows = []
    if url := chat_payment_url(payment):
        rows.append([InlineKeyboardButton(text="Открыть страницу оплаты", url=url)])
    if payment.provider == "mock":
        rows.append(
            [
                InlineKeyboardButton(
                    text="✅ Оплатить тестово в боте",
                    callback_data=f"mock_paid:{payment.id}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def open_order_keyboard(bot_id: int, order_id: int) -> InlineKeyboardMarkup | None:
    """Даёт владельцу перейти к своему заказу из личного чата."""
    url = miniapp_orders_url(bot_id, order_id=order_id)
    if url is None:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Открыть заказ", web_app=WebAppInfo(url=url)),
    ]])


def report_resend_keyboard(reports: Iterable[Report]) -> InlineKeyboardMarkup:
    """Русский комментарий: функция `report_resend_keyboard` в `app/bot/keyboards/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    rows = []
    for report in reports:
        if report.status in {"completed", "ready"} and report.pdf_file_path:
            actions = report_action_buttons(report, numbered=True)
            pdf_label = f"PDF #{report.id}" if actions else f"Отправить PDF #{report.id} · {report.title}"[:64]
            rows.append([InlineKeyboardButton(text=pdf_label, callback_data=f"resend_report:{report.id}"), *actions])
        periods = [button for button in (report_month_button(report, numbered=True), report_finance_button(report, numbered=True),
                                         report_exercise_button(report, numbered=True))
                   if button]
        if periods:
            rows.append(periods)
    return InlineKeyboardMarkup(inline_keyboard=rows)
