"""Русский комментарий: модуль `tests/test_reports_and_admin.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import date
from types import SimpleNamespace

from fastapi.testclient import TestClient as FastAPITestClient

from app.main import create_app
from app.services.reports.renderer import ReportRenderer


async def test_report_html_uses_bot_brand_settings(tmp_path):
    """Русский комментарий: функция `test_report_html_uses_bot_brand_settings` в `tests/test_reports_and_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = SimpleNamespace(
        name="Demo",
        brand_name="Brand X",
        brand_primary_color="#123456",
        brand_secondary_color="#ABCDEF",
        logo_file_path=None,
        support_url="https://support.example",
    )
    report_settings = SimpleNamespace(
        pdf_theme="cosmic_luxury",
        primary_color="#654321",
        secondary_color="#FEDCBA",
        logo_file_path=None,
        footer_text="Brand X footer",
        disclaimer_text="Custom disclaimer",
    )
    html = ReportRenderer().render_html(
        bot=bot,
        product_code="finance_report",
        title="Finance",
        content_text="Главная тема\nВаши ресурсы усиливаются через системность.",
        profile={"name": "Анна", "birth_date": date(1990, 1, 1), "birth_city": "Москва"},
        report_settings=report_settings,
    )
    assert "Brand X" in html
    assert "#654321" in html
    assert "Анна" in html
    assert '<h1 class="cover-title">Finance</h1>' in html
    assert "<h3>Главная тема</h3>" in html


def test_admin_requires_auth():
    """Русский комментарий: функция `test_admin_requires_auth` в `tests/test_reports_and_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    with FastAPITestClient(create_app()) as client:
        response = client.get("/admin")
    assert response.status_code == 401


def test_admin_health_without_auth():
    """Русский комментарий: функция `test_admin_health_without_auth` в `tests/test_reports_and_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    with FastAPITestClient(create_app()) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

import base64

from httpx import ASGITransport, AsyncClient

from app.database import get_session


async def test_admin_pages_available(session, seeded_bot):
    """Русский комментарий: функция `test_admin_pages_available` в `tests/test_reports_and_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: функция `override_get_session` в `tests/test_reports_and_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    auth = base64.b64encode(b"admin:password").decode()
    headers = {"Authorization": f"Basic {auth}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for path in ["/admin", "/admin/bots", "/admin/users", "/admin/orders", "/admin/payments", "/admin/reports"]:
            response = await client.get(path, headers=headers)
            assert response.status_code == 200, path
