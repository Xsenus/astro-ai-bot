"""Разбирает показания финансового эксперимента и сравнивает две попытки."""

import re
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class FinanceMetric:
    """Фиксирует единицу и точность показателя из рабочего листа."""

    label: str
    unit: str
    fraction: bool = False

    @property
    def hint(self) -> str:
        """Даёт понятный пример допустимого ввода."""
        return "Можно ввести десятичное число, например 2 350,50." if self.fraction else "Введи целое число, например 5."


METRICS = {
    "standard": (FinanceMetric("Время", "мин", True),),
    "spending": (FinanceMetric("Обычные расходы", "₽", True), FinanceMetric("Число покупок", "")),
    "income": (FinanceMetric("Число ответивших", ""), FinanceMetric("Число проявивших интерес", "")),
    "work": (FinanceMetric("Время работы", "мин", True), FinanceMetric("Число уточнений", "")),
    "capacity": (FinanceMetric("Запланированное время", "мин", True), FinanceMetric("Фактическое время", "мин", True)),
}
MEASUREMENT_WEEKS = (1, 3)
INTEGER = r"(?:[0-9]{1,9}|[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3}){1,2})"
DECIMAL = re.compile(rf"{INTEGER}(?:[.,][0-9]{{1,2}})?")
COUNT = re.compile(INTEGER)


def metric_label(metric: FinanceMetric) -> str:
    """Добавляет единицу к подписи поля, когда она нужна."""
    return f"{metric.label}, {metric.unit}" if metric.unit else metric.label


def _number(metric: FinanceMetric, value: str) -> Decimal | None:
    """Читает неотрицательное число с русской запятой и группами цифр."""
    value = value.strip()
    if not value:
        return None
    if not (DECIMAL if metric.fraction else COUNT).fullmatch(value):
        raise ValueError(f"Проверь поле «{metric_label(metric)}». {metric.hint}")
    return Decimal(re.sub(r"[ \u00a0\u202f]", "", value).replace(",", "."))


def measurement_values(focus: str, values: list[str]) -> list[Decimal | None]:
    """Проверяет показатели и соотношение ответивших и заинтересованных."""
    metrics = METRICS[focus]
    if len(values) != len(metrics):
        raise ValueError("Количество показателей изменилось. Открой рабочий лист заново.")
    amounts = [_number(metric, value) for metric, value in zip(metrics, values, strict=True)]
    if focus == "income":
        total, interested = amounts
        if interested is not None and total is not None and interested > total:
            raise ValueError("Число проявивших интерес не может быть больше числа ответивших.")
    return amounts


def normalize_measurements(focus: str, values: list[str]) -> list[str]:
    """Сохраняет однозначные десятичные строки в блоке недельной записи."""
    return [format(value, "f") if value is not None else "" for value in measurement_values(focus, values)]


def _shown(value: Decimal | None, unit: str, *, delta: bool = False) -> str:
    """Форматирует замер или разницу с явным знаком без лишних нулей."""
    if value is None:
        return "—"
    value = value.quantize(Decimal("0.01"))
    if not value:
        value = abs(value)
    number = format(value, ",.2f")
    if unit != "₽" or value == value.to_integral_value():
        number = number.rstrip("0").rstrip(".")
    number = number.replace(",", "\u202f").replace(".", ",")
    prefix = "+" if delta and value > 0 else ""
    return f"{prefix}{number}{' ' + unit if unit else ''}"


def _row(
    label: str, unit: str, first: Decimal | None, second: Decimal | None, *, delta_unit: str | None = None,
) -> dict:
    """Даёт значения рядом и выводит разницу только для полной пары."""
    delta = second - first if first is not None and second is not None else None
    return {"label": label, "first": _shown(first, unit), "second": _shown(second, unit),
            "delta": _shown(delta, delta_unit if delta_unit is not None else unit, delta=True)}


def compare_measurements(focus: str, first: list[Decimal | None], second: list[Decimal | None]) -> list[dict]:
    """Сравнивает исходные показатели и производные величины для двух попыток."""
    rows = [_row(metric.label, metric.unit, before, after)
            for metric, before, after in zip(METRICS[focus], first, second, strict=True)]
    if focus == "spending":
        averages = [round(amount / count, 2) if count and amount is not None else None
                    for amount, count in (first, second)]
        rows.append(_row("Средняя сумма покупки", "₽", *averages))
    if focus == "income":
        rates = [interested * Decimal(100) / total if total and interested is not None else None
                 for total, interested in (first, second)]
        rows.append(_row("Доля проявивших интерес", "%", *rates, delta_unit="п. п."))
    if focus == "capacity":
        gaps = [actual - planned if actual is not None and planned is not None else None
                for planned, actual in (first, second)]
        rows.append(_row("Факт минус план", "мин", *gaps))
    return rows
