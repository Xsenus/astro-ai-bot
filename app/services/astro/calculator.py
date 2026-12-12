"""Русский комментарий: модуль `app/services/astro/calculator.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from app.services.astro.mock_calculator import MockAstroCalculator

# Stage 6 keeps calculations mock-safe but exposes a stable interface for future
# Swiss Ephemeris / external astrology API integration.
AstroContextBuilder = MockAstroCalculator
MVPAstroCalculator = MockAstroCalculator

__all__ = ["AstroContextBuilder", "MVPAstroCalculator", "MockAstroCalculator"]
