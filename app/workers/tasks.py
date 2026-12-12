"""Русский комментарий: модуль `app/workers/tasks.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from app.workers.celery_app import celery_app


@celery_app.task(name="reports.generate")
def generate_report_task(order_id: int) -> dict:
    """Русский комментарий: функция `generate_report_task` в `app/workers/tasks.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """MVP queue stub.

    Stage 2 generates reports synchronously in the mock payment flow so the user can test the
    whole purchase path immediately. The task name is kept for the next async-worker stage.
    """
    return {"status": "queued", "order_id": order_id}


@celery_app.task(name="reports.send_to_user")
def send_report_to_user_task(report_id: int) -> dict:
    """Русский комментарий: функция `send_report_to_user_task` в `app/workers/tasks.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return {"status": "queued", "report_id": report_id}
