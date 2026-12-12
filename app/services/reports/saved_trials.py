"""Подписывает просмотренное упражнение и готовит сохранённую пробу для читалки."""

import json
from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import UTC, date, datetime
from hashlib import sha256
from hmac import compare_digest, digest
from secrets import token_hex

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.order import Order
from app.models.report import Report
from app.models.saved_report_trial import SavedReportTrial
from app.models.user import User
from app.services.astro.solar_options import SOLAR_PRODUCTS
from app.services.reports.career import CAREER_PRODUCT
from app.services.reports.catalog import PAIR_PRODUCT
from app.services.reports.finance_focus import FINANCE_PRODUCT
from app.services.reports.finance_measurements import METRICS, normalize_measurements
from app.services.reports.finance_worksheet import finance_trial_worksheet
from app.services.reports.practice_exercises import (
    PracticeExercise, career_exercise, child_observation_exercise, exercise_answers, finance_measurement_exercises,
    merge_finance_measurement, pair_conversation_exercise, relationship_exercise, render_exercise_note,
    solar_quarter_exercise, split_exercise_note, vip_goal_exercise,
)
from app.services.reports.trial import TRIAL_STEPS, solar_trial_context
from app.services.reports.vip_start import VIP_PRODUCT

SAVED_TRIAL_NOTE_LIMIT = 600
SAVED_TRIAL_PAGE_SIZE = 12
INVALID_TRIAL = "Эта проба недоступна. Открой упражнение заново."
TRANSFER_OBSERVATIONS = "Перенести ответы из пробы"
TRANSFER_MEASUREMENT = "Перенести замер из пробы"


def _trial_signature(payload: str) -> str:
    """Отделяет подпись бесплатной пробы от других подписей приложения."""
    return digest(settings.secret_key.encode(), f"report-trial:v1:{payload}".encode(), "sha256").hex()


def _encode_trial_payload(data: dict) -> str:
    """Сериализует пробу одинаково для подписи и проверки повторного сохранения."""
    return urlsafe_b64encode(json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()).decode()


def issue_trial_save_token(user: User, *, product_id: int, title: str, selection: dict, trial: dict) -> str:
    """Связывает показанное упражнение и его настройки с владельцем."""
    snapshot = {"title": title, "selection": selection, "trial": trial}
    data = {"bot_id": user.bot_id, "user_id": user.id, "product_id": product_id, "snapshot": snapshot}
    payload = _encode_trial_payload(data)
    return f"{payload}.{_trial_signature(payload)}"


def verify_trial_save_token(token: str, user: User) -> dict:
    """Проверяет целостность и владельца пробы перед записью в БД."""
    payload, separator, signature = token.partition(".")
    if not separator or not signature.isascii() or not compare_digest(_trial_signature(payload), signature):
        raise ValueError(INVALID_TRIAL)
    try:
        data = json.loads(urlsafe_b64decode(payload))
    except (ValueError, UnicodeError) as exc:
        raise ValueError(INVALID_TRIAL) from exc
    if not isinstance(data, dict) or data.get("user_id") != user.id or data.get("bot_id") != user.bot_id:
        raise ValueError(INVALID_TRIAL)
    snapshot = data["snapshot"]
    trial = snapshot["trial"]
    supplemental = {"calculation", "month_practice", "worksheet"}
    if supplemental.intersection(trial):
        # Дополнения к пробе не меняют ключ исходного упражнения и его заметки.
        original = {key: value for key, value in trial.items() if key not in supplemental}
        payload = _encode_trial_payload({**data, "snapshot": {**snapshot, "trial": original}})
    return {**data, "fingerprint": sha256(payload.encode()).hexdigest()}


async def persist_trial_snapshot(
    session: AsyncSession, *, user: User, data: dict, product_id: int | None, note: str,
) -> tuple[SavedReportTrial, bool]:
    """Сохраняет проверенный снимок под блокировкой владельца либо возвращает исходную запись."""
    fingerprint = data["fingerprint"]
    existing = await session.scalar(select(SavedReportTrial).where(
        SavedReportTrial.user_id == user.id, SavedReportTrial.fingerprint == fingerprint,
    ))
    if existing is not None:
        return existing, False
    selection = data["snapshot"]["selection"]
    record = SavedReportTrial(
        user_id=user.id, profile_id=selection["birth_profile_id"], partner_id=selection.get("partner_profile_id"),
        product_id=product_id, fingerprint=fingerprint, snapshot=data["snapshot"], text=note, revision=token_hex(16),
    )
    session.add(record)
    await session.flush()
    return record, True


def saved_trial_payload(record: SavedReportTrial, *, detail: bool = False) -> dict:
    """В списке отдаёт только подписи и признак заполненной заметки."""
    snapshot = record.snapshot
    created_at = record.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    result = {
        "id": record.id, "title": snapshot["title"], "step_title": snapshot["trial"]["step"]["title"],
        "created_at": created_at.isoformat(), "has_note": bool(record.text),
    }
    if record.review_on is not None:
        result["review_on"] = record.review_on.isoformat()
    if record.review_text:
        result["review_done"] = True
    if detail:
        result.update({"product_id": record.product_id, "selection": snapshot["selection"],
                       "profile_id": record.profile_id, "partner_profile_id": record.partner_id,
                       "trial": snapshot["trial"], "text": record.text, "revision": record.revision,
                       "review_text": record.review_text or ""})
    return result


def update_saved_trial_review(record: SavedReportTrial, day: date | None, outcome: str | None) -> None:
    """Меняет версию события при переносе даты, завершении или повторном открытии сверки."""
    if (record.review_on, bool(record.review_text)) != (day, bool(outcome)):
        record.review_calendar_sequence = (record.review_calendar_sequence or 0) + 1
        record.review_calendar_updated_at = datetime.now(UTC)
    record.review_on, record.review_text = day, outcome


async def pending_trial_reviews(
    session: AsyncSession, *, bot_id: int, user_id: int, web: bool = False, calendar_details: bool = False,
) -> list[dict]:
    """Читает даты и заголовки открытых сверок без загрузки личных записей."""
    trial = SavedReportTrial
    owner_channel = (
        (User.telegram_id.is_(None) & User.web_session_digest.is_not(None)) if web else User.telegram_id > 0
    )
    statement = (
        select(trial.id, trial.review_on, trial.profile_id, trial.partner_id, trial.snapshot["title"].as_string(),
               trial.snapshot["trial"]["step"]["title"].as_string())
        .join(User, User.id == trial.user_id)
        .where(trial.user_id == user_id, User.bot_id == bot_id, owner_channel,
               trial.review_on.is_not(None), trial.review_text.is_(None))
        .order_by(trial.review_on, trial.id.desc())
    )
    if calendar_details:
        statement = statement.add_columns(
            trial.review_calendar_sequence, trial.review_calendar_updated_at, trial.created_at,
        )
    reviews = []
    for trial_id, day, profile_id, partner_id, title, step, *calendar in await session.execute(statement):
        item = {"id": trial_id, "review_on": day.isoformat(), "profile_id": profile_id,
                "partner_profile_id": partner_id, "title": title, "step_title": step}
        if calendar:
            sequence, updated_at, created_at = calendar
            item.update(calendar_sequence=sequence, calendar_updated_at=updated_at or created_at)
        reviews.append(item)
    return reviews


def saved_finance_measurement_sheet(trial: dict) -> PracticeExercise | None:
    """Восстанавливает первый замер из схемы именно этой бесплатной пробы."""
    worksheet = trial.get("worksheet")
    focus = worksheet.get("measurement_focus") if isinstance(worksheet, dict) else None
    if focus not in METRICS:
        return None
    first, _ = finance_measurement_exercises(finance_trial_worksheet(focus))
    return first if worksheet.get("note_marker") == first.marker else None


def normalized_trial_note(trial: dict, text: str) -> str:
    """Готовит числовой блок пробы в формате оплаченного финансового листа."""
    text = text.strip()
    if (first := saved_finance_measurement_sheet(trial)) is None:
        return text
    index, values = exercise_answers(first, text)
    return text if index is None else merge_finance_measurement(first, text, values)


class SavedTrialMeasurementsChanged(ValueError):
    """Сохраняет актуальные значения для сравнения с черновиком."""

    def __init__(self, current: list[str]):
        """Передаёт редактору свежие значения, с которыми конфликтует черновик."""
        super().__init__("Один из замеров изменился в другом окне. Сверь значения перед сохранением.")
        self.current = current


def update_saved_finance_measurements(
    record: SavedReportTrial, sheet: PracticeExercise, *, before: list[str], answers: list[str], revision: str,
) -> None:
    """Меняет отредактированные поля, сохраняя свободную заметку и независимые правки."""
    text = record.text.replace("\r\n", "\n").replace("\r", "\n")
    _, current = split_exercise_note(sheet, text)
    columns = list(zip(before, answers, current, strict=True))
    if revision != record.revision and any(old != proposed and saved not in (old, proposed)
                                            for old, proposed, saved in columns):
        raise SavedTrialMeasurementsChanged(current)
    merged = [proposed if old != proposed else saved for old, proposed, saved in columns]
    if merged == current:
        return
    note = merge_finance_measurement(sheet, text, merged).strip()
    if len(note) > SAVED_TRIAL_NOTE_LIMIT:
        raise ValueError(f"В записи мало места для замеров. Сократи заметку до {SAVED_TRIAL_NOTE_LIMIT} символов вместе с полями.")
    record.text, record.revision = note, token_hex(16)


def _relationship_trial_sheet(report: Report) -> PracticeExercise | None:
    """Возвращает лист разговора из сохранённой версии оплаченного отчёта."""
    if report.product_code != PAIR_PRODUCT:
        return None
    snapshot = report.chart_data or {}
    if conversation := snapshot.get("pair_conversation"):
        return pair_conversation_exercise(conversation)
    if (practice := snapshot.get("relationship_practice")) and practice["activity"]["week"] == 2:
        return relationship_exercise(practice, "request")
    return None


def _structured_trial_sheet(report: Report, step: dict, week: int) -> PracticeExercise | None:
    """Находит тот же рабочий лист в оплаченной программе."""
    if report.product_code == VIP_PRODUCT and week == 4:
        return vip_goal_exercise(step)
    if report.product_code == "solar_year_report" and week == 1:
        return solar_quarter_exercise(step)
    if report.product_code == CAREER_PRODUCT and week == 1:
        return career_exercise(week, step)
    return _relationship_trial_sheet(report)


async def matching_trial_notes(
    session: AsyncSession, report: Report, steps: list[dict[str, str]], *, week: int | None = None,
    child_observations: dict | None = None, finance_worksheet: dict | None = None,
    web_transfer: bool = False, include_source: bool = False,
) -> list[dict]:
    """Выбирает исходную пробу заказа или последнюю подходящую запись для прежних заказов."""
    index = TRIAL_STEPS.get(report.product_code)
    if index is None:
        return []
    # Старые пробы VIP относились к третьей неделе с годовым приоритетом.
    indices = (index, 2) if report.product_code == VIP_PRODUCT else (index,)
    if week is not None:
        if week - 1 not in indices:
            return []
        indices = (week - 1,)
    solar_context = None
    solar_year = None
    if report.product_code in SOLAR_PRODUCTS:
        solar = (report.chart_data or {}).get("solar")
        if not isinstance(solar, dict) or not solar.get("year"):
            return []
        try:
            solar_context = solar_trial_context(solar)
        except (KeyError, TypeError, ValueError):
            return []
        solar_year = solar["year"]
    finance_trial = (report.chart_data or {}).get("finance_trial") if report.product_code == FINANCE_PRODUCT else None
    has_note = or_(SavedReportTrial.text != "", SavedReportTrial.review_text != "")
    if include_source:
        source = SavedReportTrial.id == finance_trial["trial_id"] if finance_trial else Order.source_trial_id == SavedReportTrial.id
        has_note = or_(has_note, source)
    query = (
        select(SavedReportTrial, Order.finance_focus, Order.child_focus, Order.source_trial_id)
        .join(Order, Order.user_id == SavedReportTrial.user_id)
        .where(
            Order.id == report.order_id, Order.bot_id == report.bot_id, Order.user_id == report.user_id,
            SavedReportTrial.product_id == Order.product_id,
            SavedReportTrial.profile_id == Order.birth_profile_id,
            SavedReportTrial.partner_id.is_not_distinct_from(Order.partner_profile_id),
            SavedReportTrial.created_at <= Order.paid_at,
            has_note,
            or_(Order.source_trial_id.is_(None), Order.source_trial_id == SavedReportTrial.id),
        )
        .order_by(SavedReportTrial.id.desc())
    )
    if finance_trial:
        query = query.where(SavedReportTrial.id == finance_trial["trial_id"])
    child_sheet = child_observation_exercise(child_observations) if child_observations else None
    child_age = f"Возраст для упражнения · {child_observations['age_band']}" if child_observations else None
    measures = finance_measurement_exercises(finance_worksheet) if finance_worksheet and report.product_code == FINANCE_PRODUCT else ()
    first_measure = measures[0] if measures else None
    notes = {}
    for record, finance_focus, child_focus, source_trial_id in (await session.execute(query)):
        saved = record.snapshot
        trial, selection = saved["trial"], saved["selection"]
        if finance_trial and index in indices and index < len(steps):
            compared = ("title", "action", "result")
            matched = index if all(trial["step"].get(key) == steps[index].get(key) for key in compared) else None
        elif source_trial_id is not None:
            # Дата расчёта в подписи упражнения может измениться между пробой и покупкой.
            compared = ("title", "action", "result")
            matched = next((position for position in indices if position < len(steps)
                            and all(trial["step"].get(key) == steps[position].get(key) for key in compared)), None)
        else:
            matched = next((position for position in indices if position < len(steps) and trial["step"] == steps[position]), None)
        if (matched is None or matched in notes or selection.get("finance_focus") != finance_focus
                or selection.get("child_focus") != child_focus):
            continue
        if solar_context is not None and (
            trial.get("solar_year") != solar_year
            or not any(line.partition(" · ")[2] == solar_context for line in trial["context"])
        ):
            continue
        result = {"week": matched + 1, "text": record.text, "created_at": saved_trial_payload(record)["created_at"]}
        if include_source and (source_trial_id is not None or finance_trial):
            result["source_trial_id"] = record.id
        if web_transfer:
            result["source_revision"] = record.revision
        if record.review_on:
            result["review_on"] = record.review_on.isoformat()
        if record.review_text:
            result["review_text"] = record.review_text
        if worksheet := trial.get("worksheet"):
            marker = worksheet["note_marker"]
            marker_count = record.text.splitlines().count(marker)
            if marker_count:
                result["worksheet_marker"] = marker
            sheet = None
            if child_sheet and child_age in trial["context"]:
                sheet = child_sheet
            elif first_measure and worksheet.get("measurement_focus") == first_measure.measurement_focus:
                sheet = first_measure
            else:
                candidate = _structured_trial_sheet(report, steps[matched], matched + 1)
                if candidate and worksheet.get("title") == candidate.title:
                    sheet = candidate
            if sheet and matched + 1 == sheet.week and marker == sheet.marker and marker_count == 1:
                block, answers = exercise_answers(sheet, record.text.replace("\r\n", "\n").replace("\r", "\n"))
                if block is not None and any(answers):
                    if sheet.measurement_focus:
                        try:
                            result["measurement_answers"] = normalize_measurements(sheet.measurement_focus, answers)
                        except ValueError:
                            pass  # Старые произвольные записи остаются доступны как текст.
                    elif sheet is child_sheet:
                        result["observation_answers"] = answers
                    else:
                        result["exercise_transfer"] = {
                            "exercise": sheet.key, "values": answers,
                            "note_template": render_exercise_note(sheet, "", [""] * len(sheet.fields)),
                            "revision": record.revision,
                        }
                    if web_transfer and any(key in result for key in (
                        "measurement_answers", "observation_answers", "exercise_transfer",
                    )):
                        result["transfer_sheet"] = sheet
        notes[matched] = result
        if len(notes) == len(indices):
            break
    return list(notes.values())
