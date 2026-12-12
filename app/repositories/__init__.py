"""Русский комментарий: модуль `app/repositories/__init__.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.bots import BotRepository
from app.repositories.orders import OrderRepository
from app.repositories.payments import PaymentRepository
from app.repositories.products import ProductRepository
from app.repositories.prompts import PromptRepository
from app.repositories.reports import ReportRepository
from app.repositories.users import UserRepository

__all__ = [
    "BirthProfileRepository",
    "BotRepository",
    "OrderRepository",
    "PaymentRepository",
    "ProductRepository",
    "PromptRepository",
    "ReportRepository",
    "UserRepository",
]
