"""Русский комментарий: Stage 7.8 усиливает локальную базу ответов и покрытие admin/runtime веток.

Тесты здесь не добавляют продуктовых функций и не вызывают live Telegram, live payments
или live OpenAI. Они проверяют, что новая большая база ответов реально используется
offline-анализатором, а важные admin-формы и защищённые download endpoints работают
предсказуемо в SQLite/ASGI окружении.
"""

from __future__ import annotations

import re
from datetime import date, time
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import httpx
from sqlalchemy import select

from app.admin_panel import routes as admin_routes
from app.database import get_session
from app.main import create_app
from app.models.birth_profile import BirthProfile
from app.models.bot import BotPaymentSetting
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.prompt import Prompt
from app.models.report import AIGeneration, Report
from app.models.user import User
from app.services.analysis.knowledge_base import LocalKnowledgeBaseService
from app.services.analysis.message_analyzer import MessageAnalysisService
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import get_catalog


def _extract_csrf(html: str) -> str:
    """Русский комментарий: достаёт CSRF из HTML-формы админки для POST-тестов."""
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, html[:500]
    return match.group(1)


async def _client(session):
    """Русский комментарий: создаёт ASGI-клиент с Basic auth и общей test-сессией БД."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: подменяет FastAPI dependency на SQLite fixture."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        auth=("admin", "password"),
        follow_redirects=False,
    )


async def _login(client: httpx.AsyncClient) -> str:
    """Русский комментарий: выполняет session-login и возвращает свежий CSRF token."""
    page = await client.get("/admin/login")
    token = _extract_csrf(page.text)
    response = await client.post("/admin/login", data={"username": "admin", "password": "password", "csrf_token": token})
    assert response.status_code in {302, 303}
    page = await client.get("/admin/bots/new")
    assert page.status_code == 200
    return _extract_csrf(page.text)


async def _csrf(client: httpx.AsyncClient, path: str) -> str:
    """Русский комментарий: открывает страницу и возвращает актуальный CSRF token."""
    response = await client.get(path)
    assert response.status_code == 200, response.text[:500]
    return _extract_csrf(response.text)


async def _report_fixture(session, seeded_bot, tmp_path: Path) -> SimpleNamespace:
    """Русский комментарий: создаёт готовый отчёт с PDF/HTML внутри разрешённого storage."""
    product = (await session.execute(select(Product).where(Product.code == "finance_report"))).scalars().first()
    user = User(bot_id=seeded_bot.id, telegram_id=777001, username="stage78", first_name="Stage78")
    session.add(user)
    await session.flush()
    profile = BirthProfile(
        bot_id=seeded_bot.id,
        user_id=user.id,
        name="Stage78",
        birth_date=date(1992, 8, 14),
        birth_time=time(8, 45),
        birth_city="Москва",
        timezone="Europe/Moscow",
    )
    session.add(profile)
    await session.flush()
    order = Order(
        bot_id=seeded_bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="completed",
    )
    session.add(order)
    await session.flush()
    payment = Payment(
        bot_id=seeded_bot.id,
        order_id=order.id,
        provider="mock",
        provider_payment_id=f"stage78-{order.id}",
        status="succeeded",
        payment_url="http://testserver/mock-payments/stage78",
        raw_payload={"safe": True},
    )
    session.add(payment)
    pdf_path = tmp_path / f"report_{order.id}.pdf"
    html_path = tmp_path / f"report_{order.id}.html"
    pdf_path.write_bytes(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
    html_path.write_text("<html><body>Stage78 report</body></html>", encoding="utf-8")
    report = Report(
        bot_id=seeded_bot.id,
        order_id=order.id,
        user_id=user.id,
        product_code="finance_report",
        status="ready",
        title="Stage78 report",
        content_text="Готовый локальный отчёт с дисклеймером.",
        pdf_file_path=str(pdf_path),
        quality_status="passed",
        quality_score=92,
    )
    session.add(report)
    await session.flush()
    generation = AIGeneration(
        bot_id=seeded_bot.id,
        report_id=report.id,
        order_id=order.id,
        provider="mock",
        model="mock-stage78",
        status="completed",
        prompt_code="finance_report",
        output_text="Готовый локальный отчёт",
        quality_score=92,
        raw_payload={"safe": True},
    )
    session.add(generation)
    await session.commit()
    return SimpleNamespace(user=user, profile=profile, order=order, payment=payment, report=report, generation=generation)


def test_stage78_response_catalog_is_much_larger_and_queryable():
    """Русский комментарий: проверяет фактический объём расширенной базы готовых ответов."""
    payload = get_catalog().export_payload()
    assert payload["message_count"] >= 3900
    assert payload["intent_count"] >= 3800
    assert payload["pattern_count"] >= 7400

    router = LocalIntentRouter()
    assert "Рыбы и Венера" in get_catalog().get("stage78_sign_planet_pisces_venus_risk")
    assert "Марс в 7 дом" in get_catalog().get("stage78_planet_house_mars_7_practice")
    assert "Луна и Сатурн" in get_catalog().get("stage78_planet_pair_aspect_moon_saturn_opposition")
    assert router.classify("docker compose build падает").response_key in {"ops_docker_build", "stage78_ops_docker_build"}
    assert "docker compose build падает" in get_catalog().get("stage78_ops_docker_build")
    assert router.classify("Telegram ID передается в OpenAI?").response_key.startswith("stage78_privacy_telegram_id")


async def test_stage78_analysis_uses_local_knowledge_before_external_ai(monkeypatch):
    """Русский комментарий: доказывает, что известный вопрос закрывается локально даже при переданном AI-provider."""

    class ExplodingProvider:
        """Русский комментарий: fake provider падает, если анализатор случайно попробует live AI path."""

        async def generate_text(self, *args, **kwargs):
            """Русский комментарий: сетевой путь не должен вызываться для известного intent."""
            raise AssertionError("external AI must not be called for local catalog hit")

    service = MessageAnalysisService(provider=ExplodingProvider())
    result = await service.analyze_text("что делать если smoke_telegram_flow failed", allow_external_ai=True)
    assert result.ai_used is False
    assert result.source == "local_response_catalog"
    assert result.response_key in {"stage78_ops_smoke_telegram_failed", "ops_smoke_ai"}

    kb = LocalKnowledgeBaseService()
    answer = await kb.answer("готовый отчет без PDF что делать", allow_external_ai=False)
    assert answer.used_external_ai is False
    assert answer.confidence >= 0
    assert "OpenAI" not in answer.answer_text or "по умолчанию" in answer.answer_text


async def test_stage78_admin_forms_downloads_and_runtime_actions(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: покрывает admin формы, download endpoints и runtime-safe действия без live API."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    fixture = await _report_fixture(session, seeded_bot, tmp_path)
    async with await _client(session) as client:
        login_page = await client.get("/admin/login")
        bad_login = await client.post(
            "/admin/login",
            data={"username": "admin", "password": "wrong", "csrf_token": _extract_csrf(login_page.text)},
        )
        assert bad_login.status_code in {302, 303}
        csrf = await _login(client)

        assert (await client.get(f"/admin/bots/{seeded_bot.id}/edit")).status_code == 200
        assert (await client.post(f"/admin/bots/{seeded_bot.id}/toggle", data={"csrf_token": csrf})).status_code in {302, 303}
        csrf = await _csrf(client, f"/admin/bots/{seeded_bot.id}/telegram")
        assert (await client.post(f"/admin/bots/{seeded_bot.id}/telegram/check", data={"csrf_token": csrf})).status_code in {302, 303}
        csrf = await _csrf(client, f"/admin/bots/{seeded_bot.id}/telegram")
        assert (await client.post(f"/admin/bots/{seeded_bot.id}/telegram/simulate-message", data={"csrf_token": csrf, "telegram_id": "9001", "text": "проверка"})).status_code in {302, 303}
        csrf = await _csrf(client, f"/admin/bots/{seeded_bot.id}/telegram")
        assert (await client.post(f"/admin/bots/{seeded_bot.id}/telegram/simulate-pdf", data={"csrf_token": csrf, "telegram_id": "9001"})).status_code in {302, 303}

        assert (await client.get("/admin/products?bot_id=0")).status_code == 200
        assert (await client.get("/admin/products/999999/edit")).status_code == 404
        assert (await client.get(f"/admin/reports/{fixture.report.id}/download")).content.startswith(b"%PDF")
        assert "Stage78 report" in (await client.get(f"/admin/reports/{fixture.report.id}/html")).text
        assert (await client.get("/admin/reports/999999/download")).status_code == 404
        assert (await client.get("/admin/reports/preview-html", params={"bot_id": seeded_bot.id, "product_code": "bad_code"})).status_code == 200

        csrf = await _csrf(client, "/admin/bots/new")
        logout = await client.post("/admin/logout", data={"csrf_token": csrf})
        assert logout.status_code in {302, 303}


async def test_stage78_payment_prompt_and_report_admin_edges(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: покрывает edge-ветки платежных настроек, prompt lifecycle и report actions."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    fixture = await _report_fixture(session, seeded_bot, tmp_path)
    async with await _client(session) as client:
        csrf = await _login(client)
        create_stars = await client.post(
            "/admin/payment-settings",
            data={
                "csrf_token": csrf,
                "bot_id": seeded_bot.id,
                "provider": "telegram_stars",
                "is_active": "true",
                "currency": "RUB",
                "payload_secret": "payload-secret-stage78",
            },
        )
        assert create_stars.status_code in {302, 303}
        stars = (await session.execute(select(BotPaymentSetting).where(BotPaymentSetting.bot_id == seeded_bot.id, BotPaymentSetting.provider == "telegram_stars"))).scalar_one()
        assert (await client.get(f"/admin/payment-settings/{stars.id}/test")).status_code == 200
        csrf = await _csrf(client, f"/admin/payment-settings/{stars.id}/test")
        assert (await client.post(f"/admin/payment-settings/{stars.id}/check", data={"csrf_token": csrf})).status_code in {302, 303}
        csrf = await _csrf(client, f"/admin/payment-settings/{stars.id}/test")
        sandbox = await client.post(f"/admin/payment-settings/{stars.id}/test", data={"csrf_token": csrf})
        assert sandbox.status_code in {302, 303}
        assert (await client.get("/admin/payment-settings/999999/test")).status_code == 404

        csrf = await _csrf(client, "/admin/prompts")
        create_prompt = await client.post(
            "/admin/prompts",
            data={
                "csrf_token": csrf,
                "bot_id": seeded_bot.id,
                "code": "finance_report",
                "version": "stage78",
                "system_prompt": "Система Stage78",
                "user_prompt_template": "Имя {name}, продукт {product_code}, astro {astro_json}",
                "safety_rules": "без гарантий",
                "output_structure": "разделы",
                "is_active": "true",
            },
        )
        assert create_prompt.status_code in {302, 303}
        prompt = (await session.execute(select(Prompt).where(Prompt.bot_id == seeded_bot.id, Prompt.version == "stage78"))).scalar_one()
        assert (await client.get(f"/admin/prompts/{prompt.id}/edit")).status_code == 200
        assert (await client.get(f"/admin/prompts/{prompt.id}/preview")).status_code == 200
        csrf = await _csrf(client, f"/admin/prompts/{prompt.id}/edit")
        assert (await client.post(f"/admin/prompts/{prompt.id}/deactivate", data={"csrf_token": csrf})).status_code in {302, 303}
        csrf = await _csrf(client, f"/admin/prompts/{prompt.id}/edit")
        assert (await client.post(f"/admin/prompts/{prompt.id}/activate", data={"csrf_token": csrf})).status_code in {302, 303}
        csrf = await _csrf(client, f"/admin/prompts/{prompt.id}/edit")
        generated = await client.post(f"/admin/prompts/{prompt.id}/test-generate", data={"csrf_token": csrf})
        assert generated.status_code == 200
        global_prompt = (await session.execute(select(Prompt).where(Prompt.bot_id.is_(None), Prompt.code == "relationship_report"))).scalars().first()
        csrf = await _csrf(client, f"/admin/prompts/{prompt.id}/edit")
        copied = await client.post(f"/admin/prompts/{global_prompt.id}/copy-to-bot", data={"csrf_token": csrf, "target_bot_id": seeded_bot.id})
        assert copied.status_code in {302, 303}
        assert (await client.get("/admin/prompts/999999/preview")).status_code == 404

        for path in [
            f"/admin/users?q={fixture.user.telegram_id}",
            f"/admin/orders?bot_id={seeded_bot.id}&status=completed&product=finance_report&q={fixture.order.id}",
            f"/admin/payments?bot_id={seeded_bot.id}&provider=mock&status=succeeded",
            f"/admin/reports?bot_id={seeded_bot.id}&status=ready",
            "/admin/settings",
            "/admin/ai",
            "/admin/logs?action=login",
        ]:
            response = await client.get(path)
            assert response.status_code == 200, path

        csrf = await _csrf(client, f"/admin/reports/{fixture.report.id}")
        resend = await client.post(f"/admin/reports/{fixture.report.id}/resend", data={"csrf_token": csrf})
        assert resend.status_code in {302, 303}
        csrf = await _csrf(client, f"/admin/orders/{fixture.order.id}")
        order_resend = await client.post(f"/admin/orders/{fixture.order.id}/resend", data={"csrf_token": csrf})
        assert order_resend.status_code in {302, 303}
        assert (await client.get("/admin/payments/999999")).status_code == 404
        assert (await client.get("/admin/orders/999999")).status_code == 404
        assert (await client.get("/admin/reports/999999")).status_code == 404


def test_stage78_admin_helpers_cover_error_branches(session):
    """Русский комментарий: напрямую покрывает маленькие helper-ветки, которые не видны через HTML формы."""
    assert admin_routes.checkbox(True) is True
    assert admin_routes.checkbox("yes") is True
    assert admin_routes.checkbox("off") is False
    assert admin_routes._logo_extension_from_signature(b"\x89PNG\r\n\x1a\nrest") == ".png"
    assert admin_routes._logo_extension_from_signature(b"\xff\xd8\xffrest") == ".jpg"
    assert admin_routes._logo_extension_from_signature(b"RIFF0000WEBPrest") == ".webp"
    assert admin_routes._logo_extension_from_signature(b"<svg></svg>") is None
    assert admin_routes.webhook_url("telegram_stars", 1).endswith("/telegram/webhook/1")
    assert admin_routes.webhook_url("mock", 12).endswith("/webhooks/payments/mock/12")
