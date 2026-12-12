"""Кнопки перехода от готового PDF к личной практике в Telegram."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from app.models.report import Report
from app.services.reports.career import CAREER_PRODUCT
from app.services.reports.finance_calendar import finance_calendar_payload
from app.services.reports.first_step_feedback import FIRST_STEP_CALLBACK
from app.services.reports.interactive_practice import has_report_practice, interactive_practice
from app.services.reports.month_journal import report_months
from app.services.reports.order_history import can_read_saved_report
from app.services.reports.practice_exercises import practice_exercises
from app.services.reports.practice_links import (
    finance_review_callback,
    miniapp_practice_url,
    month_report_callback,
    practice_exercise_callback,
    practice_report_callback,
    solar_journal_callback,
)
from app.services.reports.solar_review import get_solar_months


def report_action_buttons(report: Report, *, numbered: bool = False) -> list[InlineKeyboardButton]:
    """Добавляет личный план и годовой дневник в чате."""
    if not has_report_practice(report):
        return []
    buttons = [InlineKeyboardButton(
        text=f"План #{report.id}" if numbered else "Открыть мой план", callback_data=practice_report_callback(report.id),
    )]
    if get_solar_months(report):
        buttons.append(InlineKeyboardButton(
            text=f"Дневник #{report.id}" if numbered else "Годовой дневник", callback_data=solar_journal_callback(report.id),
        ))
    return buttons


def report_delivery_keyboard(
    report: Report, telegram_id: int, *, order_status: str | None = None,
) -> InlineKeyboardMarkup | None:
    """Прикрепляет переходы к чтению и упражнениям к личной выдаче PDF."""
    if telegram_id <= 0:
        return None
    rows = []
    if buttons := report_action_buttons(report):
        rows.append(buttons)
    periods = [button for button in (report_month_button(report), report_finance_button(report), report_exercise_button(report)) if button]
    if periods:
        rows.append(periods)
    if reading := report_reading_button(report, order_status):
        rows.append([reading])
    if order_status == "completed" and has_report_practice(report) and report.quality_status in (None, "passed"):
        rows.append([InlineKeyboardButton(text="Первый шаг", callback_data=f"{FIRST_STEP_CALLBACK}{report.id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


def report_reading_button(
    report: Report, order_status: str | None, *, numbered: bool = False, aspect: str | None = None,
    house: str | None = None,
) -> InlineKeyboardButton | None:
    """Открывает сохранённый текст покупателя в читалке Mini App."""
    if report.product_code == "free_mini_report" or not can_read_saved_report(
        order_status, report.status, report.quality_status, bool((report.content_text or "").strip()),
    ):
        return None
    if url := miniapp_practice_url(report.bot_id, report.id, section="reading", aspect=aspect, house=house):
        label = f"Читать отчёт #{report.id}" if numbered else "Читать отчёт в Mini App"
        if aspect:
            label = "Открыть аспект в Mini App"
        elif house:
            label = "Открыть наблюдение в Mini App"
        return InlineKeyboardButton(text=label, web_app=WebAppInfo(url=url))
    return None


def report_month_button(report: Report, *, numbered: bool = False) -> InlineKeyboardButton | None:
    """Даёт доступ к месяцам по сохранённому расчёту прямо в чате."""
    if report_months(report):
        return InlineKeyboardButton(text=f"Месяцы #{report.id}" if numbered else "Месяцы отчёта",
                                    callback_data=month_report_callback(report.id))
    return None


def report_finance_button(report: Report, *, numbered: bool = False) -> InlineKeyboardButton | None:
    """Показывает финансовые даты только для готового отчёта с расчётом."""
    if has_report_practice(report) and finance_calendar_payload(report):
        return InlineKeyboardButton(text=f"Даты #{report.id}" if numbered else "Финансовые даты",
                                    callback_data=finance_review_callback(report.id))
    return None


def report_exercise_button(report: Report, *, numbered: bool = False) -> InlineKeyboardButton | None:
    """Даёт перейти к первому пошаговому листу прямо от сообщения с PDF."""
    if report.product_code not in {CAREER_PRODUCT, "child_report", "relationship_report"} or not isinstance(report.chart_data, dict):
        return None
    paired = bool(report.chart_data.get("pair_conversation") or report.chart_data.get("comparison"))
    plan = interactive_practice(report, None, paired=paired)
    if plan and (sheets := practice_exercises(plan)):
        first = sheets[0]
        return InlineKeyboardButton(text=f"Упражнение #{report.id}" if numbered else first.title,
                                    callback_data=practice_exercise_callback(report.id, first.key))
    return None
