"""Русский комментарий: модуль `app/bot/handlers/__init__.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from aiogram import Router

from . import (
    finance_reviews,
    mini_practice,
    my_reports,
    payments,
    personal_day,
    personal_month,
    practice_exercises,
    practice_queue,
    practice_review,
    practice_schedule,
    profile,
    report_months,
    report_practice,
    report_trials,
    reports,
    sky,
    solar_journal,
    start,
    support,
    weekly_overview,
)


def build_root_router() -> Router:
    """Русский комментарий: функция `build_root_router` в `app/bot/handlers/__init__.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    router = Router(name="astro_bot_root")
    router.include_router(start.build_router())
    router.include_router(sky.build_router())
    router.include_router(weekly_overview.build_router())
    router.include_router(personal_day.build_router())
    router.include_router(personal_month.build_router())
    router.include_router(practice_queue.build_router())
    router.include_router(mini_practice.build_router())
    router.include_router(profile.build_router())
    router.include_router(reports.build_router())
    router.include_router(report_trials.build_router())
    router.include_router(payments.build_router())
    router.include_router(my_reports.build_router())
    router.include_router(report_months.build_router())
    router.include_router(solar_journal.build_router())
    router.include_router(report_practice.build_router())
    router.include_router(practice_exercises.build_router())
    router.include_router(finance_reviews.build_router())
    router.include_router(practice_review.build_router())
    router.include_router(practice_schedule.build_router())
    router.include_router(support.build_router())
    return router


def setup_routers() -> Router:
    """Русский комментарий: функция `setup_routers` в `app/bot/handlers/__init__.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return build_root_router()


def setup_handlers() -> Router:
    """Русский комментарий: функция `setup_handlers` в `app/bot/handlers/__init__.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return build_root_router()
