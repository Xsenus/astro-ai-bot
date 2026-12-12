"""Сохраняет показанные пробы покупателя веб-витрины."""

from hashlib import sha256
from json import dumps
from secrets import token_hex

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.birth_profile import BirthProfile
from app.models.product import Product
from app.models.saved_report_trial import SavedReportTrial
from app.models.user import User
from app.services.reports.finance_measurements import METRICS
from app.services.reports.practice_exercises import (
    PracticeExercise, merge_finance_measurement, replace_exercise_answers, split_exercise_note,
)
from app.services.reports.saved_trials import SAVED_TRIAL_PAGE_SIZE, normalized_trial_note


TRIAL_FIELD_LIMIT = 150


def _saved_worksheet(trial: dict) -> PracticeExercise | None:
    """Создаёт рабочий лист с теми подписями, которые были показаны в пробе."""
    if not (worksheet := trial.get("worksheet")):
        return None
    fields = tuple(tuple(row) for row in worksheet["fields"])
    focus = worksheet.get("measurement_focus")
    if focus not in METRICS or len(METRICS[focus]) != len(fields):
        focus = None
    return PracticeExercise(
        "trial", 1, worksheet["title"], worksheet["note_marker"], (), fields, focus,
    )


def web_trial_form(trial: dict, note: str, *, draft: dict | None = None) -> dict:
    """Возвращает редактируемые поля, свободную заметку и нетронутый спорный черновик."""
    sheet = _saved_worksheet(trial)
    if sheet is None:
        return {"text": draft["text"] if draft else note, "fields": []}
    if draft is not None and draft["worksheet_values"] is not None:
        text, values = draft["text"], draft["worksheet_values"]
    else:
        source = draft["text"] if draft else note
        try:
            text, values = split_exercise_note(sheet, source)
        except ValueError:
            return {"text": source, "fields": [], "legacy": True}
    metrics = METRICS.get(sheet.measurement_focus, ())
    fields = [
        {
            "label": label, "hint": hint, "value": values[index] if index < len(values) else "",
            "mode": ("decimal" if metrics[index].fraction else "numeric") if metrics else None,
            "limit": 25 if metrics else TRIAL_FIELD_LIMIT,
        }
        for index, (label, hint) in enumerate(sheet.fields)
    ]
    return {"text": text, "title": sheet.title, "fields": fields}


def write_web_trial_note(trial: dict, text: str, values: list[str] | None) -> str:
    """Собирает существующий формат заметки из отдельных полей формы."""
    if values is None:
        return normalized_trial_note(trial, text)
    sheet = _saved_worksheet(trial)
    if sheet is None or len(values) != len(sheet.fields):
        raise ValueError("Поля рабочего листа изменились. Открой сохранённую пробу заново.")
    text, existing = split_exercise_note(sheet, text)
    if any(existing):
        raise ValueError("Ответы рабочего листа можно записать в отдельных полях.")
    if any("\x00" in value for value in values):
        raise ValueError("Убери непечатаемый символ из поля рабочего листа.")
    if sheet.measurement_focus:
        return merge_finance_measurement(sheet, text, values)
    answers = [" ".join(value.split()) for value in values]
    if any(len(answer) > TRIAL_FIELD_LIMIT for answer in answers):
        raise ValueError(f"Сократи ответ в одном поле до {TRIAL_FIELD_LIMIT} символов.")
    return replace_exercise_answers(sheet, text, answers)


def trial_resume_fields(fields: dict[str, str]) -> dict[str, str]:
    """Оставляет поля анкеты и отчёта для повторного открытия формы."""
    excluded = {"csrf", "request_key", "method", "terms_accepted_url", "from_trial"}
    return {key: value for key, value in fields.items() if key not in excluded and value}


def web_trial_key(payload: dict) -> str:
    """Связывает показанную пробу с данными, по которым она была рассчитана."""
    return sha256(dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def web_trial_records(customer: User):
    """Ограничивает запрос пробами этого браузерного покупателя."""
    return select(SavedReportTrial).where(SavedReportTrial.user_id == customer.id)


async def find_web_trial(
    session: AsyncSession, customer: User, trial_id: int, *, for_update: bool = False,
) -> SavedReportTrial | None:
    """Ищет пробу в аккаунте покупателя и при записи блокирует её версию."""
    statement = web_trial_records(customer).where(SavedReportTrial.id == trial_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def web_trial_page(
    session: AsyncSession, customer: User | None, before: int | None, *, size: int = SAVED_TRIAL_PAGE_SIZE,
) -> tuple[list[SavedReportTrial], int | None]:
    """Возвращает последние пробы и курсор перехода к более ранним."""
    if customer is None:
        return [], None
    statement = web_trial_records(customer)
    if before is not None:
        statement = statement.where(SavedReportTrial.id < before)
    records = (await session.scalars(statement.order_by(SavedReportTrial.id.desc()).limit(size + 1))).all()
    return list(records[:size]), records[size - 1].id if len(records) > size else None


async def save_web_trial(
    session: AsyncSession, customer: User, product: Product, snapshot: dict, resume: dict[str, str],
    profile: BirthProfile, partner: BirthProfile | None,
) -> SavedReportTrial:
    """Сохраняет один просмотр упражнения и его анкеты при повторной отправке формы."""
    owner = await session.get(User, customer.id, with_for_update=True, populate_existing=True)
    if owner is None or owner.is_anonymized:
        raise ValueError("Открой витрину заново, чтобы сохранить пробу.")
    trial = snapshot["trial"]
    fingerprint = web_trial_key({"product": product.id, "resume": resume, "trial": trial})
    existing = await session.scalar(web_trial_records(owner).where(SavedReportTrial.fingerprint == fingerprint))
    if existing is not None:
        return existing
    for birth in (profile, partner):
        if birth is not None:
            birth.user_id, birth.bot_id = owner.id, owner.bot_id
            session.add(birth)
    await session.flush()
    record = SavedReportTrial(
        user_id=owner.id, product_id=product.id, profile_id=profile.id,
        partner_id=partner.id if partner is not None else None, fingerprint=fingerprint,
        snapshot={
            "title": snapshot["title"], "trial": trial, "paired": snapshot["paired"], "web_fields": resume,
            "selection": {key: resume.get(key) for key in ("finance_focus", "child_focus")},
        },
        text="", revision=token_hex(16),
    )
    session.add(record)
    await session.flush()
    return record
