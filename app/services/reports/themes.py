"""Русский комментарий: модуль `app/services/reports/themes.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from dataclasses import dataclass
from typing import Any

DEFAULT_DISCLAIMER = (
    "Этот отчёт предназначен для саморефлексии и развлекательной аналитики. "
    "Он не заменяет консультации врача, психолога, юриста, финансового или другого специалиста."
)

COVER_THEMES = {
    "orbit": "Орбита",
    "eclipse": "Затмение",
    "atlas": "Звёздный атлас",
    "nebula": "Туманность",
    "lunar": "Фазы Луны",
    "comet": "Комета",
    "dawn": "Полярное сияние",
    "mars": "Марс",
    "binary": "Двойная звезда",
    "blueprint": "Обсерватория",
    "zodiac": "Зодиакальный атлас",
    "ocean": "Лунный прилив",
}

# Резервный выбор должен воспроизводить обложку старого заказа без сохранённой темы.
AUTOMATIC_COVER_THEMES = tuple(COVER_THEMES)
COVER_THEMES.update({
    "saturn": "Кольца Сатурна",
    "orion": "Пояс Ориона",
    "corona": "Солнечная корона",
    "galaxy": "Спиральная галактика",
    "jupiter": "Юпитер и спутники",
    "pleiades": "Плеяды",
    "cassiopeia": "Кассопея",
    "neptune": "Нептун",
})


def validate_cover_theme(cover_theme: str | None) -> None:
    """Принимает только доступное оформление или выбор по умолчанию."""
    if cover_theme is not None and cover_theme not in COVER_THEMES:
        raise ValueError("Выбери доступное оформление PDF.")


@dataclass(slots=True)
class ReportTheme:
    """Русский комментарий: класс `ReportTheme` в `app/services/reports/themes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    brand_name: str
    primary_color: str
    secondary_color: str
    logo_file_path: str | None
    footer_text: str
    disclaimer_text: str
    pdf_theme: str = "cosmic_luxury"
    support_url: str | None = None
    cover_title: str | None = None
    cover_subtitle: str | None = None
    contact_text: str | None = None


def build_theme(bot: Any, report_settings: Any | None = None) -> ReportTheme:
    """Русский комментарий: функция `build_theme` в `app/services/reports/themes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Build a white-label theme from a bot and optional bot_report_settings row."""
    return ReportTheme(
        brand_name=getattr(bot, "brand_name", None) or getattr(bot, "name", "ASTRO AI"),
        primary_color=(
            getattr(report_settings, "primary_color", None)
            or getattr(bot, "brand_primary_color", None)
            or "#7C3AED"
        ),
        secondary_color=(
            getattr(report_settings, "secondary_color", None)
            or getattr(bot, "brand_secondary_color", None)
            or "#F5D0FE"
        ),
        logo_file_path=getattr(report_settings, "logo_file_path", None)
        or getattr(bot, "logo_file_path", None),
        footer_text=getattr(report_settings, "footer_text", None)
        or f"© {getattr(bot, 'brand_name', 'ASTRO AI')}. Персональный астрологический отчёт.",
        disclaimer_text=getattr(report_settings, "disclaimer_text", None) or DEFAULT_DISCLAIMER,
        pdf_theme=getattr(report_settings, "pdf_theme", None) or "cosmic_luxury",
        support_url=getattr(report_settings, "support_url", None) or getattr(bot, "support_url", None),
        cover_title=getattr(report_settings, "cover_title", None),
        cover_subtitle=getattr(report_settings, "cover_subtitle", None),
        contact_text=getattr(report_settings, "contact_text", None),
    )
