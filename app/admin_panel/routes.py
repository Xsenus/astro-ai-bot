"""Панель управления. Сохраняет порядок регистрации обработчиков и общие точки импорта."""

from fastapi import APIRouter

from app.admin_panel import (
    routes_dashboard,
    routes_products,
    routes_prompts,
    routes_reports,
    routes_users,
)
from app.admin_panel.routes_base import (
    PAYMENT_PROVIDERS,
    _logo_extension_from_signature,
    _safe_report_file_response,
    admin_template,
    bot_map,
    build_dashboard_counts,
    checkbox,
    demo_profile,
    demo_report_content,
    get_bot_or_404,
    list_recent,
    payment_settings_payload,
    save_logo_file,
    templates,
    upsert_payment_setting,
    webhook_url,
)

__all__ = [
    "router",
    "PAYMENT_PROVIDERS",
    "_logo_extension_from_signature",
    "_safe_report_file_response",
    "admin_template",
    "bot_map",
    "build_dashboard_counts",
    "checkbox",
    "demo_profile",
    "demo_report_content",
    "get_bot_or_404",
    "list_recent",
    "payment_settings_payload",
    "save_logo_file",
    "templates",
    "upsert_payment_setting",
    "webhook_url",
]

router = APIRouter(tags=["admin-panel"])
router.include_router(routes_dashboard.router, prefix="/admin")
router.include_router(routes_products.router, prefix="/admin")
router.include_router(routes_prompts.router, prefix="/admin")
router.include_router(routes_users.router, prefix="/admin")
router.include_router(routes_reports.router, prefix="/admin")
