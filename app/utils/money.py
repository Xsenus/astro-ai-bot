"""Русский комментарий: модуль `app/utils/money.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from decimal import Decimal


def format_money(amount: Decimal, currency: str = "RUB") -> str:
    """Русский комментарий: функция `format_money` в `app/utils/money.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    normalized = amount.quantize(Decimal("1")) if amount == amount.quantize(Decimal("1")) else amount.quantize(Decimal("0.01"))
    suffix = "₽" if currency == "RUB" else currency
    return f"{normalized} {suffix}"
