"""Русский комментарий: файл `app/services/reports/__init__.py` описывает часть проекта ASTRO AI.

Report services package with lazy exports."""

__all__ = ["ReportGenerationError", "ReportGenerationService", "ReportRenderer"]


def __getattr__(name: str):
    """Русский комментарий: функция `__getattr__` в `app/services/reports/__init__.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if name in {"ReportGenerationError", "ReportGenerationService"}:
        from app.services.reports.generation import ReportGenerationError, ReportGenerationService

        return {"ReportGenerationError": ReportGenerationError, "ReportGenerationService": ReportGenerationService}[name]
    if name == "ReportRenderer":
        from app.services.reports.renderer import ReportRenderer

        return ReportRenderer
    raise AttributeError(name)
