"""Помогает начать работу с выданным отчётом и сохраняет краткий ответ."""

from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Order
from app.models.report import Report, ReportFirstStepFeedback
from app.services.reports.career import CAREER_PRODUCT
from app.services.reports.interactive_practice import has_report_practice

FirstStepAnswer = Literal["found", "example", "find"]
FIRST_STEP_QUESTION = "Удалось выбрать первый шаг?"
FIRST_STEP_CHOICES = {"found": "Да, шаг понятен", "example": "Нужен пример", "find": "Где упражнение?"}
FIRST_STEP_ACTION = "К первому упражнению"
FIRST_STEP_CALLBACK = "rfirst:"

EXAMPLES = {
    CAREER_PRODUCT: "Сравнить анализ обращений и наставничество. В каждой роли выбрать задание на 45 минут и заранее записать общий критерий.",
    "finance_report": "На этой неделе записать сумму покупок в одной категории и сравнить её с прошлой неделей.",
    "relationship_report": "Выбрать один разговор и заранее записать конкретную просьбу, которую можно выполнить.",
    "child_report": "Дважды начать знакомое занятие и заметить, сколько подсказок ребёнку понадобится каждый раз.",
    "solar_year_report": "Выбрать один приоритет на месяц и записать, по какому наблюдаемому результату будет виден прогресс.",
    "vip_all_reports": "Выбрать одну тему на неделю и записать одно действие, которое поместится в ближайшие два дня.",
}
FINANCE_EXAMPLES = {
    "income": "Сформулировать одну идею услуги и спросить трёх знакомых, как они сейчас решают эту задачу.",
    "work": "Записать условия одной рабочей задачи заранее и посчитать, сколько уточнений понадобилось.",
}


def first_step_available(report: Report, order: Order) -> bool:
    """Оставляет вопрос в готовых оплаченных отчётах с личным планом."""
    return (order.status == "completed" and order.amount > 0 and report.quality_status in (None, "passed")
            and has_report_practice(report))


def _first_step_example(report: Report, order: Order) -> str:
    """Выбирает готовый пример для программы и выбранной задачи."""
    if report.product_code == "relationship_report" and order.partner_profile_id:
        return "Вместе выбрать одну короткую просьбу на неделю и договориться, когда обсудите, как она сработала."
    if report.product_code == "finance_report" and order.finance_focus in FINANCE_EXAMPLES:
        return FINANCE_EXAMPLES[order.finance_focus]
    return EXAMPLES[report.product_code]


async def first_step_feedback(session: AsyncSession, report: Report, order: Order) -> dict | None:
    """Готовит вопрос, сохранённый выбор и конкретную подсказку."""
    if not first_step_available(report, order):
        return None
    entry = await session.get(ReportFirstStepFeedback, report.id, populate_existing=True)
    answer = entry.answer if entry else None
    message = {
        "found": "Сохрани выбранный шаг рядом с первым упражнением, чтобы вернуться к нему на сверке.",
        "find": "Открой первую неделю плана. В ней есть задание и поле для записи результата.",
        "example": _first_step_example(report, order),
    }.get(answer)
    return {"question": FIRST_STEP_QUESTION, "choices": FIRST_STEP_CHOICES, "answer": answer,
            "message": message, "action": FIRST_STEP_ACTION}


async def save_first_step_feedback(session: AsyncSession, report_id: int, answer: FirstStepAnswer | None) -> None:
    """Обновляет единственный ответ после проверки и блокировки заказа."""
    entry = await session.get(ReportFirstStepFeedback, report_id, populate_existing=True)
    if answer is None:
        if entry is not None:
            await session.delete(entry)
    elif entry is None:
        session.add(ReportFirstStepFeedback(report_id=report_id, answer=answer))
    else:
        entry.answer = answer
