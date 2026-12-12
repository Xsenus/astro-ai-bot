"""Готовит одно упражнение из программы выбранного отчёта до покупки."""

from dataclasses import dataclass
from datetime import UTC, datetime

from app.models.birth_profile import BirthProfile
from app.services.astro.ephemeris import DATE_ONLY_MODE, UNAVAILABLE_MODE, birth_profile_context, natal_ephemeris
from app.services.astro.solar_options import SOLAR_PRODUCTS, SolarSelection, resolve_solar_options
from app.services.reports.calculation_facts import moon_transition_description
from app.services.reports.career import CAREER_PRODUCT
from app.services.reports.catalog import PAIR_PRODUCT, birth_profile_error
from app.services.reports.child_observations import CHILD_PRODUCT, child_observation_practice, validate_child_focus
from app.services.reports.finance_focus import FINANCE_PRODUCT, finance_trial_event, validate_finance_focus
from app.services.reports.month_journal import published_report_months, report_month_local_day
from app.services.reports.practice_exercises import (
    career_exercise, child_observation_exercise, finance_measurement_exercises, pair_conversation_exercise, relationship_exercise,
    render_exercise_note, solar_quarter_exercise, vip_goal_exercise,
)
from app.services.reports.snapshot import pair_report_snapshot, report_snapshot
from app.services.reports.transit_details import transit_details
from app.services.reports.vip_start import VIP_PRODUCT

TRIAL_STEPS = {
    CAREER_PRODUCT: 0,
    "finance_report": 0,
    PAIR_PRODUCT: 1,
    "child_report": 0,
    "solar_year_report": 0,
    VIP_PRODUCT: 3,
}


@dataclass(frozen=True, slots=True)
class TrialCalculation:
    """Хранит показанные формулы личного месяца и момент события из пробы."""

    month_formulas: tuple[tuple[str, str], ...]
    transit: dict[str, str | None] | None


@dataclass(frozen=True, slots=True)
class TrialMonthPractice:
    """Одно задание из дневника личных месяцев полного отчёта."""

    title: str
    action: str
    questions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TrialWorksheet:
    """Поля и шаблон записи из того же листа, который входит в полный отчёт."""

    title: str
    fields: tuple[tuple[str, str], ...]
    note_marker: str
    note_template: str
    measurement_focus: str | None = None


@dataclass(frozen=True, slots=True)
class ReportTrial:
    """Содержимое одной карточки с посильным действием и критерием."""

    step: dict[str, str]
    context: tuple[str, ...]
    solar_year: int | None = None
    calculation: TrialCalculation | None = None
    month_practice: TrialMonthPractice | None = None
    worksheet: TrialWorksheet | None = None


def solar_trial_context(solar: dict) -> str:
    """Возвращает подпись города и местного времени для пробы и готовой карты."""
    local = datetime.fromisoformat(solar["local_time"])
    return f"{solar['city']} · {local:%d.%m.%Y, %H:%M} ({solar['timezone']})"


def build_report_trial(
    product_code: str, profile: BirthProfile, *, partner: BirthProfile | None = None,
    finance_focus: str | None = None, child_focus: str | None = None, solar_selection: SolarSelection | None = None,
) -> ReportTrial:
    """Использует расчёт и упражнения PDF без заказа, полного календаря соляра или генерации текста."""
    if product_code not in TRIAL_STEPS or (partner is not None and product_code != PAIR_PRODUCT):
        raise ValueError("Для этого отчёта проба недоступна.")
    if solar_selection is not None and product_code not in SOLAR_PRODUCTS:
        raise ValueError("Год и город можно выбрать для отчётов с соляром.")
    if error := birth_profile_error(product_code, profile):
        raise ValueError(error)
    validate_finance_focus(product_code, finance_focus)
    validate_child_focus(product_code, child_focus)
    data = birth_profile_context(profile)
    instant = datetime.now(UTC)
    local_day = report_month_local_day(data, instant)
    if product_code in SOLAR_PRODUCTS:
        data["solar_options"] = resolve_solar_options(profile, solar_selection or SolarSelection())
    astro = natal_ephemeris(
        data, product_code=product_code, as_of=local_day,
        include_yearly_calendar=False, include_finance_calendar=finance_focus is None,
    )
    if astro["calculation_mode"] == UNAVAILABLE_MODE:
        raise ValueError(astro["calculation_message"])
    snapshot = report_snapshot(
        astro, data, product_code=product_code, finance_focus=finance_focus, child_focus=child_focus, now=instant,
    ) or {}
    if partner is not None:
        snapshot = pair_report_snapshot(snapshot, data, birth_profile_context(partner), now=instant)
        if snapshot is None:
            raise ValueError("Для совместной пробы нужны две рассчитываемые анкеты.")
    return trial_from_report_snapshot(
        product_code, snapshot, paired=partner is not None, finance_focus=finance_focus,
        explicit_solar_year=bool(solar_selection and solar_selection.year),
    )


def trial_from_report_snapshot(
    product_code: str, snapshot: dict, *, paired: bool = False, finance_focus: str | None = None,
    explicit_solar_year: bool = False,
) -> ReportTrial:
    """Берёт короткую пробу и поля для записи из того же расчёта, что и полный отчёт."""
    context = []
    solar_year = None
    if product_code in SOLAR_PRODUCTS:
        solar = snapshot.get("solar")
        if not solar or not solar["positions"]["Солнце"].get("house"):
            raise ValueError("Для пробы соляра нужны точное время и город с известными координатами.")
        solar_year = solar["year"]
        heading = f"Соляр {solar_year}" if explicit_solar_year else "Ближайший соляр"
        context.append(f"{heading} · {solar_trial_context(solar)}")
    if DATE_ONLY_MODE in (snapshot.get("mode"), snapshot.get("partner", {}).get("mode")):
        context.append("По дате рождения доступны знаки, устойчивые в течение местных суток.")
        for key, label in (("natal", "Первая анкета"), ("partner", "Вторая анкета")):
            if transition := moon_transition_description(snapshot.get(key)):
                context.append(f"{label} · {transition}" if paired else transition)
    month_formulas = ()
    if numbers := snapshot.get("pair_numerology"):
        month = numbers["months"][0]
        context.append(f"Личные месяцы для двоих · {month['label']} · {month['first']['number']} и {month['second']['number']}")
        month_formulas = tuple((month[person]["year_formula"], month[person]["formula"]) for person in ("first", "second"))
    elif numbers := snapshot.get("numerology"):
        month = numbers["months"][0]
        context.append(f"Личный месяц · {month['label']} · {month['number']}")
        month_formulas = ((month["year_formula"], month["formula"]),)
    transit = None
    if product_code == FINANCE_PRODUCT and finance_focus is None:
        transit = transit_details(finance_trial_event(snapshot))
    calculation = TrialCalculation(month_formulas, transit) if month_formulas or transit else None
    monthly_practice = None
    if numbers and (months := published_report_months(
        product_code, numbers, paired=paired, include_following=False,
    )):
        preview = months[0]
        title = numbers.get("focus", {}).get("label") or preview["title"]
        monthly_practice = TrialMonthPractice(title, preview["action"], tuple(preview["questions"]))
    step = snapshot["practice_plan"][TRIAL_STEPS[product_code]]
    exercise = None
    if product_code == PAIR_PRODUCT:
        exercise = (pair_conversation_exercise(snapshot["pair_conversation"]) if paired
                    else relationship_exercise(snapshot["relationship_practice"], "request"))
    elif product_code == VIP_PRODUCT:
        exercise = vip_goal_exercise(step)
    elif product_code == FINANCE_PRODUCT:
        measurements = finance_measurement_exercises(snapshot["finance_worksheet"])
        if measurements:
            exercise = measurements[0]
    elif product_code == CHILD_PRODUCT and (child := child_observation_practice(snapshot.get("child_observations"))):
        context.append(f"Возраст для упражнения · {child['age_band']}")
        exercise = child_observation_exercise(child)
    elif product_code == "solar_year_report":
        exercise = solar_quarter_exercise(step)
    elif product_code == CAREER_PRODUCT:
        exercise = career_exercise(1, step)
    worksheet = None
    if exercise:
        note_template = render_exercise_note(exercise, "", [""] * len(exercise.fields))
        worksheet = TrialWorksheet(exercise.title, exercise.fields, exercise.marker, note_template, exercise.measurement_focus)
    return ReportTrial(step, tuple(context), solar_year, calculation, monthly_practice, worksheet)
