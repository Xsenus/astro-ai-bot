"""Читает приоритеты и наблюдения из заметок годового дневника."""

import re

SOLAR_PRIORITY_MARKER = "Мой приоритет"
SOLAR_PRIORITY_FIELDS = (
    ("goal", "Приоритет"),
    ("indicator", "Признак результата"),
    ("baseline", "Исходная точка"),
)
SOLAR_PRIORITY_TEMPLATE = "\n".join((SOLAR_PRIORITY_MARKER, *(f"{label} —" for _, label in SOLAR_PRIORITY_FIELDS)))

QUARTER_NOTE_FIELDS = (
    ("Мой приоритет", "Какой результат увижу", "Следующий шаг и срок"),
    ("Что попробовал", "Сколько времени заняло и какой был отклик", "Следующий шаг"),
    ("Какие две попытки сравнил", "Что повторю", "Какую нагрузку упрощу"),
    ("Исходный приоритет", "Что получилось", "Что беру в следующий цикл"),
)
EMPTY_QUARTER_TEMPLATES = {
    f"Соляр · квартал {number}": [f"{field} —" for field in fields]
    for number, fields in enumerate(QUARTER_NOTE_FIELDS, 1)
}
NEXT_CYCLE_FIELD = re.compile(rf"{re.escape(QUARTER_NOTE_FIELDS[-1][-1])}\s*[-–—:]\s*(.+)", re.IGNORECASE)


def solar_next_cycle_goal(text: str) -> str | None:
    """Читает явно заполненную строку «Что беру в следующий цикл»."""
    for line in reversed(text.splitlines()):
        if match := NEXT_CYCLE_FIELD.fullmatch(line.strip()):
            if goal := " ".join(match[1].split()):
                return goal
    return None


def _read_priority_block(block: str) -> dict | None:
    """Распознаёт только полностью размеченный блок, сохраняя произвольный текст."""
    marker, *lines = block.split("\n")
    if marker != SOLAR_PRIORITY_MARKER or len(lines) != len(SOLAR_PRIORITY_FIELDS):
        return None
    priority = {}
    for line, (key, label) in zip(lines, SOLAR_PRIORITY_FIELDS, strict=True):
        prefix = f"{label} —"
        if line != prefix and not line.startswith(prefix + " "):
            return None
        priority[key] = line.removeprefix(prefix).strip()
    return priority


def read_solar_priority(blocks: list[str]) -> tuple[int | None, dict]:
    """Находит последний целый блок приоритета в записи."""
    for index in range(len(blocks) - 1, -1, -1):
        if (priority := _read_priority_block(blocks[index])) is not None:
            return index, priority
    return None, {}


def merge_chat_solar_priority(note: str, message: str) -> str:
    """Заменяет блок приоритета из чата, сохраняя остальной итог периода."""
    values = [line.strip() for line in message.strip().splitlines()]
    if len(values) not in (2, 3) or not values[0] or not values[1]:
        raise ValueError(
            "Отправь приоритет и признак результата отдельными строками. Исходная точка — третья строка по желанию.",
        )
    if len(values) == 2:
        values.append("")
    lines = [
        f"{label} — {value}" if value else f"{label} —"
        for (_, label), value in zip(SOLAR_PRIORITY_FIELDS, values, strict=True)
    ]
    block = "\n".join((SOLAR_PRIORITY_MARKER, *lines))
    blocks = note.split("\n\n") if note else []
    index, _ = read_solar_priority(blocks)
    if index is None:
        blocks.append(block)
    else:
        blocks[index] = block
    return "\n\n".join(blocks)


def solar_note_observation(text: str) -> str:
    """Возвращает наблюдения, пропуская приоритеты и незаполненный шаблон квартала."""
    blocks = text.replace("\r\n", "\n").replace("\r", "\n").strip().split("\n\n")
    observation = []
    index = 0
    while index < len(blocks):
        block = blocks[index]
        start = index + 1
        fields = EMPTY_QUARTER_TEMPLATES.get(block.strip())
        if fields and [part.strip() for part in blocks[start:start + len(fields)]] == fields:
            index = start + len(fields)
            continue
        if _read_priority_block(block.strip()) is None:
            observation.append(block)
        index = start
    return "\n\n".join(observation).strip()
