"""Готовит личную просьбу или сверку договорённости для отчёта об отношениях."""

from app.services.reports.relationship_request_examples import DEFAULT_REQUEST_EXAMPLE, REQUEST_EXAMPLES


PAIR_AGREEMENT_OBSERVATIONS = ("Что заметил первый участник", "Что заметил второй участник")
_PAIR_AGREEMENT_FIELDS = (
    ("Общий шаг", "Вспомните, где вы попробовали согласованное действие."),
    (PAIR_AGREEMENT_OBSERVATIONS[0], "Первый участник называет один заметный результат или приводит пример."),
    (PAIR_AGREEMENT_OBSERVATIONS[1], "Второй участник записывает своё наблюдение о той же ситуации."),
    ("Следующая проба", "Выберите одно условие, которое хочется сохранить или изменить вдвоём."),
)


def pair_agreement_for_practice(sheet: dict) -> dict:
    """Обновляет поля сверки в личном плане, сохраняя тему из выданного отчёта."""
    activity = sheet["activity"]
    labels = [label for label, _ in _PAIR_AGREEMENT_FIELDS] + ["Дата сверки"]
    return {
        **sheet,
        "fields": [{"label": label, "guidance": guidance} for label, guidance in _PAIR_AGREEMENT_FIELDS],
        "comparison_hint": "Запишите наблюдение каждого рядом с его ответом в первом разговоре.",
        "activity": {
            **activity,
            "note_template": "\n".join([activity["note_marker"], *(f"{label} —" for label in labels)]),
        },
    }


def request_review(relationship: dict | None = None) -> dict:
    """Готовит вопросы четвёртой недели для сверки личной просьбы."""
    heading = "Как сработала просьба"
    intro = "Вернись к просьбе из второй недели и вспомни, что было дальше."
    fields = [
        {"label": "Что получилось", "guidance": "Что собеседник сказал или сделал в похожей ситуации? Приведи один пример."},
        {"label": "Что повторю или уточню", "guidance": "Выбери одно действие, которое стоит повторить, или одну деталь, которую ты уточнишь."},
        {"label": "Когда вернусь к записи", "guidance": "Назови дату или следующую похожую ситуацию, когда проверишь выбранное действие."},
    ]
    case = (relationship or {}).get("worked_case") or {}
    review_examples = case.get("review", DEFAULT_REQUEST_EXAMPLE.review)
    for field, example in zip(fields, review_examples, strict=True):
        field["example"] = example
    marker = f"Отношения · {heading}"
    return {
        "heading": heading, "intro": intro, "fields": fields,
        "case_title": case.get("title", DEFAULT_REQUEST_EXAMPLE.title),
        "decision": (
            "Если просьба сработала, сохрани одно удобное условие. Если собеседник предложил другое, сравни варианты. "
            "Если просьба ему не подходит, запиши, что можешь решить со своей стороны."
        ),
        "activity": {
            "week": 4, "action": "Записать итог просьбы", "note_marker": marker,
            "note_template": "\n".join([marker, *(f"{field['label']} —" for field in fields)]),
        },
    }


def relationship_practice(
    step: dict, *, paired: bool, chart_data: dict | None = None, pair_example: dict | None = None,
) -> dict:
    """Берёт направление из сохранённого упражнения и добавляет вопросы для записи."""
    worked_case = None
    if paired:
        heading = "Сверка договорённости"
        action = "Записать итог сверки"
        fields = []
        example = " ".join(pair_example["review"]) if pair_example else (
            "Договорились заранее писать об опоздании. Одному стало проще планировать вечер, другому было трудно "
            "писать в дороге. Решили предупреждать перед выездом и обсудить, как это работает, в воскресенье."
        )
    else:
        heading = "Одна ясная просьба"
        action = "Подготовить свою просьбу"
        fields = [
            {"label": "Факт", "guidance": "Опишите один недавний эпизод, который можно было увидеть или услышать."},
            {"label": "Реакция", "guidance": "Назовите, что вы почувствовали и что для вас было важно."},
            {"label": "Просьба", "guidance": "Предложите конкретное действие или время. Оставьте возможность выбрать другой вариант."},
            {"label": "Отклик", "guidance": "После разговора запишите ответ и то, о чём удалось договориться."},
        ]
        natal = (chart_data or {}).get("natal") or {}
        mercury = (natal.get("positions") or {}).get("Меркурий") or {}
        case = REQUEST_EXAMPLES.get(mercury.get("sign"), DEFAULT_REQUEST_EXAMPLE)
        for field, sample in zip(fields, case.request, strict=True):
            field["example"] = sample
        worked_case = {"title": case.title, "review": list(case.review)}
        example = ""
    labels = [field["label"] for field in fields]
    marker = f"Отношения · {heading}"
    sheet = {
        "heading": heading, "basis": step.get("basis") if not paired else None,
        "lead": None if paired else "Подготовьте одну просьбу и оставьте место для ответа собеседника.",
        "intro": step["action"], "fields": fields, "example": example,
        **({"worked_case": worked_case} if worked_case else {}),
        "activity": {
            "week": 4 if paired else 2, "action": action, "note_marker": marker,
            "note_template": "\n\n".join([marker, *(f"{label} —" for label in labels)]),
        },
    }
    return pair_agreement_for_practice(sheet) if paired else sheet
