"""Сохраняет и сравнивает две пары замеров по одному показателю."""

import re
from datetime import date
from decimal import Decimal
from secrets import token_hex

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.solar_journal import SolarGoalMeasurement
from app.services.reports.finance_measurements import INTEGER

SOLAR_METRIC_LIMIT = 120
SOLAR_MEASUREMENT_FIELDS = ("baseline_first", "baseline_second", "repeat_first", "repeat_second")
SOLAR_MEASUREMENT_LABELS = ("До пробы · 1", "До пробы · 2", "После изменения · 1", "После изменения · 2")
INPUT_NUMBER = re.compile(rf"[+-]?{INTEGER}(?:[.,][0-9]{{1,2}})?")


class SolarMeasurementConflict(ValueError):
    """Отклоняет изменение замера по устаревшей версии."""


def _number(raw: str, label: str) -> Decimal | None:
    """Разбирает локальный ввод, сохраняя различие между нулём и пропуском."""
    value = raw.strip()
    if not value:
        return None
    if not INPUT_NUMBER.fullmatch(value):
        raise ValueError(f"Проверь поле «{label}». Можно ввести число с двумя знаками после запятой.")
    return Decimal(re.sub(r"[ \u00a0\u202f]", "", value).replace(",", "."))


def _decimal_text(value: Decimal | None) -> str:
    """Форматирует точное число без незначащих нулей."""
    if value is None:
        return ""
    if not value:
        return "0"
    raw = format(value, "f")
    return (raw.rstrip("0").rstrip(".") if "." in raw else raw).replace(".", ",")


def solar_measurement_view(row: SolarGoalMeasurement) -> dict:
    """Показывает записанные значения и сравнение двух полных пар."""
    values = [getattr(row, name) for name in SOLAR_MEASUREMENT_FIELDS]
    before = (values[0] + values[1]) / 2 if values[0] is not None and values[1] is not None else None
    after = (values[2] + values[3]) / 2 if values[2] is not None and values[3] is not None else None
    difference = after - before if before is not None and after is not None else None
    return {
        "period": row.period, "metric": row.metric, "revision": row.revision,
        "values": [_decimal_text(value) for value in values],
        "before": _decimal_text(before), "after": _decimal_text(after),
        "difference": ("+" if difference is not None and difference > 0 else "") + _decimal_text(difference),
    }


async def load_solar_measurements(session: AsyncSession, report_id: int) -> list[dict]:
    """Читает сохранённые листы только выбранного отчёта."""
    rows = await session.scalars(select(SolarGoalMeasurement).where(
        SolarGoalMeasurement.report_id == report_id,
    ).order_by(SolarGoalMeasurement.period))
    return [solar_measurement_view(row) for row in rows]


def solar_measurement_review(period: dict, filled: int) -> dict | None:
    """Описывает незавершённый лист без имени показателя и значений."""
    total = len(SOLAR_MEASUREMENT_FIELDS)
    if filled >= total:
        return None
    try:
        review_on = date.fromisoformat(period["review_date"]).isoformat()
    except (KeyError, TypeError, ValueError):
        return None
    return {
        "period": period["number"], "next_review_on": review_on,
        "next_title": "Личные замеры", "progress": f"{filled} из {total}",
    }


async def next_solar_measurements(session: AsyncSession, planners: dict[int, dict]) -> dict[int, dict]:
    """Находит самый ранний открытый лист для каждого доступного планера."""
    if not planners:
        return {}
    columns = [getattr(SolarGoalMeasurement, name) for name in SOLAR_MEASUREMENT_FIELDS]
    rows = await session.execute(select(
        SolarGoalMeasurement.report_id, SolarGoalMeasurement.period, *(column.is_not(None) for column in columns),
    ).where(
        SolarGoalMeasurement.report_id.in_(planners), or_(*(column.is_(None) for column in columns)),
    ).order_by(SolarGoalMeasurement.report_id, SolarGoalMeasurement.period))
    results = {}
    for report_id, number, *present in rows:
        if report_id in results:
            continue
        period = next((
            item for item in planners[report_id]["periods"] if isinstance(item, dict) and item.get("number") == number
        ), None)
        if period and (review := solar_measurement_review(period, sum(present))):
            results[report_id] = review
    return results


async def save_solar_measurement(
    session: AsyncSession, report_id: int, period: int, metric: str, values: list[str], revision: str | None,
) -> None:
    """Сохраняет лист после блокировки отчёта и проверки редакции."""
    metric = metric.strip()
    if len(metric) > SOLAR_METRIC_LIMIT or any(symbol in metric for symbol in ("\x00", "\r", "\n")):
        raise ValueError(f"Запиши показатель одной строкой до {SOLAR_METRIC_LIMIT} символов.")
    if len(values) != len(SOLAR_MEASUREMENT_FIELDS):
        raise ValueError("Для сверки доступны четыре поля замеров.")
    amounts = [_number(value, label) for value, label in zip(values, SOLAR_MEASUREMENT_LABELS, strict=True)]
    if not metric and any(value is not None for value in amounts):
        raise ValueError("Укажи, что измеряешь, вместе с единицей.")
    row = await session.get(SolarGoalMeasurement, (report_id, period), populate_existing=True)
    previous = (row.metric, [getattr(row, name) for name in SOLAR_MEASUREMENT_FIELDS]) if row else ("", [None] * 4)
    if (metric, amounts) == previous:
        return
    if revision != (row.revision if row else None):
        raise SolarMeasurementConflict("Замеры изменились в другом окне. Сверь сохранённые значения.")
    if not metric:
        await session.delete(row)
        return
    if row is None:
        row = SolarGoalMeasurement(report_id=report_id, period=period)
        session.add(row)
    row.metric = metric
    row.revision = token_hex(16)
    for name, amount in zip(SOLAR_MEASUREMENT_FIELDS, amounts, strict=True):
        setattr(row, name, amount)
