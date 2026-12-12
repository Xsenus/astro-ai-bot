"""Вход в панель управления, сводка и настройки ботов."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.admin_panel.payment_setup import payment_availability
from app.admin_panel.routes_base import (
    admin_template,
    bot_map,
    build_dashboard_counts,
    get_bot_or_404,
    list_recent,
)
from app.config import settings
from app.database import get_session
from app.services.bots.appearance import THEMES, interface_theme, save_theme
from app.models.bot import Bot, BotPaymentSetting, BotReportSetting
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.report import Report
from app.services.admin.auth import (
    add_flash,
    login_admin,
    logout_admin,
    require_admin,
    require_csrf,
    verify_admin_credentials,
)
from app.services.admin.delivery_queue import DELIVERY_STAGES, delivery_queue, worker_status
from app.services.admin.logger import log_admin_action
from app.services.admin.secrets import encrypt_json, mask_encrypted_json, mask_encrypted_secret
from app.services.bots.telegram_settings import build_telegram_runtime_info, set_bot_webhook_secret
from app.services.bots.token_crypto import TokenCrypto
from app.services.reports.practice_links import miniapp_orders_url
from app.services.settings.report_settings import ReportSettingsService
from app.services.telegram_delivery import TelegramDeliveryService

router = APIRouter()


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Русский комментарий: функция `login_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return admin_template(request, "login.html", {"admin_username": None})


@router.post("/login")
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(""),
    session: AsyncSession = Depends(get_session),
):
    """Русский комментарий: функция `login_submit` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    if not verify_admin_credentials(username, password):
        add_flash(request, "Неверный логин или пароль.", "danger")
        return RedirectResponse("/admin/login", status_code=303)
    login_admin(request, username)
    await log_admin_action(session, admin_username=username, action="login", request=request)
    await session.commit()
    add_flash(request, "Вход выполнен.", "success")
    return RedirectResponse("/admin", status_code=303)


@router.post("/logout")
async def logout_submit(
    request: Request,
    csrf_token: str = Form(""),
    session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `logout_submit` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    await log_admin_action(session, admin_username=admin_username, action="logout", request=request)
    await session.commit()
    logout_admin(request)
    return RedirectResponse("/admin/login", status_code=303)


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    bot_id: int = 0,
    session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `dashboard` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bots, _ = await bot_map(session)
    return admin_template(
        request,
        "dashboard.html",
        {
            "admin_username": admin_username,
            "bots": bots,
            "bot_id": bot_id,
            "counts": await build_dashboard_counts(session, bot_id),
            "recent_orders": await list_recent(session, Order, bot_id),
            "recent_payments": await list_recent(session, Payment, bot_id),
            "recent_reports": await list_recent(session, Report, bot_id),
        },
    )


@router.get("/delivery", response_class=HTMLResponse)
async def delivery_page(
    request: Request, bot_id: int = Query(0, ge=0, le=2_147_483_647), stage: str = "",
    before: int | None = Query(None, ge=1, le=2_147_483_647),
    session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin),
):
    """Показывает оператору причину задержки оплаченного отчёта и состояние обработчиков."""
    bots, by_id = await bot_map(session)
    bot = by_id.get(bot_id) if bot_id else next((row for row in bots if row.status == "active"), bots[0] if bots else None)
    if bot_id and bot is None:
        raise HTTPException(404, "Бот не найден.")
    if stage and stage not in DELIVERY_STAGES:
        raise HTTPException(422, "Выберите этап из списка.")
    queue = methods = public_miniapp = None
    configuration_unreadable = False
    if bot:
        queue = await delivery_queue(session, bot.id, stage=stage, before=before)
        public_miniapp = miniapp_orders_url(bot.id)
        if bot.status == "active":
            rows = list(await session.scalars(select(BotPaymentSetting).where(BotPaymentSetting.bot_id == bot.id)))
            try:
                methods = await payment_availability(session, bot, rows)
            except ValueError:
                configuration_unreadable = True
    tasks = getattr(request.app.state, "delivery_workers", {})
    manager = getattr(request.app.state, "bot_manager", None)
    polling = bool(bot and manager and manager.polling_active(bot.id))
    response = admin_template(request, "delivery.html", {
        "admin_username": admin_username, "bots": bots, "bot": bot, "stage": stage,
        "stages": DELIVERY_STAGES, "queue": queue, "methods": methods,
        "configuration_unreadable": configuration_unreadable, "public_miniapp": public_miniapp, "polling": polling,
        "recovery_worker": worker_status(tasks.get("recovery"), configured=settings.paid_report_recovery_enabled and settings.app_env != "test"),
        "delivery_worker": worker_status(tasks.get("telegram_pdf"), configured=settings.telegram_delivery_enabled and settings.allow_live_telegram_calls),
    })
    response.headers["Cache-Control"] = "private, no-store"
    return response


@router.get("/bots", response_class=HTMLResponse)
async def bots_page(request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `bots_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    result = await session.execute(select(Bot).options(selectinload(Bot.payment_settings), selectinload(Bot.report_settings)).order_by(Bot.id))
    bots = list(result.scalars())
    runtime_infos = {bot.id: await build_telegram_runtime_info(session, bot) for bot in bots}
    return admin_template(request, "bots.html", {"admin_username": admin_username, "bots": bots, "runtime_infos": runtime_infos})


@router.get("/bots/new", response_class=HTMLResponse)
async def bot_form_new(request: Request, admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `bot_form_new` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return admin_template(request, "bot_form.html", {"admin_username": admin_username, "bot": None, "token_mask": "—"})


@router.get("/bots/{bot_id}/edit", response_class=HTMLResponse)
async def bot_form_edit(bot_id: int, request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `bot_form_edit` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = await get_bot_or_404(session, bot_id)
    return admin_template(
        request,
        "bot_form.html",
        {"admin_username": admin_username, "bot": bot, "token_mask": mask_encrypted_secret(bot.telegram_token_encrypted),
         "themes": THEMES, "current_theme": await interface_theme(session, bot.id)},
    )


@router.post("/bots/{bot_id}/appearance")
async def update_appearance(
    bot_id: int, request: Request, theme: str = Form(...), csrf_token: str = Form(""),
    session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin),
):
    """Применяет тему без отправки токена и других полей общей формы."""
    require_csrf(request, csrf_token)
    bot = await get_bot_or_404(session, bot_id)
    if theme not in THEMES:
        raise HTTPException(422, "Выбери оформление из списка.")
    await save_theme(session, bot.id, theme)
    await log_admin_action(session, admin_username=admin_username, action="update_interface_theme",
                           entity_type="bot", entity_id=bot.id, bot_id=bot.id,
                           payload={"theme": theme}, request=request)
    await session.commit()
    add_flash(request, f"Оформление «{THEMES[theme].title}» сохранено.", "success")
    return RedirectResponse(f"/admin/bots/{bot.id}/edit#appearance", status_code=303)


@router.get("/bots/{bot_id}", response_class=HTMLResponse)
async def bot_detail(bot_id: int, request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `bot_detail` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = await get_bot_or_404(session, bot_id)
    payment_settings = list((await session.execute(select(BotPaymentSetting).where(BotPaymentSetting.bot_id == bot_id))).scalars())
    report_setting = await ReportSettingsService(session).get_or_create(bot_id)
    products = list((await session.execute(select(Product).where(Product.bot_id == bot_id).order_by(Product.sort_order, Product.id))).scalars())
    return admin_template(
        request,
        "bot_detail.html",
        {
            "admin_username": admin_username,
            "bot": bot,
            "token_mask": mask_encrypted_secret(bot.telegram_token_encrypted),
            "payment_settings": payment_settings,
            "payment_masks": {s.id: mask_encrypted_json(s.settings_encrypted) for s in payment_settings},
            "report_setting": report_setting,
            "products": products,
            "runtime_info": await build_telegram_runtime_info(session, bot),
        },
    )


@router.get("/bots/{bot_id}/telegram", response_class=HTMLResponse)
async def bot_telegram_page(bot_id: int, request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `bot_telegram_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = await get_bot_or_404(session, bot_id)
    runtime_info = await build_telegram_runtime_info(session, bot)
    recommended_set_webhook = (
        f"curl -X POST https://api.telegram.org/bot<masked-token>/setWebhook "
        f"-d url={runtime_info.webhook_url_with_secret}"
    )
    return admin_template(
        request,
        "bot_telegram.html",
        {
            "admin_username": admin_username,
            "bot": bot,
            "runtime_info": runtime_info,
            "recommended_set_webhook": recommended_set_webhook,
        },
    )


@router.post("/bots/{bot_id}/telegram/generate-secret")
async def generate_bot_webhook_secret(bot_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `generate_bot_webhook_secret` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    bot = await get_bot_or_404(session, bot_id)
    await set_bot_webhook_secret(session, bot_id=bot.id)
    await log_admin_action(session, admin_username=admin_username, action="generate_telegram_webhook_secret", entity_type="bot", entity_id=bot.id, bot_id=bot.id, request=request)
    await session.commit()
    add_flash(request, "Новый Telegram webhook secret сгенерирован и сохранён masked/encrypted.", "success")
    return RedirectResponse(f"/admin/bots/{bot.id}/telegram", status_code=303)


@router.post("/bots/{bot_id}/telegram/check")
async def check_bot_telegram_runtime(bot_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `check_bot_telegram_runtime` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    bot = await get_bot_or_404(session, bot_id)
    runtime_info = await build_telegram_runtime_info(session, bot)
    issues = []
    if not runtime_info.has_token:
        issues.append("token missing")
    if runtime_info.webhook_secret_mask == "not set":
        issues.append("webhook secret missing")
    if settings.bot_polling_enabled and not settings.allow_live_telegram_calls:
        issues.append("polling requested but live Telegram calls disabled")
    await log_admin_action(session, admin_username=admin_username, action="check_telegram_runtime", entity_type="bot", entity_id=bot.id, bot_id=bot.id, payload={"issues": issues, "runtime_status": runtime_info.runtime_status}, request=request)
    await session.commit()
    add_flash(request, "Telegram runtime check: " + (", ".join(issues) if issues else "safe config looks OK"), "info")
    return RedirectResponse(f"/admin/bots/{bot.id}/telegram", status_code=303)


@router.post("/bots/{bot_id}/telegram/simulate-message")
async def simulate_bot_message_delivery(bot_id: int, request: Request, telegram_id: int = Form(900000001), text: str = Form("Тестовое сообщение от ASTRO AI"), csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `simulate_bot_message_delivery` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    bot = await get_bot_or_404(session, bot_id)
    result = await TelegramDeliveryService(session).send_message(bot_id=bot.id, telegram_id=telegram_id, text=text)
    await log_admin_action(session, admin_username=admin_username, action="simulate_telegram_message", entity_type="bot", entity_id=bot.id, bot_id=bot.id, payload={"telegram_id": telegram_id, "ok": result.ok, "simulated": result.simulated}, request=request)
    await session.commit()
    add_flash(request, f"Message delivery result: {result.message} (simulated={result.simulated})", "success" if result.ok else "warning")
    return RedirectResponse(f"/admin/bots/{bot.id}/telegram", status_code=303)


@router.post("/bots/{bot_id}/telegram/simulate-pdf")
async def simulate_bot_pdf_delivery(bot_id: int, request: Request, telegram_id: int = Form(900000001), csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `simulate_bot_pdf_delivery` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    bot = await get_bot_or_404(session, bot_id)
    pdf_path = settings.reports_storage_path / f"admin_telegram_test_bot_{bot.id}.pdf"
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    if not pdf_path.exists():
        pdf_path.write_bytes(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
    result = await TelegramDeliveryService(session).send_document(bot_id=bot.id, telegram_id=telegram_id, file_path=pdf_path, caption="Тестовая PDF-доставка ASTRO AI")
    await log_admin_action(session, admin_username=admin_username, action="simulate_telegram_pdf", entity_type="bot", entity_id=bot.id, bot_id=bot.id, payload={"telegram_id": telegram_id, "ok": result.ok, "simulated": result.simulated}, request=request)
    await session.commit()
    add_flash(request, f"PDF delivery result: {result.message} (simulated={result.simulated})", "success" if result.ok else "warning")
    return RedirectResponse(f"/admin/bots/{bot.id}/telegram", status_code=303)


@router.post("/bots")
async def create_bot_from_form(
    request: Request,
    name: str = Form(...),
    slug: str = Form(...),
    telegram_token: str = Form(""),
    telegram_username: str = Form(""),
    status: str = Form("inactive"),
    default_language: str = Form("ru"),
    brand_name: str = Form("ASTRO AI"),
    brand_primary_color: str = Form("#7C3AED"),
    brand_secondary_color: str = Form("#F5D0FE"),
    support_url: str = Form(""),
    welcome_text: str = Form(""),
    privacy_url: str = Form(""),
    terms_url: str = Form(""),
    csrf_token: str = Form(""),
    session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `create_bot_from_form` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    bot = Bot(
        name=name,
        slug=slug,
        telegram_token_encrypted=TokenCrypto().encrypt(telegram_token) if telegram_token else None,
        telegram_username=telegram_username or None,
        status=status,
        default_language=default_language or "ru",
        brand_name=brand_name,
        brand_primary_color=brand_primary_color,
        brand_secondary_color=brand_secondary_color,
        support_url=support_url or None,
        welcome_text=welcome_text or None,
        privacy_url=privacy_url or None,
        terms_url=terms_url or None,
    )
    session.add(bot)
    await session.flush()
    session.add(BotPaymentSetting(bot_id=bot.id, provider="mock", is_active=True, settings_encrypted=encrypt_json({"enabled": True, "success_mode": "manual", "base_url": settings.base_url})))
    session.add(
        BotReportSetting(
            bot_id=bot.id,
            pdf_theme="cosmic_luxury",
            primary_color=brand_primary_color,
            secondary_color=brand_secondary_color,
            footer_text=f"© {brand_name}. Персональный отчёт.",
            disclaimer_text="Отчёт носит информационно-развлекательный характер и не заменяет консультации специалистов.",
            cover_title="Персональный астрологический отчёт",
            cover_subtitle="Индивидуальная карта смыслов, фокусов и практических рекомендаций.",
            contact_text=support_url or "Поддержка доступна в Telegram-боте.",
            support_url=support_url or None,
        )
    )
    await log_admin_action(session, admin_username=admin_username, action="create_bot", entity_type="bot", entity_id=bot.id, bot_id=bot.id, request=request)
    await session.commit()
    add_flash(request, f"Бот {bot.name} создан.", "success")
    return RedirectResponse("/admin/bots", status_code=303)


@router.post("/bots/{bot_id}")
async def update_bot_from_form(
    bot_id: int,
    request: Request,
    name: str = Form(...),
    slug: str = Form(...),
    telegram_token: str = Form(""),
    telegram_username: str = Form(""),
    status: str = Form("inactive"),
    default_language: str = Form("ru"),
    brand_name: str = Form("ASTRO AI"),
    brand_primary_color: str = Form("#7C3AED"),
    brand_secondary_color: str = Form("#F5D0FE"),
    logo_file_path: str = Form(""),
    support_url: str = Form(""),
    welcome_text: str = Form(""),
    privacy_url: str = Form(""),
    terms_url: str = Form(""),
    csrf_token: str = Form(""),
    session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `update_bot_from_form` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    bot = await get_bot_or_404(session, bot_id)
    bot.name = name
    bot.slug = slug
    if telegram_token and not telegram_token.startswith("••"):
        bot.telegram_token_encrypted = TokenCrypto().encrypt(telegram_token)
    bot.telegram_username = telegram_username or None
    bot.status = status
    bot.default_language = default_language or "ru"
    bot.brand_name = brand_name
    bot.brand_primary_color = brand_primary_color
    bot.brand_secondary_color = brand_secondary_color
    bot.logo_file_path = logo_file_path or None
    bot.support_url = support_url or None
    bot.welcome_text = welcome_text or None
    bot.privacy_url = privacy_url or None
    bot.terms_url = terms_url or None
    await log_admin_action(session, admin_username=admin_username, action="update_bot", entity_type="bot", entity_id=bot.id, bot_id=bot.id, request=request)
    await session.commit()
    add_flash(request, f"Бот {bot.name} обновлён. Настройки сохранены.", "success")
    return RedirectResponse(f"/admin/bots/{bot.id}", status_code=303)


@router.post("/bots/{bot_id}/toggle")
async def toggle_bot(bot_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `toggle_bot` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    bot = await get_bot_or_404(session, bot_id)
    bot.status = "inactive" if bot.status == "active" else "active"
    await log_admin_action(session, admin_username=admin_username, action="enable_disable_bot", entity_type="bot", entity_id=bot.id, bot_id=bot.id, payload={"status": bot.status}, request=request)
    await session.commit()
    add_flash(request, f"Статус бота изменён на {bot.status}.", "success")
    return RedirectResponse("/admin/bots", status_code=303)


@router.post("/bots/{bot_id}/check")
async def check_bot_settings(bot_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `check_bot_settings` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    bot = await get_bot_or_404(session, bot_id)
    issues = []
    if not bot.telegram_username:
        issues.append("не указан username")
    if not bot.telegram_token_encrypted:
        issues.append("не указан Telegram token")
    message = "MVP-проверка настроек: " + (", ".join(issues) if issues else "базовые поля заполнены")
    await log_admin_action(session, admin_username=admin_username, action="check_bot_settings", entity_type="bot", entity_id=bot.id, bot_id=bot.id, payload={"issues": issues}, request=request)
    await session.commit()
    add_flash(request, message, "info")
    return RedirectResponse(f"/admin/bots/{bot.id}", status_code=303)
