"""Схемы пользовательского ввода для Mini App."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StrictBool

from app.services.astro.daily_practice_journal import DAILY_PRACTICE_NOTE_LIMIT
from app.services.astro.personal_year_reflections import YEAR_REFLECTION_LIMIT
from app.services.astro.solar_options import SolarSelection
from app.services.reports.interactive_practice import CHILD_SUPPORT_OUTCOME_LIMIT, WEEK_RESULT_LIMIT
from app.services.reports.mini_practice import MINI_FIELD_LIMIT, MINI_START_MINUTES_LIMIT
from app.services.reports.month_journal import REPORT_MONTH_NOTE_LIMIT
from app.services.reports.saved_trials import SAVED_TRIAL_NOTE_LIMIT
from app.utils.dates import MAX_BIRTH_DETAILS_INPUT_LENGTH, MAX_BIRTH_TIME_INPUT_LENGTH


class BirthForm(BaseModel):
    """Ограничивает длину полей анкеты до передачи общему обработчику."""
    name: str = Field(min_length=2, max_length=100)
    birth_date: str = Field(min_length=4, max_length=MAX_BIRTH_DETAILS_INPUT_LENGTH)
    birth_time: str = Field(default="", max_length=MAX_BIRTH_TIME_INPUT_LENGTH)
    birth_city: str = Field(default="", max_length=255)
    use_unknown_time: StrictBool = False
    geonames_id: int | None = Field(default=None, gt=0, le=9_999_999_999)
    birth_utc_offset_seconds: int | None = Field(default=None, gt=-86400, lt=86400, strict=True)


class MiniWeekStartForm(BaseModel):
    """Принимает версию упражнения, которую пользователь увидел перед стартом."""

    plan_key: str = Field(pattern=r"^[0-9a-f]{64}$")


class MiniWeekNoteForm(MiniWeekStartForm):
    """Ограничивает число и длину полей личной записи."""

    answers: list[Annotated[str, Field(max_length=MINI_FIELD_LIMIT)]] = Field(min_length=3, max_length=3)
    start_minutes: list[Annotated[int, Field(strict=True, ge=0, le=MINI_START_MINUTES_LIMIT)] | None] | None = Field(
        default=None, min_length=2, max_length=2,
    )
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class MiniWeekReminderForm(MiniWeekStartForm):
    """Принимает явно выбранное состояние напоминания."""

    enabled: StrictBool


class SolarSelectionForm(BaseModel):
    """Проверяет поля года и места в Mini App."""

    year: int | None = Field(default=None, ge=1000, le=9999, strict=True)
    city: str | None = Field(default=None, min_length=2, max_length=255)
    geonames_id: int | None = Field(default=None, gt=0, le=9_999_999_999, strict=True)


class SolarPreviewForm(SolarSelectionForm):
    """Проверяет выбранную анкету для сравнения городов."""

    birth_profile_id: int = Field(gt=0, le=2_147_483_647, strict=True)


class ReportSelectionForm(SolarSelectionForm):
    """Проверяет параметры персонализации до пробы или покупки."""

    birth_profile_id: int | None = Field(default=None, gt=0, le=2_147_483_647, strict=True)
    finance_focus: str | None = Field(default=None, min_length=1, max_length=24)
    child_focus: str | None = Field(default=None, min_length=1, max_length=24)
    partner_profile_id: int | None = Field(default=None, gt=0, le=2_147_483_647, strict=True)

    def solar_selection(self) -> SolarSelection | None:
        """Передаёт указанные год и место общему расчёту соляра."""
        if self.year is not None or self.city is not None or self.geonames_id is not None:
            return SolarSelection(self.year, self.city, self.geonames_id)
        return None


class ReportTrialForm(ReportSelectionForm):
    """Требует явного выбора анкеты для бесплатной пробы."""

    birth_profile_id: int = Field(gt=0, le=2_147_483_647, strict=True)


class TrialSnapshotForm(BaseModel):
    """Принимает подписанный снимок упражнения."""
    token: str = Field(max_length=8192, pattern=r"^[A-Za-z0-9_-]+={0,2}\.[0-9a-f]{64}$")


class SaveTrialForm(TrialSnapshotForm):
    """Принимает упражнение и необязательное наблюдение для сохранения."""
    text: str = Field(default="", max_length=SAVED_TRIAL_NOTE_LIMIT)


class TrialNoteForm(BaseModel):
    """Принимает новую заметку и версию, которую открывал покупатель."""

    text: str = Field(max_length=SAVED_TRIAL_NOTE_LIMIT)
    revision: str = Field(pattern=r"^[0-9a-f]{32}$")


class TrialReviewForm(BaseModel):
    """Принимает дату, итог сверки и текущую версию пробы."""

    review_on: str | None = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    text: str = Field(max_length=SAVED_TRIAL_NOTE_LIMIT)
    revision: str = Field(pattern=r"^[0-9a-f]{32}$")


class TrialReminderForm(BaseModel):
    """Требует отдельного согласия для сохранённых даты и версии сверки."""

    review_on: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    enabled: StrictBool
    revision: str = Field(pattern=r"^[0-9a-f]{32}$")


class CheckoutForm(ReportSelectionForm):
    """Добавляет оформление PDF и согласие к параметрам покупки."""

    cover_theme: str | None = Field(default=None, min_length=1, max_length=24)
    terms_accepted_url: str | None = Field(default=None, min_length=1, max_length=500)
    finance_trial_id: int | None = Field(default=None, gt=0, le=2_147_483_647, strict=True)
    source_trial_id: int | None = Field(default=None, gt=0, le=2_147_483_647, strict=True)


class MonthNoteForm(BaseModel):
    """Принимает заметку и версию, которую видел автор при открытии редактора."""

    text: str
    revision: str | None = Field(pattern=r"^[0-9a-f]{32}$")
    intention: str | None = None


class PersonalMonthNoteForm(MonthNoteForm):
    """Принимает обычную месячную запись в личном дневнике."""

    kind: Literal["month"] = "month"


class PersonalYearReflectionForm(BaseModel):
    """Принимает оба поля итога календарного года в личном дневнике."""

    kind: Literal["year"]
    revision: str | None = Field(pattern=r"^[0-9a-f]{32}$")
    summary: str = Field(max_length=YEAR_REFLECTION_LIMIT)
    next_step: str = Field(max_length=YEAR_REFLECTION_LIMIT)


class ReportMonthNoteForm(MonthNoteForm):
    """Принимает выбранную дату сверки для оплаченного отчёта."""

    kind: Literal["month"] = "month"
    review_on: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class ReportPeriodReviewForm(BaseModel):
    """Принимает вывод и следующий шаг для трёхмесячной или годовой сверки."""

    kind: Literal["quarter", "year"]
    revision: str | None = Field(pattern=r"^[0-9a-f]{32}$")
    summary: str = Field(max_length=REPORT_MONTH_NOTE_LIMIT)
    next_step: str = Field(max_length=REPORT_MONTH_NOTE_LIMIT)


class ReportYearFollowupForm(BaseModel):
    """Принимает дату, результат и версию сверки следующего шага."""

    kind: Literal["year_followup"]
    revision: str | None = Field(pattern=r"^[0-9a-f]{32}$")
    source_revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    review_on: date | None = None
    result: str | None = Field(default=None, max_length=REPORT_MONTH_NOTE_LIMIT)
    remove: bool = Field(default=False, strict=True)


class ReportYearFollowupReminderForm(BaseModel):
    """Принимает явное согласие на уведомление для сохранённой версии шага."""

    kind: Literal["year_followup_reminder"]
    revision: str = Field(pattern=r"^[0-9a-f]{32}$")
    enabled: bool = Field(strict=True)


class MonthReminderForm(BaseModel):
    """Принимает явное включение или отключение напоминания."""

    enabled: bool = Field(strict=True)


class DailyPracticeNoteForm(BaseModel):
    """Принимает дневной результат и версию редактируемой записи."""

    text: str = Field(max_length=DAILY_PRACTICE_NOTE_LIMIT)
    revision: str | None = Field(pattern=r"^[0-9a-f]{32}$")


class FinanceDateNoteForm(DailyPracticeNoteForm):
    """Передаёт текст и начало периода с выбранным упражнением."""

    start_on: date


class SolarReminderForm(BaseModel):
    """Передаёт согласие с часовым поясом устройства или выключает напоминания."""

    timezone: str | None = Field(max_length=64)


class PracticeStartForm(BaseModel):
    """Фиксирует выбранный день начала для текущего снимка плана."""

    plan_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    day: date


class PracticeWeekForm(BaseModel):
    """Передаёт явное состояние недели, чтобы повтор запроса был безопасен."""

    plan_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    completed: StrictBool


class PracticeReminderForm(BaseModel):
    """Устанавливает напоминания для плана или явно выключает их."""

    kind: Literal["weekly"] = "weekly"
    plan_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    timezone: str | None = Field(max_length=64)


class PracticeResultForm(BaseModel):
    """Содержимое и версия личной записи."""

    plan_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: str | None = Field(pattern=r"^[0-9a-f]{32}$")
    text: str
    agreement_answers: list[str] | None = Field(default=None, min_length=5, max_length=5)


class PairCheckinDayForm(BaseModel):
    """Проверяет ключ плана, редакцию и выбранную парой дату сверки."""
    plan_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: str = Field(pattern=r"^[0-9a-f]{32}$")
    day: date


class PracticeRepeatForm(BaseModel):
    """Передаёт изменения повтора и согласие на напоминание."""

    action: Literal["schedule", "finish", "cancel", "reminder"]
    plan_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    week: int | None = Field(default=None, ge=1, le=4)
    day: date | None = None
    result: str = Field(default="", max_length=WEEK_RESULT_LIMIT)
    enabled: bool | None = None


class FinanceMeasurementForm(BaseModel):
    """Принимает числа в текстовом виде с учётом десятичной запятой."""

    plan_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    values: list[Annotated[str, Field(max_length=25)]] = Field(min_length=1, max_length=2)
    control: bool = False


class FinanceFollowupForm(BaseModel):
    """Передаёт поля сверки и версию актуальной записи недели."""

    plan_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    values: list[str] = Field(min_length=4, max_length=4)


class ChildSupportOutcomeForm(BaseModel):
    """Передаёт личный итог к конкретному шагу поддержки и дате."""

    checkin_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    observed: str = Field(max_length=CHILD_SUPPORT_OUTCOME_LIMIT)
    decision: str = Field(max_length=CHILD_SUPPORT_OUTCOME_LIMIT)


class CheckinReminderForm(BaseModel):
    """Передаёт дату, редакцию сверки и решение о напоминании."""

    day: date
    revision: str = Field(pattern=r"^[0-9a-f]{32}$")
    enabled: StrictBool


class PairCheckinReminderForm(CheckinReminderForm):
    """Отличает согласие на парную сверку от еженедельного расписания."""

    kind: Literal["pair"]
