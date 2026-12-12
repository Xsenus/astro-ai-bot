"""Русский комментарий: модуль `app/repositories/products.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from sqlalchemy import case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import Product


class ProductRepository:
    """Русский комментарий: класс `ProductRepository` в `app/repositories/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/repositories/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def get(self, product_id: int) -> Product | None:
        """Русский комментарий: функция `get` в `app/repositories/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.session.get(Product, product_id)

    async def get_by_code(self, *, code: str, bot_id: int | None = None) -> Product | None:
        """Русский комментарий: функция `get_by_code` в `app/repositories/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        stmt = select(Product).where(Product.code == code)
        if bot_id is None:
            stmt = stmt.where(Product.bot_id.is_(None))
        else:
            stmt = stmt.where(or_(Product.bot_id == bot_id, Product.bot_id.is_(None))).order_by(
                case((Product.bot_id == bot_id, 0), else_=1),
                Product.id,
            )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_for_bot(self, bot_id: int | None = None, only_active: bool = True, include_free: bool = True) -> list[Product]:
        """Русский комментарий: функция `list_for_bot` в `app/repositories/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        stmt = select(Product)
        if bot_id is not None:
            stmt = stmt.where(or_(Product.bot_id == bot_id, Product.bot_id.is_(None)))
        else:
            stmt = stmt.where(Product.bot_id.is_(None))
        if only_active:
            stmt = stmt.where(Product.is_active.is_(True))
        if not include_free:
            stmt = stmt.where(Product.price > 0)
        stmt = stmt.order_by(Product.sort_order, Product.id)
        result = await self.session.execute(stmt)
        products = list(result.scalars())
        if bot_id is None:
            return products

        # Bot-specific product with the same code overrides the global one; this
        # prevents duplicated buttons when a bot has custom pricing/title.
        by_code: dict[str, Product] = {}
        for product in products:
            existing = by_code.get(product.code)
            if existing is None or (existing.bot_id is None and product.bot_id == bot_id):
                by_code[product.code] = product
        return sorted(by_code.values(), key=lambda item: (item.sort_order, item.id))

    async def create(self, product: Product) -> Product:
        """Русский комментарий: функция `create` в `app/repositories/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session.add(product)
        await self.session.flush()
        return product
