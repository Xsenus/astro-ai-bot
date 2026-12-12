"""Связывает тему бесплатной пробы с настройкой соответствующего отчёта."""

from app.services.reports.child_observations import CHILD_FOCUS_LABELS, CHILD_PRODUCT, ChildFocus
from app.services.reports.finance_focus import FINANCE_FOCUS_LABELS, FINANCE_PRODUCT, FinanceFocus

type TrialFocus = FinanceFocus | ChildFocus

TRIAL_FOCUS_OPTIONS = {
    FINANCE_PRODUCT: ("finance_focus", FINANCE_FOCUS_LABELS),
    CHILD_PRODUCT: ("child_focus", CHILD_FOCUS_LABELS),
}


def trial_focus_label(product_code: str, focus: str | None) -> str | None:
    """Возвращает подпись темы, доступной именно для этой программы."""
    _, options = TRIAL_FOCUS_OPTIONS.get(product_code, ("", {}))
    return options.get(focus)


def trial_focus_fields(product_code: str, focus: str | None) -> dict[str, str]:
    """Передаёт выбранную тему в расчёт пробы или ссылку к ней."""
    field, options = TRIAL_FOCUS_OPTIONS.get(product_code, ("", {}))
    return {field: focus} if focus in options else {}
