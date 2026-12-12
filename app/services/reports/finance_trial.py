"""Продолжает финансовый замер из бесплатной пробы в оплаченном плане."""

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import Product
from app.models.saved_report_trial import SavedReportTrial
from app.models.user import User
from app.services.reports.finance_focus import FINANCE_PRODUCT
from app.services.reports.finance_measurements import METRICS

CONTINUE_FINANCE_TRIAL = "continue_trial"


def saved_finance_trials(user: User):
    """Выбирает активные финансовые пробы владельца в каталоге текущего бота."""
    return select(SavedReportTrial).join(Product, Product.id == SavedReportTrial.product_id).where(
        SavedReportTrial.user_id == user.id, Product.is_active.is_(True), Product.code == FINANCE_PRODUCT,
        or_(Product.bot_id.is_(None), Product.bot_id == user.bot_id),
    )


async def owned_saved_finance_trial(session: AsyncSession, user: User | None, trial_id: int) -> SavedReportTrial | None:
    """Находит финансовую пробу среди сохранённых записей её владельца."""
    if not user or user.is_anonymized or not 0 < trial_id <= 2_147_483_647:
        return None
    return await session.scalar(saved_finance_trials(user).where(SavedReportTrial.id == trial_id))


def saved_finance_exercise(record: SavedReportTrial) -> dict | None:
    """Берёт неизменяемую задачу и схему замера, оставляя заметки в личной пробе."""
    saved = record.snapshot
    trial = saved["trial"]
    if saved["selection"].get("finance_focus"):
        return None
    worksheet = trial.get("worksheet") or {}
    focus = worksheet.get("measurement_focus")
    if focus not in METRICS:
        return None
    original_step = trial["step"]
    step = {key: original_step[key] for key in ("title", "action", "result", "basis") if key in original_step}
    basis = step.get("basis", "")
    source = "calendar" if (trial.get("calculation") or {}).get("transit") or basis.startswith("Календарь ") else "trial"
    return {"trial_id": record.id, "focus": focus, "step": step, "source": source}


async def finance_trial_for_order(
    session: AsyncSession, *, trial_id: int, user_id: int, product_id: int, product_code: str,
    profile_id: int, selected_focus: str | None,
) -> dict:
    """Проверяет владельца, программу, анкету и явно выбранное продолжение."""
    if product_code != FINANCE_PRODUCT or selected_focus:
        raise ValueError("Выбери продолжение пробы или другую задачу финансового плана.")
    record = await session.scalar(select(SavedReportTrial).where(
        SavedReportTrial.id == trial_id, SavedReportTrial.user_id == user_id, SavedReportTrial.product_id == product_id,
        SavedReportTrial.profile_id == profile_id, SavedReportTrial.partner_id.is_(None),
    ))
    if record is not None and (exercise := saved_finance_exercise(record)):
        return exercise
    raise ValueError("Чтобы продолжить эту пробу, открой её и выбери исходную анкету.")


async def checkout_trial_context(
    session: AsyncSession, *, user_id: int, product_id: int, product_code: str, profile_id: int,
    partner_id: int | None, finance_focus: str | None, finance_trial_id: int | None, source_trial_id: int | None,
) -> tuple[dict | None, int | None]:
    """Проверяет источник покупки для Stars и тестовой кассы."""
    if finance_trial_id is not None:
        if source_trial_id is not None and source_trial_id != finance_trial_id:
            raise ValueError("Источник пробы изменился. Открой нужную пробу заново.")
        exercise = await finance_trial_for_order(
            session, trial_id=finance_trial_id, user_id=user_id, product_id=product_id,
            product_code=product_code, profile_id=profile_id, selected_focus=finance_focus,
        )
        if partner_id is not None:
            raise ValueError("Открой сохранённую пробу с исходными анкетами.")
        return exercise, finance_trial_id
    if source_trial_id is not None:
        source = await session.scalar(select(SavedReportTrial.id).where(
            SavedReportTrial.id == source_trial_id, SavedReportTrial.user_id == user_id,
            SavedReportTrial.product_id == product_id, SavedReportTrial.profile_id == profile_id,
            SavedReportTrial.partner_id.is_not_distinct_from(partner_id),
        ))
        if source is None:
            raise ValueError("Открой сохранённую пробу с исходными анкетами.")
    return None, source_trial_id
