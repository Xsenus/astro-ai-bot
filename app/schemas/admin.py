"""Русский комментарий: модуль `app/schemas/admin.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from pydantic import BaseModel


class AdminDashboardStats(BaseModel):
    """Русский комментарий: класс `AdminDashboardStats` в `app/schemas/admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bots_count: int
    users_count: int
    orders_count: int
    payments_count: int
    reports_count: int
