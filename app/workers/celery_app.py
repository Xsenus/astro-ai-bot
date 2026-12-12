"""Русский комментарий: модуль `app/workers/celery_app.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from celery import Celery

from app.config import settings

celery_app = Celery(
    "astro_ai_bot",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.update(task_track_started=True, timezone="Europe/Amsterdam")
