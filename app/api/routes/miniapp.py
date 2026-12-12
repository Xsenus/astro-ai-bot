"""Telegram Mini App. Сохраняет порядок регистрации обработчиков и общие точки импорта."""

from fastapi import APIRouter

from app.api.routes import (
    miniapp_account,
    miniapp_catalog,
    miniapp_checkout,
    miniapp_journal,
    miniapp_practice,
    miniapp_reading,
    miniapp_trials,
)
from app.api.routes.miniapp_base import (
    ASSETS,
    JOURNAL_PAGE_SIZE,
    MONTH_PATTERN,
    OBSERVATION_MINUTE_PATTERN,
    PRIVATE_HEADERS,
    SKY_DATE_PATTERN,
    account_profile,
    account_report,
    current_user,
    get_miniapp_bot,
    get_telegram_user,
    owned_miniapp_profile,
    verify_init_data,
)

__all__ = [
    "router",
    "ASSETS",
    "JOURNAL_PAGE_SIZE",
    "MONTH_PATTERN",
    "OBSERVATION_MINUTE_PATTERN",
    "PRIVATE_HEADERS",
    "SKY_DATE_PATTERN",
    "account_profile",
    "account_report",
    "current_user",
    "get_miniapp_bot",
    "get_telegram_user",
    "owned_miniapp_profile",
    "verify_init_data",
]

router = APIRouter(prefix="/miniapp", tags=["miniapp"])
router.include_router(miniapp_catalog.router)
router.include_router(miniapp_account.router)
router.include_router(miniapp_trials.router)
router.include_router(miniapp_journal.router)
router.include_router(miniapp_checkout.router)
router.include_router(miniapp_reading.router)
router.include_router(miniapp_practice.router)
