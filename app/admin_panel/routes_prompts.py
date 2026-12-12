"""Редактирование промптов, настроек отчётов и проверка генерации."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin_panel.routes_base import (
    admin_template,
    bot_map,
    checkbox,
    demo_profile,
    save_logo_file,
)
from app.config import settings
from app.database import get_session
from app.models.bot import BotPaymentSetting, BotReportSetting
from app.models.prompt import Prompt
from app.services.admin.auth import add_flash, require_admin, require_csrf
from app.services.admin.logger import log_admin_action
from app.services.admin.secrets import mask_encrypted_json
from app.services.ai.mock_provider import PRODUCT_TITLES, MockAIProvider
from app.services.ai.openai_provider import OpenAIProvider
from app.services.prompts.service import PRODUCT_CODES as PROMPT_CODES
from app.services.prompts.service import PromptService
from app.services.reports.themes import COVER_THEMES
from app.services.settings.report_settings import ReportSettingsService

router = APIRouter()


@router.get("/prompts", response_class=HTMLResponse)
async def prompts_page(request: Request, bot_id: int = -1, code: str = "", session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `prompts_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    stmt = select(Prompt).order_by(Prompt.code, Prompt.bot_id, Prompt.created_at.desc(), Prompt.version)
    if bot_id >= 0:
        stmt = stmt.where(Prompt.bot_id == (None if bot_id == 0 else bot_id))
    if code:
        stmt = stmt.where(Prompt.code == code)
    prompts = list((await session.execute(stmt)).scalars())
    bots, bots_by_id = await bot_map(session)
    return admin_template(request, "prompts.html", {"admin_username": admin_username, "prompts": prompts, "bots": bots, "bot_map": bots_by_id, "bot_id": bot_id, "code": code, "prompt_codes": PROMPT_CODES, "prompt": None})


@router.get("/prompts/{prompt_id}/edit", response_class=HTMLResponse)
async def prompt_edit_page(prompt_id: int, request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `prompt_edit_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    prompt = await session.get(Prompt, prompt_id)
    if prompt is None:
        raise HTTPException(status_code=404, detail="Prompt not found")
    prompts = list((await session.execute(select(Prompt).order_by(Prompt.code, Prompt.version))).scalars())
    bots, bots_by_id = await bot_map(session)
    return admin_template(request, "prompts.html", {"admin_username": admin_username, "prompts": prompts, "bots": bots, "bot_map": bots_by_id, "bot_id": -1, "code": "", "prompt_codes": PROMPT_CODES, "prompt": prompt})


@router.post("/prompts")
async def create_prompt_from_form(request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `create_prompt_from_form` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    form = await request.form()
    prompt = await PromptService(session).create_version(
        bot_id=int(form.get("bot_id") or 0) or None,
        code=str(form.get("code") or ""),
        version=str(form.get("version") or "v1"),
        system_prompt=str(form.get("system_prompt") or ""),
        user_prompt_template=str(form.get("user_prompt_template") or ""),
        safety_rules=str(form.get("safety_rules") or ""),
        output_structure=str(form.get("output_structure") or ""),
        is_active=checkbox(form.get("is_active")),
    )
    await log_admin_action(session, admin_username=admin_username, action="create_update_prompt", entity_type="prompt", entity_id=prompt.id, bot_id=prompt.bot_id, request=request)
    await session.commit()
    add_flash(request, "Версия промпта создана.", "success")
    return RedirectResponse("/admin/prompts", status_code=303)


@router.post("/prompts/{prompt_id}")
async def update_prompt_from_form(prompt_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `update_prompt_from_form` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    form = await request.form()
    prompt = await PromptService(session).update_prompt(
        prompt_id,
        bot_id=int(form.get("bot_id") or 0) or None,
        code=str(form.get("code") or ""),
        version=str(form.get("version") or "v1"),
        system_prompt=str(form.get("system_prompt") or ""),
        user_prompt_template=str(form.get("user_prompt_template") or ""),
        safety_rules=str(form.get("safety_rules") or ""),
        output_structure=str(form.get("output_structure") or ""),
        is_active=checkbox(form.get("is_active")),
    )
    await log_admin_action(session, admin_username=admin_username, action="create_update_prompt", entity_type="prompt", entity_id=prompt.id, bot_id=prompt.bot_id, request=request)
    await session.commit()
    add_flash(request, "Промпт обновлён.", "success")
    return RedirectResponse("/admin/prompts", status_code=303)


@router.post("/prompts/{prompt_id}/activate")
async def activate_prompt(prompt_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `activate_prompt` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    prompt = await PromptService(session).activate(prompt_id)
    await log_admin_action(session, admin_username=admin_username, action="activate_prompt_version", entity_type="prompt", entity_id=prompt.id, bot_id=prompt.bot_id, request=request)
    await session.commit()
    add_flash(request, "Активная версия промпта переключена.", "success")
    return RedirectResponse("/admin/prompts", status_code=303)


@router.post("/prompts/{prompt_id}/deactivate")
async def deactivate_prompt(prompt_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `deactivate_prompt` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    prompt = await PromptService(session).deactivate(prompt_id)
    await log_admin_action(session, admin_username=admin_username, action="deactivate_prompt_version", entity_type="prompt", entity_id=prompt.id, bot_id=prompt.bot_id, request=request)
    await session.commit()
    add_flash(request, "Промпт деактивирован.", "success")
    return RedirectResponse("/admin/prompts", status_code=303)


@router.post("/prompts/{prompt_id}/copy-to-bot")
async def copy_prompt_to_bot(prompt_id: int, request: Request, target_bot_id: int = Form(...), csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `copy_prompt_to_bot` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    prompt = await PromptService(session).copy_global_to_bot(prompt_id=prompt_id, target_bot_id=target_bot_id)
    await log_admin_action(session, admin_username=admin_username, action="copy_prompt_to_bot", entity_type="prompt", entity_id=prompt.id, bot_id=prompt.bot_id, request=request)
    await session.commit()
    add_flash(request, "Global prompt скопирован в bot-specific версию.", "success")
    return RedirectResponse("/admin/prompts", status_code=303)


@router.get("/prompts/{prompt_id}/preview", response_class=HTMLResponse)
async def prompt_preview(prompt_id: int, request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `prompt_preview` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    prompt = await session.get(Prompt, prompt_id)
    if prompt is None:
        raise HTTPException(status_code=404, detail="Prompt not found")
    values = {
        "name": "Анна",
        "birth_profile": "14.08.1992, 08:45, Москва",
        "product_title": PRODUCT_TITLES.get(prompt.code, prompt.code),
        "product_code": prompt.code,
        "language": "ru",
        "astro_json": '{"sun_sign":"Лев","moon_sign":"Рыбы","ascendant":"Весы"}',
        "report_style": '{"tone":"мягкий уверенный"}',
        "disclaimers": "Не заменяет консультации специалистов.",
        "safety_rules": prompt.safety_rules or "без фатализма",
        "output_structure": prompt.output_structure or "разделы отчёта",
    }
    rendered = PromptService(session).render_user_prompt(prompt.user_prompt_template, values)
    return admin_template(request, "prompt_test.html", {"admin_username": admin_username, "prompt": prompt, "rendered_prompt": rendered, "generated_text": None})


@router.post("/prompts/{prompt_id}/test-generate", response_class=HTMLResponse)
async def prompt_test_generate(prompt_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `prompt_test_generate` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    prompt = await session.get(Prompt, prompt_id)
    if prompt is None:
        raise HTTPException(status_code=404, detail="Prompt not found")
    values = {
        "name": "Анна",
        "birth_profile": "14.08.1992, 08:45, Москва",
        "product_title": PRODUCT_TITLES.get(prompt.code, prompt.code),
        "product_code": prompt.code,
        "language": "ru",
        "astro_json": '{"sun_sign":"Лев","moon_sign":"Рыбы","ascendant":"Весы"}',
        "report_style": '{"tone":"мягкий уверенный"}',
        "disclaimers": "Не заменяет консультации специалистов.",
        "safety_rules": prompt.safety_rules or "без фатализма",
        "output_structure": prompt.output_structure or "разделы отчёта",
    }
    rendered = PromptService(session).render_user_prompt(prompt.user_prompt_template, values)
    result = await MockAIProvider().generate_text(prompt.system_prompt, rendered, metadata={"product_code": prompt.code, "context": {"profile": demo_profile(), "astro": {"sun_sign": "Лев", "moon_sign": "Рыбы", "ascendant": "Весы"}}})
    await log_admin_action(session, admin_username=admin_username, action="test_prompt_generation", entity_type="prompt", entity_id=prompt.id, bot_id=prompt.bot_id, payload={"provider": result.provider, "model": result.model}, request=request)
    await session.commit()
    return admin_template(request, "prompt_test.html", {"admin_username": admin_username, "prompt": prompt, "rendered_prompt": rendered, "generated_text": result.content_text})


@router.get("/report-settings", response_class=HTMLResponse)
async def report_settings_page(request: Request, bot_id: int = 0, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `report_settings_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bots, bots_by_id = await bot_map(session)
    selected_bot_id = bot_id or (bots[0].id if bots else 0)
    setting = await ReportSettingsService(session).get_or_create(selected_bot_id) if selected_bot_id else None
    all_settings = list((await session.execute(select(BotReportSetting).order_by(BotReportSetting.bot_id))).scalars())
    return admin_template(request, "report_settings.html", {"admin_username": admin_username, "bots": bots, "bot_map": bots_by_id, "bot_id": selected_bot_id, "setting": setting, "all_settings": all_settings, "cover_themes": COVER_THEMES})


@router.post("/report-settings")
async def report_settings_update(
    request: Request,
    bot_id: int = Form(...),
    pdf_theme: str = Form("cosmic_luxury"),
    primary_color: str = Form("#7C3AED"),
    secondary_color: str = Form("#F5D0FE"),
    logo_file_path: str = Form(""),
    footer_text: str = Form(""),
    disclaimer_text: str = Form(""),
    cover_title: str = Form(""),
    cover_subtitle: str = Form(""),
    contact_text: str = Form(""),
    support_url: str = Form(""),
    csrf_token: str = Form(""),
    logo_file: UploadFile | None = File(None),
    session: AsyncSession = Depends(get_session),
    admin_username: str = Depends(require_admin),
):
    """Русский комментарий: функция `report_settings_update` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    setting = await ReportSettingsService(session).get_or_create(bot_id)
    uploaded_logo = await save_logo_file(bot_id, logo_file)
    setting.pdf_theme = pdf_theme
    setting.primary_color = primary_color
    setting.secondary_color = secondary_color
    setting.logo_file_path = uploaded_logo or logo_file_path or None
    setting.footer_text = footer_text or None
    setting.disclaimer_text = disclaimer_text or None
    setting.cover_title = cover_title or None
    setting.cover_subtitle = cover_subtitle or None
    setting.contact_text = contact_text or None
    setting.support_url = support_url or None
    await log_admin_action(session, admin_username=admin_username, action="update_report_settings", entity_type="bot_report_setting", entity_id=setting.id, bot_id=setting.bot_id, request=request)
    await session.commit()
    add_flash(request, "PDF/report branding обновлён.", "success")
    return RedirectResponse(f"/admin/report-settings?bot_id={bot_id}", status_code=303)


@router.get("/ai", response_class=HTMLResponse)
async def ai_page(request: Request, result: str = "", session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `ai_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return admin_template(
        request,
        "ai.html",
        {
            "admin_username": admin_username,
            "provider": settings.ai_provider,
            "model": settings.openai_model if settings.ai_provider == "openai" else "mock-astro-quality-v2",
            "live_allowed": settings.allow_live_ai_calls,
            "timeout": settings.openai_timeout_seconds,
            "max_input_tokens": settings.ai_max_input_tokens,
            "max_output_tokens": settings.ai_max_output_tokens,
            "temperature": settings.ai_report_temperature,
            "cost_tracking": settings.ai_cost_tracking_enabled,
            "result": result,
        },
    )


@router.post("/ai/test", response_class=HTMLResponse)
async def ai_test_generation(request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `ai_test_generation` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    provider = OpenAIProvider() if settings.ai_provider == "openai" else MockAIProvider()
    result = await provider.generate_text(
        "Ты — безопасный AI для теста админки ASTRO AI.",
        "Создай короткий тестовый mini report для Анны без live-вызовов, если они выключены.",
        metadata={"product_code": "free_mini_report", "context": {"profile": demo_profile(), "astro": {"sun_sign": "Лев", "moon_sign": "Рыбы", "ascendant": "Весы"}}},
    )
    await log_admin_action(session, admin_username=admin_username, action="test_ai_generation", payload={"provider": result.provider, "model": result.model, "live_allowed": settings.allow_live_ai_calls}, request=request)
    await session.commit()
    return await ai_page(request, result=result.content_text, session=session, admin_username=admin_username)


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `settings_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bots, _ = await bot_map(session)
    payment_settings = list((await session.execute(select(BotPaymentSetting).order_by(BotPaymentSetting.bot_id, BotPaymentSetting.provider))).scalars())
    report_settings = list((await session.execute(select(BotReportSetting).order_by(BotReportSetting.bot_id))).scalars())
    return admin_template(request, "settings.html", {"admin_username": admin_username, "bots": bots, "payment_settings": payment_settings, "report_settings": report_settings, "settings_masks": {s.id: mask_encrypted_json(s.settings_encrypted) for s in payment_settings}})
