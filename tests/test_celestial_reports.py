"""Проверяет выбор оформления и воспроизводимость декоративной карты звёзд."""

from datetime import UTC, datetime
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest

from app.services.reports.celestial import THEME_KEYS, celestial_art, closing_art
from app.services.reports.renderer import ReportRenderer


@pytest.mark.parametrize("key", THEME_KEYS)
def test_celestial_art_is_reproducible_and_varies_with_profile(key):
    """Для разных профилей строятся разные воспроизводимые векторные рисунки."""
    first = celestial_art(key, "profile-a")
    assert first == celestial_art(key, "profile-a")
    assert first != celestial_art(key, "profile-b")
    assert ElementTree.fromstring(first).tag == "{http://www.w3.org/2000/svg}svg"


def test_report_uses_configured_theme_or_stable_automatic_selection():
    """Проверяет автоматический выбор, настройки бота и ручное задание оформления."""
    renderer = ReportRenderer()
    arguments = dict(
        bot=SimpleNamespace(name="Astro"),
        product_code="finance_report",
        title="Финансовый отчёт",
        content_text="",
        profile={"name": "Анна", "birth_city": "Москва"},
        generated_at=datetime(2026, 11, 30, tzinfo=UTC),
    )
    automatic = renderer.render_html(**arguments)
    legacy = SimpleNamespace(pdf_theme="cosmic_luxury")
    assert automatic == renderer.render_html(**arguments, report_settings=legacy)
    assert sum(f'<body class="theme-{key}">' in automatic for key in THEME_KEYS) == 1
    settings = SimpleNamespace(pdf_theme="atlas")
    configured = renderer.render_html(**arguments, report_settings=settings)
    override = renderer.render_html(**arguments, report_settings=settings, visual_theme="eclipse")
    assert '<body class="theme-atlas">' in configured
    assert '<body class="theme-eclipse">' in override
    for key in THEME_KEYS:
        html = renderer.render_html(**arguments, visual_theme=key)
        assert f'<body class="theme-{key}">' in html
        assert key == "orbit" or f".theme-{key} .cover" in html
        assert ElementTree.fromstring(closing_art(key, "profile-a")).tag == "{http://www.w3.org/2000/svg}svg"
