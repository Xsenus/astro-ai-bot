"""Русский комментарий: модуль `app/api/routes/users.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.services.admin.auth import require_admin
from app.repositories.users import UserRepository
from app.schemas.users import UserRead

router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(require_admin)])


@router.get("", response_model=list[UserRead])
async def list_users(bot_id: int | None = None, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `list_users` в `app/api/routes/users.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return await UserRepository(session).list(bot_id=bot_id)
