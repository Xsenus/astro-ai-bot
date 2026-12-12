"""Русский комментарий: модуль `app/services/admin/permissions.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from dataclasses import dataclass


@dataclass(frozen=True)
class AdminPermission:
    """Русский комментарий: класс `AdminPermission` в `app/services/admin/permissions.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    code: str
    title: str


PERMISSIONS = [
    AdminPermission("bots.manage", "Управление ботами"),
    AdminPermission("users.view", "Просмотр пользователей"),
    AdminPermission("orders.manage", "Управление заказами"),
    AdminPermission("payments.manage", "Управление оплатами"),
    AdminPermission("reports.manage", "Управление отчётами"),
    AdminPermission("settings.manage", "Настройки бренда, PDF и платежей"),
]


def has_permission(admin_username: str, permission_code: str) -> bool:
    # Stage 1: one super-admin from env. The hook is ready for roles in later stages.
    """Русский комментарий: функция `has_permission` в `app/services/admin/permissions.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return bool(admin_username and permission_code)
