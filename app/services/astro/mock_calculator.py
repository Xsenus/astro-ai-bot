"""Русский комментарий: модуль `app/services/astro/mock_calculator.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.services.astro.base import AstroCalculator, AstroChartData
from app.services.astro.geocoding import geocode_birth_city
from app.services.astro.timezone import infer_timezone

PLANETS = {
    "Sun": {"sign": "Лев", "house": 10, "theme": "самовыражение и видимость"},
    "Moon": {"sign": "Рыбы", "house": 6, "theme": "эмоциональная чувствительность"},
    "Mercury": {"sign": "Дева", "house": 11, "theme": "анализ и речь"},
    "Venus": {"sign": "Весы", "house": 1, "theme": "эстетика и близость"},
    "Mars": {"sign": "Овен", "house": 7, "theme": "инициатива и партнёрство"},
}


class MockAstroCalculator(AstroCalculator):
    """Русский комментарий: класс `MockAstroCalculator` в `app/services/astro/mock_calculator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async def calculate_birth_chart(self, profile: dict[str, Any]) -> AstroChartData:
        """Русский комментарий: функция `calculate_birth_chart` в `app/services/astro/mock_calculator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        astro_input = self._input(profile)
        chart = self._chart()
        return AstroChartData(
            input=astro_input,
            chart=chart,
            interpretation_context={
                "strengths": ["личная смелость", "эмпатия", "чувство эстетики"],
                "challenges": ["эмоциональные траты энергии", "ожидание быстрой оценки"],
                "focus_areas": ["ритм действий", "ясные договорённости", "бережные границы"],
                "recommendations_seed": [
                    "выбрать один главный фокус на неделю",
                    "фиксировать повторяющиеся темы",
                    "делать решения маленькими и проверяемыми",
                ],
            },
        )

    async def calculate_solar_return(self, profile: dict[str, Any], year: int | None = None) -> AstroChartData:
        """Русский комментарий: функция `calculate_solar_return` в `app/services/astro/mock_calculator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        data = await self.calculate_birth_chart(profile)
        year = year or date.today().year
        return AstroChartData(
            input={**data.input, "solar_year": year},
            chart={**data.chart, "solar_return_theme": "структурный рост и обновление видимости"},
            interpretation_context={
                **data.interpretation_context,
                "focus_areas": ["планирование года", "квартальные цели", "обновление роли"],
                "recommendations_seed": ["разбить год на кварталы", "проверять цели раз в месяц", "не перегружать старт"],
            },
            extra={"year": year},
        )

    async def calculate_relationship_context(self, profile: dict[str, Any]) -> AstroChartData:
        """Русский комментарий: функция `calculate_relationship_context` в `app/services/astro/mock_calculator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        data = await self.calculate_birth_chart(profile)
        return AstroChartData(
            input=data.input,
            chart={**data.chart, "relationship_axis": "Я–Партнёр: баланс видимости и такта"},
            interpretation_context={
                **data.interpretation_context,
                "focus_areas": ["эмоциональная безопасность", "честный разговор", "уважение ритма"],
                "recommendations_seed": ["формулировать просьбы заранее", "снижать драму через ясность", "договариваться письменно, когда важно"],
            },
        )

    async def calculate_child_context(self, profile: dict[str, Any]) -> AstroChartData:
        """Русский комментарий: функция `calculate_child_context` в `app/services/astro/mock_calculator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        data = await self.calculate_birth_chart(profile)
        return AstroChartData(
            input=data.input,
            chart={**data.chart, "child_support_axis": "игра, признание, спокойная структура"},
            interpretation_context={
                **data.interpretation_context,
                "strengths": ["любознательность", "образность", "отклик на поддержку"],
                "challenges": ["чувствительность к критике", "быстрая усталость от давления"],
                "focus_areas": ["мотивация через игру", "короткие задачи", "бережная обратная связь"],
                "recommendations_seed": ["не использовать ярлыки", "хвалить усилие", "давать выбор из двух вариантов"],
            },
        )

    async def build_report_context(self, profile: dict[str, Any], product_code: str) -> dict[str, Any]:
        """Русский комментарий: функция `build_report_context` в `app/services/astro/mock_calculator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if product_code == "solar_year_report":
            chart = await self.calculate_solar_return(profile)
        elif product_code == "relationship_report":
            chart = await self.calculate_relationship_context(profile)
        elif product_code == "child_report":
            chart = await self.calculate_child_context(profile)
        else:
            chart = await self.calculate_birth_chart(profile)
        result = chart.to_dict()
        # Backward-compatible top-level keys used by older mocks/templates/tests.
        result.update(
            {
                "sun_sign": result["chart"].get("sun_sign"),
                "moon_sign": result["chart"].get("moon_sign"),
                "ascendant": result["chart"].get("ascendant"),
                "profile_name": profile.get("name"),
            }
        )
        return result

    async def calculate(self, profile: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: функция `calculate` в `app/services/astro/mock_calculator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.build_report_context(profile, "free_mini_report")

    def _input(self, profile: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: функция `_input` в `app/services/astro/mock_calculator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        geocoded = geocode_birth_city(profile.get("birth_city"))
        return {
            "name": profile.get("name") or "Гость",
            "birth_date": self._stringify(profile.get("birth_date")),
            "birth_time": self._stringify(profile.get("birth_time")),
            "birth_city": profile.get("birth_city") or geocoded["birth_city"],
            "timezone": infer_timezone(profile.get("birth_city"), profile.get("timezone")),
            "latitude": self._stringify(profile.get("latitude") or geocoded["latitude"]),
            "longitude": self._stringify(profile.get("longitude") or geocoded["longitude"]),
            "calculation_precision": "mock_safe_values",
        }

    def _chart(self) -> dict[str, Any]:
        """Русский комментарий: функция `_chart` в `app/services/astro/mock_calculator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return {
            "sun_sign": "Лев",
            "moon_sign": "Рыбы",
            "ascendant": "Весы",
            "planets": PLANETS,
            "houses": {str(i): {"sign": sign, "theme": theme} for i, (sign, theme) in enumerate([
                ("Весы", "самопрезентация"),
                ("Скорпион", "ресурсы"),
                ("Стрелец", "общение"),
                ("Козерог", "дом"),
                ("Водолей", "творчество"),
                ("Рыбы", "ритм"),
                ("Овен", "партнёрство"),
                ("Телец", "глубина"),
                ("Близнецы", "смыслы"),
                ("Рак", "карьера"),
                ("Лев", "сообщества"),
                ("Дева", "внутренний фокус"),
            ], start=1)},
            "aspects": [
                {"from": "Sun", "to": "Moon", "type": "trine", "meaning": "легче соединять волю и чувства"},
                {"from": "Venus", "to": "Mars", "type": "opposition", "meaning": "важно балансировать желание и такт"},
            ],
            "elements": {"fire": 4, "earth": 2, "air": 3, "water": 3, "dominant": "fire"},
            "modalities": {"cardinal": 4, "fixed": 4, "mutable": 4, "dominant": "balanced"},
        }

    def _stringify(self, value: Any) -> str | None:
        """Русский комментарий: функция `_stringify` в `app/services/astro/mock_calculator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if value is None:
            return None
        return value.isoformat() if hasattr(value, "isoformat") else str(value)
