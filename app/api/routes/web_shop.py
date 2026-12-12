"""Веб-витрина. Сохраняет порядок регистрации обработчиков и общие точки импорта."""

from fastapi import APIRouter

from app.api.routes import web_shop_calendar, web_shop_catalog, web_shop_orders, web_shop_practice
from app.api.routes.web_shop_base import (
    COOKIE,
    PRIVATE_HEADERS,
    SECURE_COOKIE,
    TOKEN,
    WebOrderForm,
    shop_bot,
    templates,
)

__all__ = [
    "router",
    "COOKIE",
    "PRIVATE_HEADERS",
    "SECURE_COOKIE",
    "TOKEN",
    "WebOrderForm",
    "shop_bot",
    "templates",
]

router = APIRouter(prefix="/shop", tags=["web-shop"])
router.include_router(web_shop_catalog.router)
router.include_router(web_shop_orders.router)
router.include_router(web_shop_calendar.router)
router.include_router(web_shop_practice.router)
