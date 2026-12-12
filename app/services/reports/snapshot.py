"""Фиксирует расчёты и практические материалы, которые попадут в PDF."""

from datetime import UTC, datetime, timedelta

from app.services.astro.ephemeris import DATE_ONLY_MODE, report_chart_data
from app.services.astro.numerology import pair_numerology_snapshot, personal_practice_zone
from app.services.astro.relationship import compare_birth_charts
from app.services.astro.solar_options import SOLAR_PRODUCTS
from app.services.reports.calculation_facts import report_calculation_at
from app.services.reports.career import (
    CAREER_PRODUCT, CAREER_WORKSHEET_EXAMPLE, CAREER_WORKSHEET_ROWS, CAREER_WORKSHEET_SETUP, CAREER_WORKSHEET_TITLE,
)
from app.services.reports.child_observations import child_observation_sheet
from app.services.reports.finance_focus import FINANCE_FOCUS_LABELS, FINANCE_PRODUCT, date_only_spending_rule, finance_calendar_focus
from app.services.reports.finance_worksheet import finance_trial_worksheet, vip_finance_worksheet
from app.services.reports.month_practice import report_numerology
from app.services.reports.pair_conversation import pair_conversation
from app.services.reports.practice_plan import practice_plan
from app.services.reports.relationship_practice import relationship_practice
from app.services.reports.solar_review import solar_month_planner, solar_review_schedule
from app.services.reports.vip_start import VIP_PRODUCT


def report_snapshot(
    astro: dict, profile: dict, *, product_code: str, finance_focus: str | None = None, child_focus: str | None = None,
    now: datetime | None = None, finance_trial: dict | None = None,
) -> dict | None:
    """Одинаково комплектует оплаченный отчёт и предпросмотр."""
    data = report_chart_data(astro) or {}
    if product_code == FINANCE_PRODUCT:
        date_only = data.get("mode") == DATE_ONLY_MODE and finance_focus is None
        spending_rule = date_only_spending_rule(data) if date_only and (
            not finance_trial or finance_trial["focus"] == "spending"
        ) else None
        calendar_focus = finance_calendar_focus(data) if finance_focus is None and not date_only and not finance_trial else None
        selected_focus = finance_trial["focus"] if finance_trial else ("spending" if date_only else finance_focus or calendar_focus)
        worksheet = finance_trial_worksheet(selected_focus)
        if calendar_focus or (finance_trial and finance_trial["source"] == "calendar"):
            worksheet["timeline"] = "Первый замер внеси в первую неделю. В третью сравни его с повторным."
        if spending_rule:
            worksheet["setup"] = ("Выбери одну категорию расходов и сравни два периода по семь дней. "
                                  f"Во второй неделе испытай одно правило. {spending_rule[1]}")
        data["finance_worksheet"] = worksheet
        if finance_trial:
            data["finance_trial"] = finance_trial
        if finance_focus in FINANCE_FOCUS_LABELS:
            data["finance_focus"] = {"code": finance_focus, "label": FINANCE_FOCUS_LABELS[finance_focus]}
    elif product_code == VIP_PRODUCT:
        data["finance_worksheet"] = vip_finance_worksheet(data)
    elif product_code == CAREER_PRODUCT:
        data["career_worksheet"] = {
            "title": CAREER_WORKSHEET_TITLE, "setup": CAREER_WORKSHEET_SETUP,
            "rows": CAREER_WORKSHEET_ROWS, "example": CAREER_WORKSHEET_EXAMPLE,
        }
    calculated_zone = (astro.get("input") or {}).get("timezone") if data.get("natal") else None
    zone = calculated_zone or profile.get("timezone")
    local_reference = None
    if now is not None:
        reference = now if now.tzinfo is not None else now.replace(tzinfo=UTC)
        local_zone = personal_practice_zone(zone)
        local_reference = reference.astimezone(local_zone)
        data["calculation_reference"] = {"at": local_reference.isoformat(timespec="seconds"), "timezone": str(local_zone)}
    month_focus = (finance_trial["focus"] if finance_trial else finance_focus) if product_code == FINANCE_PRODUCT else child_focus
    if numerology := report_numerology(profile.get("birth_date"), zone, product_code,
                                      now=local_reference, focus=month_focus):
        data["numerology"] = numerology
    if product_code == "child_report":
        today = local_reference.date() if local_reference is not None else None
        if observations := child_observation_sheet(profile.get("birth_date"), focus=child_focus, today=today):
            data["child_observations"] = observations
    if product_code in SOLAR_PRODUCTS:
        if calendar := solar_review_schedule(astro.get("transit_calendar")):
            data["solar_reviews"] = calendar
            if planner := solar_month_planner(calendar, profile.get("birth_date"), solar=data.get("solar")):
                data["solar_months"] = planner
    if plan := practice_plan(product_code, snapshot=data):
        data["practice_plan"] = plan
        if product_code == "relationship_report":
            data["relationship_practice"] = relationship_practice(plan[1], paired=False, chart_data=data)
    return data or None


def pair_report_snapshot(primary: dict, first: dict, second: dict, *, now: datetime | None = None) -> dict | None:
    """Добавляет к личному отчёту расчёты пары и фиксирует совместный план."""
    comparison = compare_birth_charts(primary, second, include_birth_time_comparison=True)
    if not comparison:
        return None
    data = {**primary, **comparison}
    reference = report_calculation_at(primary)
    issued_at = reference or now
    data["pair_conversation"] = pair_conversation(
        comparison["comparison"], example_review_on=issued_at.date() + timedelta(days=7) if issued_at else None,
    )
    zone = primary["calculation_reference"].get("timezone") if reference else None
    numbers = pair_numerology_snapshot(
        first.get("birth_date"), second.get("birth_date"), zone or first.get("timezone"), now=now or reference,
    )
    if numbers:
        data["pair_numerology"] = numbers
    data["practice_plan"] = practice_plan("relationship_report", snapshot=data, paired=True)
    data["relationship_practice"] = relationship_practice(
        data["practice_plan"][3], paired=True, pair_example=data["pair_conversation"].get("worked_example"),
    )
    return data
