"""Общие шаблоны, данные панели и проверки файлов и платёжных настроек."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.models.bot import Bot, BotPaymentSetting
from app.models.order import Order
from app.models.payment import Payment
from app.models.report import Report
from app.models.user import User
from app.services.admin.auth import get_csrf_token, pop_flashes
from app.services.admin.delivery_queue import delivery_time_utc
from app.services.admin.secrets import decrypt_json, encrypt_json, mask_secret
from app.services.ai.mock_provider import MockAIProvider
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.cryptopay import CRYPTO_PAY_PROVIDERS
from app.services.payments.yookassa_provider import YOOKASSA_METHODS
from app.services.payments.yoomoney import WALLET, YOOMONEY
from app.services.reports.catalog import REPORT_EDITIONS

templates = Jinja2Templates(directory="app/admin_panel/templates")
templates.env.filters["mask_secret"] = mask_secret
templates.env.filters["delivery_time_utc"] = delivery_time_utc

PAYMENT_PROVIDERS = ["mock", "yookassa", YOOMONEY, "prodamus", "telegram_stars", "crypto_pay", "crypto_pay_testnet"]


def demo_profile(product_code: str = "") -> dict[str, Any]:
    """Возвращает вымышленную анкету, подходящую для выбранного отчёта."""
    profile = {
        "name": "Анна",
        "birth_date": "14.08.1992",
        "birth_time": "08:45",
        "birth_city": "Москва",
        "timezone": "Europe/Moscow",
    }
    if product_code == "child_report":
        profile.update(name="Мира", birth_date="18.03.2018", birth_time="14:20")
    return profile


async def demo_report_content(product_code: str, profile: dict[str, Any]) -> tuple[str, dict | None]:
    """Готовит текст и карту для предпросмотра на одной вымышленной анкете."""
    from app.services.astro.ephemeris import natal_ephemeris
    from app.services.reports.calculation_facts import with_report_text_origin
    from app.services.reports.snapshot import report_snapshot

    reference = datetime.now(UTC)
    astro = await asyncio.to_thread(
        natal_ephemeris, profile, product_code=product_code, reference_at=reference,
    ) if settings.astro_ephemeris_enabled else {
        "sun_sign": "Лев", "moon_sign": "Рыбы", "ascendant": "Весы"
    }
    result = await MockAIProvider().generate_text(
        "Ты — демо AI для preview.",
        f"Сгенерируй preview {product_code}",
        metadata={"product_code": product_code, "context": {"profile": profile, "astro": astro}},
    )
    snapshot = report_snapshot(astro, profile, product_code=product_code, now=reference)
    return result.content_text, with_report_text_origin(snapshot, "mock")


def _admin_report_file(report: Report, *, html: bool = False) -> Path | None:
    """Находит существующий файл внутри хранилища отчётов."""
    if not report.pdf_file_path:
        return None
    try:
        path = Path(report.pdf_file_path)
        if html:
            path = path.with_suffix(".html")
        resolved = path.resolve(strict=True)
        allowed_root = settings.reports_storage_path.resolve()
        return resolved if resolved.is_relative_to(allowed_root) and resolved.is_file() else None
    except (OSError, RuntimeError, ValueError):
        return None


def _safe_report_file_response(report: Report, *, html: bool = False) -> FileResponse:
    """Выдаёт администратору файл после проверки пути."""
    resolved = _admin_report_file(report, html=html)
    if resolved is None:
        raise HTTPException(status_code=404, detail="Report file not found")
    if html:
        return FileResponse(resolved, media_type="text/html", filename=f"report_{report.id}.html")
    return FileResponse(resolved, media_type="application/pdf", filename=f"report_{report.id}.pdf")


def admin_template(request: Request, name: str, context: dict[str, Any]) -> HTMLResponse:
    """Русский комментарий: функция `admin_template` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    context = {
        **context,
        "request": request,
        "csrf_token": get_csrf_token(request),
        "flashes": pop_flashes(request),
        "settings": settings,
    }
    return templates.TemplateResponse(request, name, context)


def checkbox(value: bool | str | None) -> bool:
    """Русский комментарий: функция `checkbox` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if isinstance(value, bool):
        return value
    return str(value or "").lower() in {"1", "true", "on", "yes", "y"}


async def bot_map(session: AsyncSession) -> tuple[list[Bot], dict[int, Bot]]:
    """Русский комментарий: функция `bot_map` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bots = list((await session.execute(select(Bot).order_by(Bot.id))).scalars())
    return bots, {bot.id: bot for bot in bots}


async def get_bot_or_404(session: AsyncSession, bot_id: int) -> Bot:
    """Русский комментарий: функция `get_bot_or_404` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = await session.get(Bot, bot_id)
    if bot is None:
        raise HTTPException(status_code=404, detail="Bot not found")
    return bot


async def build_dashboard_counts(session: AsyncSession, bot_id: int = 0) -> dict[str, Any]:
    """Русский комментарий: функция `build_dashboard_counts` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def bot_filter(model):
        """Русский комментарий: функция `bot_filter` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return model.bot_id == bot_id if bot_id else None

    counts: dict[str, Any] = {}
    counts["bots"] = int((await session.execute(select(func.count()).select_from(Bot))).scalar() or 0)
    counts["active_bots"] = int((await session.execute(select(func.count()).select_from(Bot).where(Bot.status == "active"))).scalar() or 0)
    for key, model in {"users": User, "orders": Order, "payments": Payment, "reports": Report}.items():
        stmt = select(func.count()).select_from(model)
        flt = bot_filter(model)
        if flt is not None:
            stmt = stmt.where(flt)
        counts[key] = int((await session.execute(stmt)).scalar() or 0)
    stmt = select(func.count()).select_from(Payment).where(Payment.status == "succeeded")
    if bot_id:
        stmt = stmt.where(Payment.bot_id == bot_id)
    counts["successful_payments"] = int((await session.execute(stmt)).scalar() or 0)
    stmt = select(func.count()).select_from(Report).where(Report.status.in_(["failed", "pdf_failed"]))
    if bot_id:
        stmt = stmt.where(Report.bot_id == bot_id)
    counts["generation_errors"] = int((await session.execute(stmt)).scalar() or 0)
    stmt = select(func.coalesce(func.sum(Order.amount), 0)).where(Order.status.in_(["paid", "completed"]))
    if bot_id:
        stmt = stmt.where(Order.bot_id == bot_id)
    counts["paid_amount"] = (await session.execute(stmt)).scalar() or Decimal("0")
    return counts


async def list_recent(session: AsyncSession, model, bot_id: int = 0, limit: int = 10):
    """Русский комментарий: функция `list_recent` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    stmt = select(model).order_by(model.created_at.desc(), model.id.desc()).limit(limit)
    if bot_id and hasattr(model, "bot_id"):
        stmt = stmt.where(model.bot_id == bot_id)
    if model is Order:
        stmt = stmt.options(selectinload(Order.user), selectinload(Order.product))
    if model is Report:
        stmt = stmt.options(selectinload(Report.user), selectinload(Report.order))
    if model is Payment:
        stmt = stmt.options(selectinload(Payment.order))
    return list((await session.execute(stmt)).scalars())


def payment_settings_payload(provider: str, form: dict[str, Any]) -> dict[str, Any]:
    """Русский комментарий: функция `payment_settings_payload` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    test_mode = checkbox(form.get("test_mode", True))
    if provider == "mock":
        return {
            "enabled": checkbox(form.get("enabled", True)),
            "success_mode": form.get("success_mode") or "manual",
            "base_url": form.get("base_url") or settings.base_url,
            "test_mode": True,
        }
    if provider == YOOMONEY:
        receiver = str(form.get("receiver") or "").strip()
        if receiver and not WALLET.fullmatch(receiver):
            raise ValueError("Укажи номер кошелька ЮMoney, начинающийся с 4100, без пробелов.")
        return {
            "receiver": receiver, "test_mode": False,
            "web_checkout_enabled": checkbox(form.get("web_checkout_enabled")),
        }
    if provider == "yookassa":
        method = str(form.get("payment_method") or "")
        if method and method not in YOOKASSA_METHODS:
            raise ValueError("Выбери карту, СБП, ЮMoney или способы из настроек магазина.")
        return {
            "shop_id": form.get("shop_id") or "",
            "secret_key": form.get("secret_key") or "",
            "return_url": form.get("return_url") or settings.base_url,
            "test_mode": test_mode,
            "payment_method": method,
            "web_checkout_enabled": checkbox(form.get("web_checkout_enabled")),
            "web_payment_methods": [
                key for key in YOOKASSA_METHODS if checkbox(form.get(f"web_{key}"))
            ],
        }
    if provider == "prodamus":
        return {
            "payment_page_url": form.get("payment_page_url") or "https://demo.payform.ru/",
            "secret_key": form.get("secret_key") or "",
            "return_url": form.get("return_url") or settings.base_url,
            "test_mode": test_mode,
        }
    if provider in CRYPTO_PAY_PROVIDERS:
        key_field = "crypto_testnet_key" if provider == "crypto_pay_testnet" else "crypto_mainnet_key"
        return {
            "secret_key": str(form.get(key_field) or "").strip(), "test_mode": provider == "crypto_pay_testnet",
            "web_checkout_enabled": checkbox(form.get("web_checkout_enabled")),
        }
    if provider == "telegram_stars":
        prices = {}
        submitted_prices = str(form.get("prices_xtr") or "").splitlines()
        if form.get("catalog_prices") == "1":
            submitted_prices = [
                f"{code}={form[f'price_xtr_{code}']}"
                for code in REPORT_EDITIONS
                if code != "free_mini_report" and str(form.get(f"price_xtr_{code}") or "").strip()
            ]
        for line in submitted_prices:
            if not line.strip():
                continue
            code, separator, amount = (part.strip() for part in line.partition("="))
            if code not in REPORT_EDITIONS or code == "free_mini_report" or not separator or code in prices or not amount.isascii() or not amount.isdecimal() or len(amount) > 5 or not 1 <= int(amount) <= 10000:
                raise ValueError("Укажи одну целую цену в звёздах на строку. Пример: finance_report=100")
            prices[code] = int(amount)
        return {
            "enabled": checkbox(form.get("enabled", True)),
            "currency": form.get("currency") or "XTR",
            "payload_secret": form.get("payload_secret") or "",
            "test_mode": test_mode,
            "prices_xtr": prices,
        }
    return {}


def webhook_url(provider: str, bot_id: int) -> str:
    """Русский комментарий: функция `webhook_url` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if provider == "telegram_stars":
        return f"{settings.telegram_webhook_base_url}/telegram/webhook/{bot_id}"
    return f"{settings.payment_webhook_base_url}/webhooks/payments/{provider}/{bot_id}"


async def upsert_payment_setting(
    session: AsyncSession,
    *,
    bot_id: int,
    provider: str,
    is_active: bool,
    settings_payload: dict[str, Any] | None,
    webhook_secret: str | None,
    retain_star_prices: bool = False,
) -> BotPaymentSetting:
    """Русский комментарий: функция `upsert_payment_setting` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if provider not in PAYMENT_PROVIDERS:
        raise HTTPException(status_code=400, detail="Unsupported payment provider")
    if provider in CRYPTO_PAY_PROVIDERS or provider == YOOMONEY:
        is_active = False
    if await session.get(Bot, bot_id, with_for_update=True) is None:
        raise HTTPException(status_code=404, detail="Bot not found")
    existing = (
        await session.execute(select(BotPaymentSetting).where(BotPaymentSetting.bot_id == bot_id, BotPaymentSetting.provider == provider))
    ).scalar_one_or_none()
    if existing is None:
        existing = BotPaymentSetting(bot_id=bot_id, provider=provider, is_active=False)
        session.add(existing)
        await session.flush()
    previous = decrypt_json(existing.settings_encrypted) if settings_payload else {}
    if is_active:
        all_settings = list((await session.execute(select(BotPaymentSetting).where(BotPaymentSetting.bot_id == bot_id))).scalars())
        for item in all_settings:
            item.is_active = False
    existing.is_active = is_active
    if settings_payload:
        updated = {**previous, **settings_payload}
        for key in ("secret_key", "payload_secret", "receiver"):
            if not updated.get(key) and previous.get(key):
                updated[key] = previous[key]
        if provider == YOOMONEY and previous.get("receiver") != updated.get("receiver"):
            existing.webhook_secret_encrypted = None
        if retain_star_prices and "prices_xtr" in previous:
            updated["prices_xtr"] = previous["prices_xtr"]
        existing.settings_encrypted = encrypt_json(updated)
    if webhook_secret:
        existing.webhook_secret_encrypted = TokenCrypto().encrypt(webhook_secret)
    await session.flush()
    return existing


def _logo_extension_from_signature(data: bytes) -> str | None:
    """Русский комментарий: функция `_logo_extension_from_signature` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp"
    return None


async def save_logo_file(bot_id: int, upload: UploadFile | None) -> str | None:
    """Русский комментарий: функция `save_logo_file` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if upload is None or not upload.filename:
        return None
    data = await upload.read()
    if not data:
        return None
    max_bytes = 2 * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(status_code=400, detail="Logo file is too large; max 2 MiB")
    extension = _logo_extension_from_signature(data)
    if extension is None:
        raise HTTPException(status_code=400, detail="Logo must be PNG, JPEG, or WEBP")
    safe_path = settings.logos_storage_path / f"bot_{bot_id}_logo{extension}"
    safe_path.parent.mkdir(parents=True, exist_ok=True)
    safe_path.write_bytes(data)
    return str(safe_path)
