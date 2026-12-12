"""Каталог, показатели использования и управление способами оплаты."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin_panel.payment_setup import (
    PROVIDER_TITLES,
    global_miniapp_configured,
    payment_availability,
    payment_editor,
)
from app.admin_panel.routes_base import (
    PAYMENT_PROVIDERS,
    admin_template,
    bot_map,
    checkbox,
    get_bot_or_404,
    payment_settings_payload,
    upsert_payment_setting,
    webhook_url,
)
from app.config import settings
from app.database import get_session
from app.models.birth_profile import BirthProfile
from app.models.bot import BotPaymentSetting
from app.models.order import Order
from app.models.product import Product
from app.models.user import User
from app.repositories.products import ProductRepository
from app.services.admin.auth import add_flash, require_admin, require_csrf
from app.services.admin.logger import log_admin_action
from app.services.admin.report_engagement import (
    PAYMENT_MODES,
    annual_followup_engagement,
    first_step_report_engagement,
    house_report_engagement,
    monthly_report_engagement,
    reading_report_engagement,
    repeat_report_engagement,
    report_engagement,
    saved_trial_engagement,
    solar_report_engagement,
    weekly_report_engagement,
)
from app.services.admin.secrets import decrypt_json, mask_encrypted_json, mask_encrypted_secret
from app.services.ai.mock_provider import PRODUCT_TITLES
from app.services.payments.cryptopay import CRYPTO_PAY_PROVIDERS, CryptoPayProvider
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.yookassa_provider import YooKassaProvider, yookassa_remote_enabled
from app.services.payments.yoomoney import YOOMONEY, wallet_issue
from app.services.reports.catalog import REPORT_EDITIONS

router = APIRouter()


@router.get("/products", response_class=HTMLResponse)
async def products_page(request: Request, bot_id: int = -1, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `products_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    stmt = select(Product).order_by(Product.bot_id.is_not(None), Product.bot_id, Product.sort_order, Product.id)
    if bot_id >= 0:
        stmt = stmt.where(Product.bot_id == (None if bot_id == 0 else bot_id))
    products = list((await session.execute(stmt)).scalars())
    bots, bots_by_id = await bot_map(session)
    return admin_template(request, "products.html", {"admin_username": admin_username, "products": products, "bots": bots, "bot_map": bots_by_id, "bot_id": bot_id, "product": None})


@router.get("/report-catalog", response_class=HTMLResponse)
async def report_catalog_page(
    request: Request, bot_id: int = 0, session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Показывает содержание, установленные цены и режим генерации для отчётов бота."""
    bots, _ = await bot_map(session)
    if not bot_id and bots:
        bot_id = bots[0].id
    products = await ProductRepository(session).list_for_bot(bot_id or None, only_active=False)
    manager = PaymentProviderManager(session)
    stars = await manager.get_setting_for_bot(bot_id, "telegram_stars") if bot_id else None
    prices = manager.decrypt_setting(stars).get("prices_xtr", {}) if stars else {}
    return admin_template(request, "report_catalog.html", {
        "admin_username": admin_username, "bots": bots, "bot_id": bot_id,
        "products": products, "editions": REPORT_EDITIONS, "prices": prices,
    })


@router.get("/report-engagement", response_class=HTMLResponse)
async def report_engagement_page(
    request: Request, bot_id: int = Query(0, ge=0), period: Literal["7", "30", "90", "365"] = "30",
    mode: Literal["live", "test", "unknown", "all"] | None = None,
    session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin),
):
    """Показывает администратору, как покупатели работают с упражнениями."""
    bots, bots_by_id = await bot_map(session)
    if bot_id and bot_id not in bots_by_id:
        raise HTTPException(404, "Бот не найден.")
    selected_mode = mode or ("live" if settings.is_production else "all")
    filters = {"bot_id": bot_id, "days": int(period), "mode": selected_mode, "now": datetime.now(UTC)}
    rows = await report_engagement(session, **filters)
    reading = await reading_report_engagement(session, **filters)
    first_step = await first_step_report_engagement(session, **filters)
    weekly = await weekly_report_engagement(session, **filters)
    repeats = await repeat_report_engagement(session, **filters)
    monthly = await monthly_report_engagement(session, **filters)
    year_followups = await annual_followup_engagement(session, **filters)
    solar = await solar_report_engagement(session, **filters)
    houses = await house_report_engagement(session, **filters)
    trials = await saved_trial_engagement(session, **filters)
    response = admin_template(request, "report_engagement.html", {
        "admin_username": admin_username, "bots": bots, "bot_id": bot_id,
        "period": period, "mode": selected_mode, "modes": PAYMENT_MODES, "rows": rows,
        "reading": reading, "weekly": weekly, "repeats": repeats,
        "first_step": first_step,
        "monthly": monthly, "year_followups": year_followups, "solar": solar, "houses": houses, "trials": trials,
    })
    response.headers["Cache-Control"] = "private, no-store"
    return response


@router.get("/products/{product_id}/edit", response_class=HTMLResponse)
async def product_edit_page(product_id: int, request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `product_edit_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    products = list((await session.execute(select(Product).order_by(Product.sort_order, Product.id))).scalars())
    bots, bots_by_id = await bot_map(session)
    return admin_template(request, "products.html", {"admin_username": admin_username, "products": products, "bots": bots, "bot_map": bots_by_id, "bot_id": -1, "product": product})


@router.post("/products")
async def create_product_from_form(
    request: Request,
    code: str = Form(...),
    title: str = Form(...),
    description: str = Form(""),
    price: Decimal = Form(...),
    currency: str = Form("RUB"),
    bot_id: int = Form(0),
    is_active: bool = Form(False),
    sort_order: int = Form(100),
    csrf_token: str = Form(""),
    session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `create_product_from_form` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    product = Product(code=code, title=title, description=description, price=price, currency=currency, bot_id=bot_id or None, is_active=is_active, sort_order=sort_order)
    session.add(product)
    await session.flush()
    await log_admin_action(session, admin_username=admin_username, action="create_update_product", entity_type="product", entity_id=product.id, bot_id=product.bot_id, request=request)
    await session.commit()
    add_flash(request, "Продукт создан.", "success")
    return RedirectResponse("/admin/products", status_code=303)


@router.post("/products/{product_id}")
async def update_product_from_form(
    product_id: int,
    request: Request,
    code: str = Form(...),
    title: str = Form(...),
    description: str = Form(""),
    price: Decimal = Form(...),
    currency: str = Form("RUB"),
    bot_id: int = Form(0),
    is_active: bool = Form(False),
    sort_order: int = Form(100),
    csrf_token: str = Form(""),
    session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `update_product_from_form` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    product.code = code
    product.title = title
    product.description = description
    product.price = price
    product.currency = currency
    product.bot_id = bot_id or None
    product.is_active = is_active
    product.sort_order = sort_order
    await log_admin_action(session, admin_username=admin_username, action="create_update_product", entity_type="product", entity_id=product.id, bot_id=product.bot_id, payload={"price": str(product.price)}, request=request)
    await session.commit()
    add_flash(request, "Продукт обновлён.", "success")
    return RedirectResponse("/admin/products", status_code=303)


@router.get("/payment-settings", response_class=HTMLResponse)
async def payment_settings_page(
    request: Request, bot_id: int = 0, provider: str = "",
    session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `payment_settings_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    stmt = select(BotPaymentSetting).order_by(BotPaymentSetting.bot_id, BotPaymentSetting.provider)
    if bot_id:
        stmt = stmt.where(BotPaymentSetting.bot_id == bot_id)
    payment_settings = list((await session.execute(stmt)).scalars())
    bots, bots_by_id = await bot_map(session)
    selected_bot = bots_by_id.get(bot_id) if bot_id else (bots[0] if len(bots) == 1 else None)
    if (bot_id and not selected_bot) or (provider and provider not in PAYMENT_PROVIDERS):
        raise HTTPException(status_code=404, detail="Платёжные настройки не найдены.")
    editor = availability = None
    settings_unreadable = False
    if selected_bot:
        stored = [row for row in payment_settings if row.bot_id == selected_bot.id]
        try:
            if selected_bot.status == "active":
                availability = await payment_availability(session, selected_bot, stored)
            if provider:
                editor = payment_editor(next((row for row in stored if row.provider == provider), None))
        except ValueError:
            settings_unreadable = True
    return admin_template(
        request,
        "payment_settings.html",
        {
            "admin_username": admin_username,
            "bots": bots,
            "bot_map": bots_by_id,
            "bot_id": bot_id,
            "providers": PAYMENT_PROVIDERS,
            "provider_titles": PROVIDER_TITLES,
            "provider": provider,
            "selected_bot": selected_bot,
            "availability": availability,
            "editor": editor,
            "settings_unreadable": settings_unreadable,
            "miniapp_configured": global_miniapp_configured(),
            "stars_products": {
                code: PRODUCT_TITLES[code] for code in REPORT_EDITIONS if code != "free_mini_report"
            },
            "payment_settings": payment_settings,
            "webhook_urls": {s.id: webhook_url(s.provider, s.bot_id) for s in payment_settings},
        },
    )


@router.post("/payment-settings")
async def payment_settings_upsert(request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `payment_settings_upsert` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    form = dict(await request.form())
    try:
        bot_id = int(form.get("bot_id") or 0)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Выбери бота.") from exc
    provider = str(form.get("provider") or "mock")
    is_active = checkbox(form.get("is_active"))
    if provider not in PAYMENT_PROVIDERS:
        raise HTTPException(status_code=400, detail="Unsupported payment provider")
    return_path = f"/admin/payment-settings?bot_id={bot_id}&provider={provider}#configure"
    try:
        payload = payment_settings_payload(provider, form)
    except ValueError as exc:
        add_flash(request, str(exc), "danger")
        return RedirectResponse(return_path, status_code=303)
    try:
        setting = await upsert_payment_setting(
            session, bot_id=bot_id, provider=provider, is_active=is_active, settings_payload=payload,
            webhook_secret=str(form.get("webhook_secret") or "").strip(),
            retain_star_prices=(
                provider == "telegram_stars"
                and form.get("catalog_prices") != "1"
                and not payload.get("prices_xtr")
            ),
        )
    except ValueError:
        await session.rollback()
        add_flash(request, "Сохранённые настройки недоступны. Проверь ключ шифрования приложения.", "danger")
        return RedirectResponse(return_path, status_code=303)
    await log_admin_action(session, admin_username=admin_username, action="update_payment_settings", entity_type="bot_payment_setting", entity_id=setting.id, bot_id=setting.bot_id, payload={"provider": provider, "is_active": setting.is_active}, request=request)
    await session.commit()
    add_flash(request, "Платёжные настройки сохранены.", "success")
    return RedirectResponse(return_path, status_code=303)




@router.get("/payment-settings/{setting_id}/test", response_class=HTMLResponse)
async def payment_setting_test_page(
    setting_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `payment_setting_test_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await session.get(BotPaymentSetting, setting_id)
    if setting is None:
        raise HTTPException(status_code=404, detail="Payment setting not found")
    if setting.provider == YOOMONEY:
        raise HTTPException(403, "Прямой перевод ЮMoney не поддерживает тестовые заказы.")
    if setting.provider == "crypto_pay":
        raise HTTPException(403, "Для тестового счёта выбери Crypto Pay Testnet.")
    if setting.provider == "yookassa" and decrypt_json(setting.settings_encrypted).get("test_mode", True) is not True:
        raise HTTPException(403, "Для тестового счёта выбери тестовый магазин ЮKassa.")
    bot = await get_bot_or_404(session, setting.bot_id)
    return admin_template(
        request,
        "payment_setting_test.html",
        {
            "admin_username": admin_username,
            "setting": setting,
            "bot": bot,
            "masked_settings": mask_encrypted_json(setting.settings_encrypted),
            "webhook_secret_mask": mask_encrypted_secret(setting.webhook_secret_encrypted),
            "webhook_url": webhook_url(setting.provider, setting.bot_id),
        },
    )


@router.post("/payment-settings/{setting_id}/test")
async def payment_setting_test_create(
    setting_id: int,
    request: Request,
    csrf_token: str = Form(""),
    session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `payment_setting_test_create` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    if not settings.is_dev_mode and not settings.allow_live_payment_calls:
        raise HTTPException(status_code=403, detail="Sandbox test payments are available only in dev/test mode unless live calls are explicitly enabled")
    setting = await session.get(BotPaymentSetting, setting_id)
    if setting is None:
        raise HTTPException(status_code=404, detail="Payment setting not found")
    if setting.provider == YOOMONEY:
        raise HTTPException(403, "Прямой перевод ЮMoney не поддерживает тестовые заказы.")
    if setting.provider == "crypto_pay":
        raise HTTPException(403, "Для тестового счёта выбери Crypto Pay Testnet.")
    if setting.provider == "yookassa" and decrypt_json(setting.settings_encrypted).get("test_mode", True) is not True:
        raise HTTPException(403, "Для тестового счёта выбери тестовый магазин ЮKassa.")
    bot = await get_bot_or_404(session, setting.bot_id)
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=bot.id)
    if product is None:
        product = Product(
            bot_id=None,
            code="finance_report",
            title="Финансы",
            description="Sandbox finance report",
            price=Decimal("990"),
            currency="RUB",
            is_active=True,
            sort_order=20,
        )
        session.add(product)
        await session.flush()
    sandbox_telegram_id = -(10_000_000 + setting.id)
    user = (
        await session.execute(
            select(User).where(User.bot_id == bot.id, User.telegram_id == sandbox_telegram_id)
        )
    ).scalar_one_or_none()
    if user is None:
        user = User(
            bot_id=bot.id,
            telegram_id=sandbox_telegram_id,
            username=f"sandbox_payment_{setting.provider}",
            first_name="Sandbox",
        )
        session.add(user)
        await session.flush()
    profile = BirthProfile(
        bot_id=bot.id,
        user_id=user.id,
        name="Sandbox",
        birth_date=date(1992, 8, 14),
        birth_time=time(8, 45),
        birth_city="Москва",
        timezone="Europe/Moscow",
    )
    session.add(profile)
    await session.flush()
    order = Order(
        bot_id=bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=Decimal(1) if setting.provider == "telegram_stars" else Decimal(product.price),
        currency="XTR" if setting.provider == "telegram_stars" else product.currency,
        status="awaiting_payment",
    )
    session.add(order)
    await session.flush()
    try:
        payment = await PaymentProviderManager(session).create_payment_for_setting(
            setting=setting,
            order_id=order.id,
            amount=Decimal(order.amount),
            currency=order.currency,
            description=f"Sandbox test · {product.title} · order #{order.id}",
        )
    except (ValueError, httpx.HTTPError) as exc:
        await session.rollback()
        raise HTTPException(409, "Не удалось создать тестовый счёт. Запусти проверку настроек провайдера.") from exc
    await log_admin_action(
        session,
        admin_username=admin_username,
        action="create_sandbox_payment",
        entity_type="payment",
        entity_id=payment.id,
        bot_id=bot.id,
        payload={"provider": setting.provider, "order_id": order.id},
        request=request,
    )
    await session.commit()
    add_flash(request, f"Создан sandbox/test платёж #{payment.id} для provider {setting.provider}.", "success")
    return RedirectResponse(f"/admin/payments/{payment.id}", status_code=303)


@router.post("/payment-settings/{setting_id}/check")
async def payment_setting_check(
    setting_id: int,
    request: Request,
    csrf_token: str = Form(""),
    session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `payment_setting_check` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    setting = await session.get(BotPaymentSetting, setting_id)
    if setting is None:
        raise HTTPException(status_code=404, detail="Payment setting not found")
    decrypted = decrypt_json(setting.settings_encrypted)
    issues = []
    check_result = "базовая проверка пройдена"
    if setting.provider == YOOMONEY:
        issue = wallet_issue(PaymentProviderManager(session).decrypt_setting(setting))
        if issue:
            issues.append(issue)
        check_result = "Параметры ЮMoney заполнены. Перевод и доставка уведомлений не проверялись."
    if setting.provider == "yookassa":
        test_mode = bool(decrypted.get("test_mode", True))
        if not decrypted.get("shop_id"):
            issues.append("Укажи идентификатор магазина ЮKassa")
        if not decrypted.get("secret_key"):
            issues.append("Укажи секретный ключ магазина ЮKassa")
        if not issues and yookassa_remote_enabled(test_mode):
            try:
                await YooKassaProvider().check_connection(decrypted)
                check_result = "доступ к магазину подтверждён по API ЮKassa"
            except ValueError as exc:
                issues.append(str(exc))
        elif not issues:
            check_result = "реквизиты заполнены, проверка через API выключена"
    if setting.provider == "prodamus" and not decrypted.get("payment_page_url"):
        issues.append("payment_page_url не заполнен")
    if setting.provider == "telegram_stars" and decrypted.get("currency", "XTR") != "XTR":
        issues.append("currency должен быть XTR")
    if setting.provider in CRYPTO_PAY_PROVIDERS:
        if not decrypted.get("secret_key"):
            issues.append("Ключ Crypto Pay не задан")
        else:
            provider = PaymentProviderManager(session).get_provider(setting.provider)
            assert isinstance(provider, CryptoPayProvider)
            if not provider.enabled(decrypted):
                issues.append(f"{provider.label} выключен в конфигурации сервера")
            else:
                try:
                    await provider.check_connection(decrypted)
                except ValueError as exc:
                    issues.append(str(exc))
    if not setting.webhook_secret_encrypted and setting.provider not in {"telegram_stars", "yookassa", YOOMONEY, *CRYPTO_PAY_PROVIDERS}:
        issues.append("webhook_secret не заполнен")
    await log_admin_action(
        session,
        admin_username=admin_username,
        action="check_payment_settings",
        entity_type="bot_payment_setting",
        entity_id=setting.id,
        bot_id=setting.bot_id,
        payload={"provider": setting.provider, "issues": issues, "webhook_url": webhook_url(setting.provider, setting.bot_id)},
        request=request,
    )
    await session.commit()
    add_flash(request, ", ".join(issues) if issues else check_result, "info")
    return RedirectResponse("/admin/payment-settings", status_code=303)
