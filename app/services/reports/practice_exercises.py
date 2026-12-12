"""Собирает пошаговые упражнения из листов, сохранённых в купленном отчёте."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date
from hashlib import sha256
from typing import TYPE_CHECKING

from app.services.reports.career import CAREER_PRODUCT, CAREER_WEEKS

from app.services.reports.child_observations import OBSERVATION_DECISION, OBSERVATION_MARKER
from app.services.reports.finance_measurements import (
    MEASUREMENT_WEEKS,
    METRICS,
    compare_measurements,
    measurement_values,
    metric_label,
    normalize_measurements,
)
from app.services.reports.pair_conversation import PAIR_CONVERSATION_MARKER
from app.services.reports.relationship_practice import PAIR_AGREEMENT_OBSERVATIONS, request_review
from app.utils.dates import parse_practice_date

FINANCE_FOLLOWUP_FIELD_LIMIT = 160
FINANCE_CONTROL = "fincontrol"
PAIR_AGREEMENT = "agreement"
PAIR_AGREEMENT_FIELD_LIMIT = 150

if TYPE_CHECKING:
    from app.services.reports.interactive_practice import InteractivePractice


@dataclass(frozen=True, slots=True)
class PracticeExercise:
    """Один лист с вопросами и неделей, в итог которой попадают ответы."""

    key: str
    week: int
    title: str
    marker: str
    intro: tuple[str, ...]
    fields: tuple[tuple[str, str], ...]
    measurement_focus: str | None = field(default=None, repr=False)

    @property
    def version(self) -> str:
        """Связывает черновик с текстом именно этого листа."""
        return sha256(repr(self).encode("utf-8")).hexdigest()[:24]


def practice_exercises(
    plan: InteractivePractice, entries: dict[int, dict] | None = None,
) -> tuple[PracticeExercise, ...]:
    """Даёт листы наблюдений и числовые формы из подходящего отчёта."""
    if plan.product_code == CAREER_PRODUCT:
        return tuple(career_exercise(index, step) for index, step in enumerate(plan.steps, start=1))
    vip_goal = (vip_goal_exercise(plan.steps[3]),) if plan.vip_start else ()
    if plan.finance_worksheet:
        measurements = finance_measurement_exercises(plan.finance_worksheet)
        if measurements:
            repeat = measurements[-1]
            control = finance_control_exercise(repeat, (entries or {}).get(repeat.week, {}).get("text", ""))
            followup = _finance_followup(plan.finance_worksheet, repeat.week)
            return (*measurements, followup, *((control,) if control else ()), *vip_goal)
        return vip_goal
    if child := plan.child_observations:
        first = child_observation_exercise(child)
        if not (review := child.get("support_review")):
            return (first,)
        support = support_exercise(review)
        repeat = child_support_result_exercise(child, entries or {})
        return (first, support, repeat) if repeat else (first, support)

    exercises = []
    if conversation := plan.pair_conversation:
        exercises.append(pair_conversation_exercise(conversation))
    if relationship := plan.relationship_practice:
        paired = relationship["activity"]["week"] == 4
        exercises.append(relationship_exercise(relationship, "agreement" if paired else "request"))
        if not paired:
            exercises.append(relationship_exercise(request_review(relationship), "requestreview"))
    return (*exercises, *vip_goal)


def career_exercise(week: int, step: dict[str, str]) -> PracticeExercise:
    """Собирает лист выбранной недели из одинаковых полей обеих проб."""
    measurements = (
        ("Роль и задание", "Какую роль проверял и какой результат подготовил?"),
        ("Время и результат", "Сколько минут заняла проба и выполнился ли общий критерий?"),
        ("Отклик и готовность повторить", "Что сказал собеседник? Поставь оценку от 1 до 5."),
        ("Условия", "Что повлияло на то, как прошла проба?"),
    )
    fields = {
        1: (("Первая роль и задание", "Что можно сделать за 45 минут?"),
            ("Вторая роль и задание", "Какую сопоставимую задачу можно попробовать?"),
            ("Общий критерий и условие", "Как проверишь оба результата и какое условие тебе важно?")),
        2: measurements,
        3: measurements,
        4: (("Как сравнились пробы", "Что показали оба результата и отзывы?"),
            ("Следующая проба", "Что стоит попробовать, повторить или уточнить?"),
            ("Дата и признак", "Укажи полную дату и факт для проверки. Например, 15 декабря 2026 · коллега сам назвал первый шаг.")),
    }
    stable_title = CAREER_WEEKS[week - 1][0]
    return PracticeExercise(
        f"career{week}", week, step["title"], f"Карьера · {stable_title}", (step["action"],), fields[week],
    )


def vip_goal_exercise(step: dict[str, str]) -> PracticeExercise:
    """Объединяет годовую цель, время, расходы и договорённость в одном листе."""
    return PracticeExercise(
        "vipgoal", 4, "План одной цели", "VIP · План одной цели",
        tuple(filter(None, (step.get("basis"), step["action"], step["result"]))),
        (
            ("Шаг к годовой цели", "Что можно сделать за ближайшие две недели?"),
            ("Время и бюджет", "Сколько часов и денег готов выделить? Если расходы не нужны, запиши ноль."),
            ("Договорённость", "С кем и о чём нужно договориться, чтобы сделать шаг?"),
            ("Дата и признак результата", "В какой день проверишь итог и какой факт покажет, что шаг выполнен?"),
        ),
    )


def solar_quarter_exercise(step: dict[str, str]) -> PracticeExercise:
    """Раскладывает первый квартальный шаг соляра на короткую запись и сверку."""
    return PracticeExercise(
        "solarquarter", 1, "Приоритет на квартал", "Соляр · Приоритет на квартал",
        tuple(filter(None, (step.get("basis"), step["action"], step["result"]))),
        (
            ("Задача на квартал", "Что хочешь изменить в теме из карты соляра?"),
            ("Признак результата", "Запиши, как обстоят дела сейчас и какое изменение сможешь заметить."),
            ("Первый шаг", "Какое небольшое действие начнёшь в ближайшие семь дней?"),
            ("Дата сверки", "В какой день проверишь, появился ли выбранный признак?"),
        ),
    )


def relationship_exercise(relationship: dict, key: str) -> PracticeExercise:
    """Сохраняет одинаковые подписи в личном плане и пошаговом чате."""
    activity = relationship["activity"]
    fields = tuple((field["label"], field["guidance"]) for field in relationship["fields"])
    if key == "agreement":
        fields += (("Дата сверки", "В какой день вы проверите результат следующей пробы?"),)
    case_label = "Просьба" if key == "request" else "Что получилось"
    sample = next((field.get("example") for field in relationship["fields"] if field["label"] == case_label), None)
    example = f"Пример. {sample}" if sample else relationship.get("example")
    return PracticeExercise(
        key, activity["week"], relationship["heading"], activity["note_marker"],
        tuple(filter(None, (relationship.get("lead"), relationship["intro"], example))),
        fields,
    )


def request_review_view(relationship: dict | None, entries: dict[int, dict]) -> dict | None:
    """Возвращает сверку просьбы и заполненные поля из личного листа второй недели."""
    if not relationship or relationship["activity"]["week"] != 2:
        return None
    source = relationship_exercise(relationship, "request")
    note = entries.get(source.week, {}).get("text", "")
    answers = _saved_answers(source, note)
    previous = [
        {"label": label, "value": value}
        for (label, _), value in zip(source.fields, answers, strict=True)
        if label in {"Просьба", "Отклик"} and value
    ]
    return {**request_review(relationship), "previous": previous}


def pair_conversation_exercise(conversation: dict) -> PracticeExercise:
    """Использует те же подписи полей в Telegram и редакторе личного плана."""
    example = conversation.get("worked_example")
    demonstration = f"Вымышленный пример · {example['title']}\nОбщий шаг · {example['conversation'][2]}" if example else None
    return PracticeExercise(
        "talk", conversation["week"], "Десять минут для разговора", PAIR_CONVERSATION_MARKER,
        tuple(filter(None, (conversation["topic"], conversation.get("basis"), conversation["situation"],
                            conversation["question"], conversation["result"], demonstration))),
        tuple((step["label"], f"{step['minutes']} мин · {step['instruction']}") for step in conversation["steps"]),
    )


def _legacy_exercise_block(sheet: PracticeExercise, note: str) -> tuple[int | None, list[str]]:
    """Читает старый веб-шаблон с отдельными полями по порядку."""
    labels = [label for label, _ in sheet.fields]
    blocks = note.split("\n\n")
    for start in range(len(blocks) - len(labels) + 1):
        lines = [block.split("\n", 1) for block in blocks[start:start + len(labels)]]
        if all(
            line[0] in (label, f"{label} —") or line[0].startswith((f"{label} — ", f"{label}: "))
            for line, label in zip(lines, labels, strict=True)
        ):
            return start, [
                "\n".join(filter(None, (line[0].removeprefix(label).lstrip(" :—"), *line[1:]))).strip()
                for line, label in zip(lines, labels, strict=True)
            ]
    return None, [""] * len(labels)


def _saved_answers(sheet: PracticeExercise, note: str) -> list[str]:
    """Читает заполненный лист, включая старые записи из веб-формы без маркера."""
    index, answers = exercise_answers(sheet, note)
    if index is None and note:
        return _legacy_exercise_block(sheet, note)[1]
    return answers


def child_observation_exercise(child: dict) -> PracticeExercise:
    """Использует одну разметку эпизодов при сохранении и повторной сверке."""
    topics = " · ".join(filter(None, (child["age_band"], child.get("focus_label"))))
    ordinary = "Когда и при каких обстоятельствах это было? Что сделал или сказал ребёнок?"
    changed = "Что изменили в похожей ситуации? Что сделал или сказал ребёнок?"
    fields = tuple((label, ordinary if index < 2 else changed) for index, label in enumerate(child["rows"]))
    return PracticeExercise(
        "obs", child["week"], "Лист наблюдений", OBSERVATION_MARKER,
        (f"Упражнение для взрослого · {topics}", child["situation"], child["change"], child["observe"],
         f"Пример · {child['example']}"),
        (*fields, (OBSERVATION_DECISION, "Что попробуешь ещё раз или что упростишь?")),
    )


def support_exercise(review: dict) -> PracticeExercise:
    """Собирает поля четвёртой недели детского отчёта."""
    activity = review["activity"]
    return PracticeExercise(
        "support", activity["week"], review["heading"], activity["note_marker"],
        (review["action"], f"Пример · {review['example']}"),
        (("В обычных эпизодах", "Что удалось заметить в похожих ситуациях без изменения?"),
         ("С новым условием", "Что произошло, когда изменили одно условие?"),
         ("Что стоит повторить", "Какой один шаг стоит проверить в следующий раз?"),
         ("Дата сверки", "В какой день вернёшься к наблюдениям? Укажи день, месяц и год, чтобы скачать событие.")),
    )


def _saved_checkin_day(value: str) -> date | None:
    """Читает полную дату, которая при повторном открытии относится к тому же дню."""
    if re.search(r"[0-9]{4}", value):
        try:
            day = parse_practice_date(value, date.min)
        except ValueError:
            return None
        if 1900 <= day.year <= 2100:
            return day
    return None


def _checkin_date_and_criterion(value: str) -> tuple[date | None, str]:
    """Разделяет полную дату сверки и необязательный видимый признак результата."""
    date_text, *criteria = re.split(r"\s*[·;]\s*|\s+[—–]\s+", value, maxsplit=1)
    day = _saved_checkin_day(date_text)
    if day is None:
        return None, value
    return day, criteria[0] if criteria else ""


def parse_pair_checkin_day(value: str) -> date:
    """Требует полную дату, которую можно снова открыть из календаря."""
    if day := _saved_checkin_day(value):
        return day
    raise ValueError("Укажи полную дату, например 15.12.2026.")


def career_checkin(plan: InteractivePractice, entries: dict[int, dict]) -> dict | None:
    """Берёт решение из заполненного листа четвёртой недели карьерного отчёта."""
    if plan.product_code != CAREER_PRODUCT or not (entry := entries.get(4)):
        return None
    index, (observed, step, timing) = exercise_answers(career_exercise(4, plan.steps[3]), entry["text"])
    if index is None or not step or not entry.get("revision"):
        return None
    day, criterion = _checkin_date_and_criterion(timing)
    return {
        "observed": observed, "step": step, "criterion": criterion, "revision": entry["revision"],
        "day": day.isoformat() if day else None,
    }


def child_support_checkin(observations: dict | None, entries: dict[int, dict]) -> dict | None:
    """Выделяет выбранную поддержку и дату из сохранённой сверки четвёртой недели."""
    if not observations or not (review := observations.get("support_review")):
        return None
    sheet = support_exercise(review)
    note = entries.get(sheet.week, {}).get("text", "")
    answers = _saved_answers(sheet, note)
    step, date_text = answers[-2:]
    if not step and not date_text:
        return None
    day = _saved_checkin_day(date_text)
    return {"step": step, "day": day.isoformat() if day else None}


def child_support_result_exercise(observations: dict | None, entries: dict[int, dict]) -> PracticeExercise | None:
    """Открывает отдельный итог для выбранного способа поддержки и полной даты."""
    checkin = child_support_checkin(observations, entries)
    if not checkin or not checkin["day"] or not checkin["step"]:
        return None
    day = date.fromisoformat(checkin["day"])
    return PracticeExercise(
        "supportresult", observations["support_review"]["activity"]["week"], "Итог повторной сверки",
        "Детский разбор · Итог повторной сверки",
        (f"Сверка · {day:%d.%m.%Y}", f"Что хотели повторить · {checkin['step']}"),
        (("Что заметили при повторе", "Что ребёнок сделал или сказал в похожей ситуации? Что сделал взрослый?"),
         ("Что попробуете дальше", "Что из этого способа стоит оставить, изменить или обсудить с ребёнком?")),
    )


def child_support_view(observations: dict | None, entries: dict[int, dict]) -> dict | None:
    """Возвращает два набора сохранённых эпизодов и решение первой недели."""
    if not observations or not observations.get("support_review"):
        return None
    sheet = child_observation_exercise(observations)
    note = entries.get(sheet.week, {}).get("text", "")
    answers = _saved_answers(sheet, note)
    if not any(answers):
        return None
    groups = [
        {"title": title, "episodes": [
            {"number": number + 1, "text": answer}
            for number, answer in enumerate(answers[start:start + 2]) if answer
        ]}
        for title, start in (("Как обычно", 0), ("С изменением", 2))
    ]
    return {"groups": groups, "decision": answers[-1]}


def pair_checkin_view(conversation: dict | None, entries: dict[int, dict]) -> dict | None:
    """Выделяет исходную договорённость и полную дату из сохранённого разговора."""
    if not conversation:
        return None
    sheet = pair_conversation_exercise(conversation)
    note = entries.get(sheet.week, {}).get("text", "")
    answers = _saved_answers(sheet, note)
    responses = dict(zip((label for label, _ in sheet.fields), answers, strict=True))
    step = responses.get("Общий шаг", "")
    outcome = responses.get("Дата и признак результата", "")
    if not step and not outcome:
        return None
    day, criterion = _checkin_date_and_criterion(outcome)
    return {
        "day": day.isoformat() if day is not None else None, "step": step,
        "criterion": criterion,
    }


def pair_agreement_finished(relationship: dict, entries: dict[int, dict]) -> bool:
    """Закрывает сверку после двух наблюдений или сохранённого общего итога."""
    sheet = relationship_exercise(relationship, PAIR_AGREEMENT)
    note = entries.get(sheet.week, {}).get("text", "")
    responses, older = _pair_agreement_answers(sheet, note)
    return _pair_agreement_complete(responses, older)


def _pair_agreement_complete(responses: dict[str, str], older: dict[str, str]) -> bool:
    """Сохраняет завершённый статус как для совместного, так и для раздельного итога."""
    return bool(older["Каждый взгляд"]) or all(responses[label] for label in PAIR_AGREEMENT_OBSERVATIONS)


def _pair_agreement_answers(sheet: PracticeExercise, note: str) -> tuple[dict[str, str], dict[str, str]]:
    """Читает раздельные ответы и общий итог из двух прежних форматов."""
    answers = _saved_answers(sheet, note)
    responses = dict(zip((label for label, _ in sheet.fields), answers, strict=True))
    first, _, _, *rest = sheet.fields
    old_sheet = replace(sheet, fields=(first, ("Каждый взгляд", ""), *rest))
    older = _saved_answers(old_sheet, note)
    return responses, dict(zip((label for label, _ in old_sheet.fields), older, strict=True))


def pair_agreement_view(conversation: dict | None, relationship: dict | None, entries: dict[int, dict]) -> dict | None:
    """Связывает наблюдение каждого участника с его записью из второго занятия."""
    if not conversation or not relationship:
        return None
    sheet = relationship_exercise(relationship, PAIR_AGREEMENT)
    entry = entries.get(sheet.week, {})
    responses, older = _pair_agreement_answers(sheet, entry.get("text", ""))
    next_step = responses["Следующая проба"] if any(responses.values()) else older["Следующая проба"]
    before = pair_conversation_exercise(conversation)
    note = entries.get(before.week, {}).get("text", "")
    answers = _saved_answers(before, note)
    initial = dict(zip((label for label, _ in before.fields), answers, strict=True))
    previous = dict(zip(PAIR_AGREEMENT_OBSERVATIONS, ("Мой взгляд", "Взгляд партнёра"), strict=True))
    return {
        "week": sheet.week, "revision": entry.get("revision"), "field_limit": PAIR_AGREEMENT_FIELD_LIMIT,
        "legacy": older["Каждый взгляд"],
        "next_step": next_step if _pair_agreement_complete(responses, older) else "",
        "fields": [
            {"label": label, "guidance": guidance, "value": responses[label], "before": initial.get(previous.get(label), "")}
            for label, guidance in sheet.fields
        ],
    }


def pair_checkin_edit_revision(plan: InteractivePractice, entries: dict[int, dict], checkin: dict | None) -> str | None:
    """Разрешает выбор даты, пока есть шаг и сверка остаётся открытой."""
    if not plan.pair_conversation or not plan.relationship_practice or not checkin or not checkin["step"]:
        return None
    if pair_agreement_finished(plan.relationship_practice, entries):
        return None
    return entries.get(plan.pair_conversation["week"], {}).get("revision")


def pending_pair_checkin(plan: InteractivePractice, entries: dict[int, dict], checkin: dict | None) -> dict | None:
    """Возвращает срок открытой сверки и редакцию исходного разговора."""
    if checkin and checkin["day"] and (revision := pair_checkin_edit_revision(plan, entries, checkin)):
        return {"day": checkin["day"], "revision": revision}
    return None


def replace_pair_checkin_day(conversation: dict, note: str, day: date, criterion: str) -> str:
    """Меняет только дату в исходном рабочем листе, в том числе старого формата."""
    sheet = pair_conversation_exercise(conversation)
    blocks = note.split("\n\n")
    timing = " · ".join(filter(None, (day.strftime("%d.%m.%Y"), criterion)))
    label = sheet.fields[-1][0]
    index, _ = exercise_answers(sheet, note)
    if index is not None:
        split_exercise_note(sheet, note)
        *lines, _ = blocks[index].split("\n")
        blocks[index] = "\n".join((*lines, f"{label} — {timing}"))
    else:
        # Старый веб-лист мог начинаться с отдельного абзаца-заголовка.
        if note.splitlines().count(sheet.marker) > int(sheet.marker in blocks):
            raise ValueError("В записи есть незавершённый или повторяющийся блок рабочего листа.")
        index, _ = _legacy_exercise_block(sheet, note)
        if index is None:
            raise ValueError("Открой лист разговора и проверь общий шаг.")
        blocks[index + len(sheet.fields) - 1] = f"{label} — {timing}"
    return "\n\n".join(blocks)


def exercise_answers(exercise: PracticeExercise, note: str) -> tuple[int | None, list[str]]:
    """Находит только целый блок этого упражнения в обычном тексте итога."""
    for index, block in enumerate(note.split("\n\n")):
        title, *lines = block.split("\n")
        if title != exercise.marker:
            continue
        labels = [f"{label} —" for label, _ in exercise.fields]
        if exercise.key == "fincheck" and len(lines) == len(labels) - 1:
            lines.append(labels[-1])
        if len(lines) == len(labels) and all(
            line == label or line.startswith(label + " ") for line, label in zip(lines, labels, strict=True)
        ):
            return index, [line.removeprefix(label).strip() for line, label in zip(lines, labels)]
    return None, [""] * len(exercise.fields)


def split_exercise_note(exercise: PracticeExercise, note: str) -> tuple[str, list[str]]:
    """Разделяет свободный текст и поля только при однозначном блоке упражнения."""
    note = note.replace("\r\n", "\n").replace("\r", "\n").strip()
    index, values = exercise_answers(exercise, note)
    marker_count = note.splitlines().count(exercise.marker)
    if marker_count != int(index is not None):
        raise ValueError("В записи есть незавершённый или повторяющийся блок рабочего листа.")
    if index is None:
        return note, values
    blocks = note.split("\n\n")
    del blocks[index]
    return "\n\n".join(blocks), values


def render_exercise_note(exercise: PracticeExercise, note: str, answers: list[str]) -> str:
    """Записывает поля в обычный итог, сохраняя окружающий текст."""
    index, _ = exercise_answers(exercise, note)
    fields = [f"{label} — {answer}" if answer else f"{label} —" for (label, _), answer in zip(exercise.fields, answers)]
    block = "\n".join((exercise.marker, *fields))
    if index is None:
        return "\n\n".join(filter(None, (note, block)))
    blocks = note.split("\n\n")
    blocks[index] = block
    return "\n\n".join(blocks)


def finance_measurement_exercises(worksheet: dict) -> tuple[PracticeExercise, ...]:
    """Использует те же показатели в обычной и повторной проверке."""
    focus = worksheet.get("focus", "standard")
    metrics = METRICS.get(focus)
    if not metrics:
        return ()
    weeks = worksheet.get("measurement_weeks", MEASUREMENT_WEEKS)
    if not isinstance(weeks, (tuple, list)) or tuple(weeks) not in (MEASUREMENT_WEEKS, (1, 4)):
        return ()
    fields = tuple((metric_label(metric), metric.hint) for metric in metrics)
    return tuple(
        PracticeExercise(f"fin{week}", week, title, f"Финансовый замер · {title}", (worksheet["setup"],), fields, focus)
        for week, title in zip(weeks, ("Первый замер", "Повторный замер"), strict=True)
    )


def finance_control_exercise(repeat: PracticeExercise, note: str) -> PracticeExercise | None:
    """Открывает контрольный замер после повторного и сохраняет доступ к введённым цифрам."""
    control = PracticeExercise(
        FINANCE_CONTROL, repeat.week, "Контрольный замер", "Финансовый замер · Контрольный замер",
        ("Сравни те же показатели в похожих условиях.",), repeat.fields, repeat.measurement_focus,
    )
    if any(exercise_answers(repeat, note)[1]) or any(exercise_answers(control, note)[1]):
        return control
    return None


def _finance_followup(worksheet: dict, week: int) -> PracticeExercise:
    """Готовит шаг, показатель, дату и фактический результат повторной проверки."""
    question = worksheet.get("decision") or "Что стоит проверить после двух замеров?"
    return PracticeExercise(
        "fincheck", week, "Следующая сверка", "Финансовая практика · Следующая сверка", (question,),
        (
            ("Что сделаю дальше", "Повторишь шаг, изменишь одно условие или завершишь пробу?"),
            ("Признак для сверки", "По какому показателю проверишь результат?"),
            ("Когда вернусь к записи", "Укажи полную дату для календаря или опиши похожую ситуацию."),
            ("Что показала проверка", "После проверки запиши фактическое значение с единицей измерения и короткий вывод."),
        ),
    )


def merge_finance_measurement(sheet: PracticeExercise, note: str, values: list[str]) -> str:
    """Меняет только блок замера и позволяет удалить его пустыми полями."""
    return replace_exercise_answers(sheet, note, normalize_measurements(sheet.measurement_focus, values))


def replace_exercise_answers(sheet: PracticeExercise, note: str, answers: list[str]) -> str:
    """Заменяет только поля одного листа и убирает полностью очищенный блок."""
    if any(answers):
        return render_exercise_note(sheet, note, answers)
    index, _ = exercise_answers(sheet, note)
    if index is None:
        return note
    blocks = note.split("\n\n")
    del blocks[index]
    return "\n\n".join(blocks)


def finance_followup_exercise(worksheet: dict | None) -> PracticeExercise | None:
    """Находит лист сверки на неделе повторного замера."""
    phases = finance_measurement_exercises(worksheet) if worksheet else ()
    return _finance_followup(worksheet, phases[-1].week) if phases else None


def finance_followup_checkin(worksheet: dict | None, entries: dict[int, dict]) -> dict | None:
    """Возвращает только открытую сверку с шагом и сохранённой полной датой."""
    if sheet := finance_followup_exercise(worksheet):
        _, answers = exercise_answers(sheet, entries.get(sheet.week, {}).get("text", ""))
        return _finance_followup_date(answers, sheet.week)
    return None


def _finance_followup_date(answers: list[str], week: int) -> dict | None:
    """Оставляет календарную дату, пока для выбранного шага открыт результат."""
    step, _, timing, result = answers
    if step and not result and (day := _saved_checkin_day(timing)):
        return {"day": day.isoformat(), "week": week}
    return None


def _finance_phase(sheet: PracticeExercise, entry: dict) -> tuple[dict, list]:
    """Возвращает форму замера и допустимые показатели из сохранённого блока."""
    _, values = exercise_answers(sheet, entry.get("text", ""))
    try:
        amounts = measurement_values(sheet.measurement_focus, values)
    except ValueError:
        amounts = [None] * len(values)
    fields = [{"label": label, "hint": hint, "value": value, "input_mode": "decimal" if metric.fraction else "numeric"}
              for (label, hint), value, metric in zip(sheet.fields, values, METRICS[sheet.measurement_focus], strict=True)]
    return {"week": sheet.week, "title": sheet.title, "revision": entry.get("revision"), "fields": fields}, amounts


def finance_measurement_view(
    worksheet: dict | None, entries: dict[int, dict], *, open_followup: bool = False,
) -> dict | None:
    """Готовит две формы и сравнение из сохранённых записей недель."""
    sheets = finance_measurement_exercises(worksheet) if worksheet else ()
    if not sheets:
        return None
    repeat = sheets[-1]
    first, before = _finance_phase(sheets[0], entries.get(sheets[0].week, {}))
    entry = entries.get(repeat.week, {})
    second, later = _finance_phase(repeat, entry)
    phases = [first, second]
    comparison = compare_measurements(repeat.measurement_focus, before, later)
    control = finance_control_exercise(repeat, entry.get("text", ""))
    followup = _finance_followup(worksheet, repeat.week)
    _, answers = exercise_answers(followup, entry.get("text", ""))
    saved = any(answers)
    if not (saved or open_followup or control):
        return {"phases": phases, "comparison": comparison, "review": None}
    review = {
        "week": followup.week, "saved": saved, "action": followup.title,
        "note_marker": followup.marker, "note_template": render_exercise_note(followup, "", answers),
        "heading": followup.title, "question": followup.intro[0],
        "revision": entry.get("revision"), "completed": bool(answers[-1]),
        "checkin": _finance_followup_date(answers, followup.week), "field_limit": FINANCE_FOLLOWUP_FIELD_LIMIT,
        "fields": [{"label": label, "hint": hint, "value": answer}
                   for (label, hint), answer in zip(followup.fields, answers, strict=True)],
    }
    if control:
        phase, amounts = _finance_phase(control, entry)
        review["control"] = {**phase, "comparison": compare_measurements(control.measurement_focus, later, amounts)}
    return {"phases": phases, "comparison": comparison, "review": review}
