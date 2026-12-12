"""Проверяет экспорт исходных координат и ограничения карты по дате рождения."""

import csv
from datetime import date
from io import StringIO

from app.services.astro.ephemeris import DATE_ONLY_MODE, natal_ephemeris, report_chart_data
from app.services.reports.chart_export import report_positions_csv


def test_chart_csv_preserves_exact_coordinates_and_separates_saved_maps():
    """Выгружает обе карты и соляр с одинаковой схемой столбцов и без раскрытия анкеты."""
    profile = {"birth_date": "2000-01-01", "birth_time": "13:00", "birth_city": "Амстердам"}
    snapshot = report_chart_data(natal_ephemeris(profile, product_code="solar_year_report", as_of=date(2025, 12, 20)))
    partner = report_chart_data(natal_ephemeris({
        "birth_date": "2025-12-25", "birth_city": "Новосибирск", "birth_time_unknown": True,
    }, as_of=date(2025, 12, 20)))
    assert partner["mode"] == DATE_ONLY_MODE
    snapshot["partner"] = {**partner["natal"], "mode": partner["mode"]}
    contents = report_positions_csv(snapshot)
    assert contents.startswith("\ufeff") and "\r\n" in contents
    assert "Амстердам" not in contents and "2025-12-25" not in contents
    rows = list(csv.DictReader(StringIO(contents.lstrip("\ufeff")), delimiter=";"))
    titles = list(dict.fromkeys(row["Карта"] for row in rows))
    assert titles == ["Карта рождения", "Карта второго человека", "Карта солнечного возвращения · 2026"]
    birth_sun = next(row for row in rows if row["Карта"] == titles[0] and row["Объект"] == "Солнце")
    assert float(birth_sun["Долгота (°)"].replace(",", ".")) == snapshot["natal"]["positions"]["Солнце"]["longitude"]
    assert int(birth_sun["Дом"]) == snapshot["natal"]["positions"]["Солнце"]["house"]
    assert birth_sun["Источник"] == snapshot["source"]
    stable = [row for row in rows if row["Карта"] == titles[1]]
    assert stable and all(row["Точность"] == "Устойчивый за сутки знак" for row in stable)
    assert all(row["Долгота (°)"] == row["Дом"] == "" for row in stable)
    excluded = {"Асцендент", *partner["natal"]["signs_uncertain"]}
    assert not excluded.intersection(row["Объект"] for row in stable)
    assert report_positions_csv(None) is None
    assert report_positions_csv({"text_origin": "local_materials"}) is None


def test_chart_csv_neutralizes_text_formulas():
    """Произвольные сохранённые подписи остаются текстом в Excel."""
    snapshot = {"source": " =1+2", "mode": DATE_ONLY_MODE,
                "natal": {"positions": {"@объект": {"sign": "Рыбы"}}}}
    contents = report_positions_csv(snapshot)
    row, = csv.DictReader(StringIO(contents.lstrip("\ufeff")), delimiter=";")
    assert row["Источник"] == "' =1+2" and row["Объект"] == "'@объект"
