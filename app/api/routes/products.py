"""Русский комментарий: модуль `app/api/routes/products.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.services.admin.auth import require_admin
from app.models.product import Product
from app.repositories.products import ProductRepository
from app.schemas.products import ProductCreate, ProductRead

router = APIRouter(prefix="/products", tags=["products"], dependencies=[Depends(require_admin)])


@router.get("", response_model=list[ProductRead])
async def list_products(bot_id: int | None = None, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `list_products` в `app/api/routes/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return await ProductRepository(session).list_for_bot(bot_id=bot_id, only_active=False)


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
async def create_product(payload: ProductCreate, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `create_product` в `app/api/routes/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    product = Product(**payload.model_dump())
    await ProductRepository(session).create(product)
    await session.commit()
    return product
