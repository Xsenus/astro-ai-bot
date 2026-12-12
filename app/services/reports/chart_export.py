"""Выгружает положения из сохранённой карты для сверки и работы с таблицами."""

import csv
from io import StringIO

from fastapi import HTTPException, Response

from app.services.astro.ephemeris import DATE_ONLY_MODE
from app.services.reports.chart_figure import chart_review


def _spreadsheet_text(value: str) -> str:
    """Оставляет произвольную подпись текстом при импорте в таблицу."""
    return "'" + value if value.lstrip(" ").startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else value


def report_positions_csv(snapshot: dict | None) -> str | None:
    """Использует пригодные точки карты и сохраняет исходную точность долгот."""
    if not isinstance(snapshot, dict):
        return None
    charts = chart_review(snapshot, include_wheel=False)
    if not charts:
        return None
    output = StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(("Карта", "Точность", "Объект", "Тропический знак", "Долгота (°)", "Дом", "Источник"))
    for chart in charts:
        original = snapshot[chart["key"]]
        date_only = original.get("mode", snapshot.get("mode")) == DATE_ONLY_MODE
        precision = "Устойчивый за сутки знак" if date_only else "По точному времени"
        source = _spreadsheet_text(chart["source"])
        for row in chart["rows"]:
            name = row["name"]
            longitude = "" if date_only else str(original["positions"][name]["longitude"]).replace(".", ",")
            writer.writerow((chart["title"], precision, _spreadsheet_text(name), row["sign"], longitude, row["house"], source))
    return "\ufeff" + output.getvalue()


def report_positions_attachment(snapshot: dict | None, report_id: int, headers: dict[str, str]) -> Response:
    """Отдаёт сверочную таблицу после проверки покупки в маршруте."""
    contents = report_positions_csv(snapshot)
    if contents is None:
        raise HTTPException(404, "В этом отчёте нет сохранённых положений.", headers=headers)
    return Response(contents, media_type="text/csv", headers={
        **headers, "Content-Disposition": f'attachment; filename="astro-report-{report_id}-positions.csv"',
        "X-Content-Type-Options": "nosniff",
    })
