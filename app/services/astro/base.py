"""Русский комментарий: модуль `app/services/astro/base.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class AstroChartData:
    """Русский комментарий: класс `AstroChartData` в `app/services/astro/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    input: dict[str, Any]
    chart: dict[str, Any]
    interpretation_context: dict[str, Any]
    calculation_mode: str = "mock_mvp"
    disclaimer: str = (
        "MVP uses safe mock astrology values. TODO: connect Swiss Ephemeris or an external astrology API "
        "for professional-grade calculations."
    )
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: функция `to_dict` в `app/services/astro/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return asdict(self)


class AstroCalculator(ABC):
    """Русский комментарий: класс `AstroCalculator` в `app/services/astro/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    @abstractmethod
    async def calculate_birth_chart(self, profile: dict[str, Any]) -> AstroChartData:
        """Русский комментарий: функция `calculate_birth_chart` в `app/services/astro/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raise NotImplementedError

    @abstractmethod
    async def calculate_solar_return(self, profile: dict[str, Any], year: int | None = None) -> AstroChartData:
        """Русский комментарий: функция `calculate_solar_return` в `app/services/astro/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raise NotImplementedError

    @abstractmethod
    async def calculate_relationship_context(self, profile: dict[str, Any]) -> AstroChartData:
        """Русский комментарий: функция `calculate_relationship_context` в `app/services/astro/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raise NotImplementedError

    @abstractmethod
    async def calculate_child_context(self, profile: dict[str, Any]) -> AstroChartData:
        """Русский комментарий: функция `calculate_child_context` в `app/services/astro/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raise NotImplementedError

    @abstractmethod
    async def build_report_context(self, profile: dict[str, Any], product_code: str) -> dict[str, Any]:
        """Русский комментарий: функция `build_report_context` в `app/services/astro/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raise NotImplementedError

    async def calculate(self, profile: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: функция `calculate` в `app/services/astro/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return (await self.calculate_birth_chart(profile)).to_dict()
