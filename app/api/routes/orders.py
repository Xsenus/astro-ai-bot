"""Русский комментарий: модуль `app/api/routes/orders.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models.birth_profile import BirthProfile
from app.models.user import User
from app.services.admin.auth import require_admin
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.schemas.orders import OrderCreate, OrderRead
from app.services.astro.solar_options import SOLAR_PRODUCTS
from app.services.reports.catalog import validate_birth_input_for_product
from app.config import settings

router = APIRouter(prefix="/orders", tags=["orders"], dependencies=[Depends(require_admin)])


@router.get("", response_model=list[OrderRead])
async def list_orders(
    bot_id: int | None = None,
    order_status: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    """Русский комментарий: функция `list_orders` в `app/api/routes/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return await OrderRepository(session).list(bot_id=bot_id, status=order_status)


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def create_order(payload: OrderCreate, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `create_order` в `app/api/routes/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    product = await ProductRepository(session).get(payload.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if product.bot_id not in (None, payload.bot_id):
        raise HTTPException(status_code=400, detail="Product does not belong to this bot")
    user = await session.get(User, payload.user_id)
    if not user or user.bot_id != payload.bot_id:
        raise HTTPException(status_code=400, detail="User does not belong to this bot")
    solar_options = None
    if payload.birth_profile_id is not None:
        profile = await session.get(BirthProfile, payload.birth_profile_id)
        if not profile or profile.bot_id != payload.bot_id or profile.user_id != payload.user_id:
            raise HTTPException(status_code=400, detail="Birth profile does not belong to this user/bot")
        if settings.astro_ephemeris_enabled and product.code in SOLAR_PRODUCTS:
            try:
                solar_options = await asyncio.to_thread(validate_birth_input_for_product, product.code, profile)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
    elif settings.astro_ephemeris_enabled and product.code in SOLAR_PRODUCTS:
        raise HTTPException(422, "Для заказа соляра выбери анкету рождения.")
    order = await OrderRepository(session).create(
        bot_id=payload.bot_id,
        user_id=payload.user_id,
        product_id=payload.product_id,
        birth_profile_id=payload.birth_profile_id,
        amount=product.price,
        currency=product.currency,
        solar_options=solar_options,
    )
    await session.commit()
    return order
