"""Проверки языка отчёта, повторного уведомления и выбора публичного комплекта."""

import json
import re
from datetime import date

import httpx
import pytest
from sqlalchemy import select

from app.config import settings
from app.localization import LANGUAGES, language
from app.main import create_app
from app.models.admin_log import AdminLog
from app.models.report import Report
from app.repositories.orders import OrderRepository
from app.services.payments.security import hmac_sha256_hex
from app.services.reports import samples
from app.services.reports.international import edition, edition_text, vocabulary
from scripts.build_international_samples import sample_data
from scripts.build_report_samples import SAMPLE_VARIANTS
from tests.test_stage4_payments import _client, _create_payment, _order, _setting, _yookassa_payload


@pytest.mark.parametrize("code", list(LANGUAGES)[1:])
async def test_localized_payment_duplicate(session, seeded_bot, tmp_path, monkeypatch, code):
    """Создаёт заказ в одном языке и дважды подтверждает его вне пользовательской сессии."""
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    setting = await _setting(session, seeded_bot.id, "yookassa", {
        "shop_id": "test-shop", "secret_key": "test-secret", "test_mode": True,
    })
    user, profile, product, old = await _order(session, seeded_bot.id)
    token = language.set(code)
    try:
        order = await OrderRepository(session).create(bot_id=seeded_bot.id, user_id=user.id, product_id=product.id,
            amount=old.amount, birth_profile_id=profile.id, status="awaiting_payment")
    finally:
        language.reset(token)
    payment = await _create_payment(session, setting, order, product)
    payload = _yookassa_payload(payment, order, product)
    headers = {"X-YooKassa-Signature": hmac_sha256_hex(payload, "whsec")}
    async with await _client(session) as client:
        for duplicate in (False, True):
            response = await client.post(f"/webhooks/payments/yookassa/{seeded_bot.id}", json=payload, headers=headers)
            assert response.status_code == 200
            assert response.json()["duplicate"] is duplicate
    report = (await session.scalars(select(Report).where(Report.order_id == order.id))).one()
    assert report.title == vocabulary(code)["finance_report"]
    assert report.chart_data["edition"]["code"] == code
    assert vocabulary(code)["spending1"] in report.content_text
    logs = await session.scalars(select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated"))
    assert sum(log.payload["type"] == "document" for log in logs) == 1


def test_all_languages_all_variants():
    """Проверяет таблицы для каждого варианта, включая неполные и парные карты."""
    for name in SAMPLE_VARIANTS:
        product, profile, data = sample_data(name, date(2026, 12, 13))
        for code in list(LANGUAGES)[1:]:
            book = edition(code, product, data)
            text = edition_text(book)
            assert not re.search("[а-яё]", text, re.I)
            if profile["birth_time"] is None:
                assert vocabulary(code)["partial"] in text
            if "comparison" in data:
                assert vocabulary(code)["partner"] in text
            if data.get("solar_months"):
                assert data["solar_months"]["periods"][-1]["review_date"] in text


async def test_public_language_isolation(monkeypatch, tmp_path):
    """Проверяет раздельные индексы, выбор языка по ссылке и безопасный возврат."""
    for code in ("en", "ja"):
        directory = tmp_path / code
        directory.mkdir()
        (directory / "reading.json").write_text(json.dumps({"finance_report": {"title": code}}))
        (directory / "finance_report.pdf").write_bytes(code.encode())
    monkeypatch.setattr(samples, "SAMPLES_DIRECTORY", tmp_path)
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="https://example.org") as client:
        client.cookies.set("astro_lang", "en")
        url = "/report-assets/samples/finance_report.pdf"
        assert (await client.get(url)).content == b"en"
        assert (await client.get(url + "?lang=ja")).content == b"ja"
        assert (await client.get(url + "?lang=../../")).status_code == 404
        assert language.get() == "ru"
