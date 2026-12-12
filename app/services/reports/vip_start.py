"""Подбирает варианты первого шага из купленного плана VIP."""

from collections.abc import Sequence

from app.services.reports.practice_exercises import render_exercise_note, vip_goal_exercise

VIP_PRODUCT = "vip_all_reports"
TOPICS = ("Финансы и работа", "Отношения", "Цель года")


def vip_start(
    product_code: str, steps: Sequence[dict[str, str]] | None, numerology: dict | None,
) -> dict | None:
    """Связывает три тематических упражнения и вопрос личного месяца."""
    if product_code != VIP_PRODUCT or not steps or len(steps) != 4:
        return None
    choices = [
        {
            "topic": topic, "week": week, "basis": step.get("basis"),
            "action": step["action"], "result": step["result"],
            "note_template": "\n\n".join((
                f"Мой первый шаг · {topic}",
                "Что и когда сделаю —",
                "Сколько времени выделю —",
                "Если не получится, попробую —",
                "Когда и по какому факту проверю результат —",
            )),
        }
        for week, (topic, step) in enumerate(zip(TOPICS, steps[:3], strict=True), 1)
    ]
    months = (numerology or {}).get("months") or []
    first = months[0] if months else {}
    fields = ("label", "formula", "question")
    month = (
        {field: first[field] for field in fields}
        if isinstance(first, dict) and all(isinstance(first.get(field), str) and first[field] for field in fields)
        else None
    )
    goal = vip_goal_exercise(steps[3])
    return {
        "choices": choices, "month": month,
        "goal": {
            "title": goal.title, "fields": goal.fields, "step": steps[3],
            "week": goal.week, "note_marker": goal.marker,
            "note_template": render_exercise_note(goal, "", [""] * len(goal.fields)),
        },
    }
