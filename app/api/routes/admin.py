"""Русский комментарий: модуль `app/api/routes/admin.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from fastapi import APIRouter, Depends

from app.services.admin.auth import require_admin

router = APIRouter(prefix="/admin-api", tags=["admin"])


@router.get("/me")
async def admin_me(admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `admin_me` в `app/api/routes/admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return {"username": admin_username, "role": "super_admin"}
