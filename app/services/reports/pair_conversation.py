"""Лист для совместного разговора по одной теме из парного отчёта."""

from datetime import date

from app.services.reports.pair_worked_examples import pair_worked_example

PAIR_CONVERSATION_MARKER = "Отношения · Десять минут для разговора"
PAIR_CHECKIN_DATE_HINT = (
    "Запишите полную дату и признак результата. Например, 15.12.2026 · оба вовремя узнали о переносе."
)

PAIR_CONVERSATION_STEPS = (
    ("Мой взгляд", 2, "Назовите один факт и одну просьбу. Второй участник пересказывает, как её понял."),
    ("Взгляд партнёра", 2, "Поменяйтесь ролями. Спросите, что было важно партнёру в том же эпизоде."),
    ("Общий шаг", 3, "Выберите одно действие, которое обоим удобно попробовать на этой неделе."),
    ("Дата и признак результата", 3, PAIR_CHECKIN_DATE_HINT),
)


def pair_conversation(comparison: dict, *, example_review_on: date | None = None) -> dict:
    """Связывает лист с тем же упражнением, что и вторая неделя плана."""
    practices = comparison.get("practices") or ()
    first = practices[0] if practices else {
        "title": "Одна общая задача",
        "basis": None,
        "situation": "Возьмите один небольшой бытовой вопрос, который касается вас обоих.",
        "question": next(iter(comparison.get("questions") or ()), "Какой результат подойдёт каждому из вас?"),
        "result": "Одна договорённость и наблюдение, по которому вы сверите её на неделе.",
    }
    steps = [
        {"label": label, "minutes": minutes, "instruction": instruction}
        for label, minutes, instruction in PAIR_CONVERSATION_STEPS
    ]
    conversation = {
        "week": 2,
        "topic": first["title"],
        "basis": first["basis"],
        "situation": first["situation"],
        "question": first["question"],
        "result": first["result"],
        "steps": steps,
    }
    if example_review_on is not None:
        conversation["worked_example"] = pair_worked_example(first["title"], example_review_on)
    return conversation_for_practice(conversation)


def conversation_for_practice(conversation: dict) -> dict:
    """Обновляет подсказку и формат черновика, не меняя сохранённую тему разговора."""
    steps = [
        {**step, "instruction": PAIR_CHECKIN_DATE_HINT} if step["label"] == "Дата и признак результата" else step
        for step in conversation["steps"]
    ]
    return {
        **conversation, "steps": steps, "note_marker": PAIR_CONVERSATION_MARKER,
        "note_template": "\n".join([PAIR_CONVERSATION_MARKER, *(f"{step['label']} —" for step in steps)]),
    }
