"""Русский комментарий: файл `app/services/payments/__init__.py` описывает часть проекта ASTRO AI.

Payment services package with lazy exports to avoid circular imports."""

__all__ = [
    "PaymentCompletionService",
    "PaymentProviderManager",
    "MockPaymentFlowService",
    "PaymentProcessingService",
]


def __getattr__(name: str):
    """Русский комментарий: функция `__getattr__` в `app/services/payments/__init__.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if name == "PaymentCompletionService":
        from app.services.payments.completion import PaymentCompletionService

        return PaymentCompletionService
    if name == "PaymentProviderManager":
        from app.services.payments.manager import PaymentProviderManager

        return PaymentProviderManager
    if name == "MockPaymentFlowService":
        from app.services.payments.mock_flow import MockPaymentFlowService

        return MockPaymentFlowService
    if name == "PaymentProcessingService":
        from app.services.payments.processing import PaymentProcessingService

        return PaymentProcessingService
    raise AttributeError(name)
