"""Русский комментарий: модуль `tests/test_stage6_ai_reports.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import re
from datetime import date, time as dtime
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.order import Order
from app.models.prompt import Prompt
from app.models.report import AIGeneration, Report
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.repositories.users import UserRepository
from app.services.ai.base import AIReportResponse
from app.services.ai.mock_provider import MockAIProvider
from app.services.ai.openai_provider import OpenAIProvider
from app.services.ai.report_generator import ReportGenerator
from app.services.astro.calculator import MVPAstroCalculator
from app.services.prompts.service import PromptService
from app.services.reports.calculation_facts import report_calculation_facts
from app.services.reports.generation import ReportGenerationService
from app.services.reports.pdf_generator import PDFGenerator
from app.services.reports.quality_checker import ReportQualityChecker, resolve_calculated_references
from app.services.reports.renderer import ReportRenderer

PRODUCT_CODES = [
    "free_mini_report",
    "finance_report",
    "relationship_report",
    "child_report",
    "solar_year_report",
    "vip_all_reports",
]


async def create_paid_order(session: AsyncSession, bot, *, product_code: str = "finance_report", name: str = "Анна") -> Order:
    """Русский комментарий: функция `create_paid_order` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user = await UserRepository(session).get_or_create_telegram_user(
        bot_id=bot.id,
        telegram_id=800000 + hash(product_code) % 10000,
        username=f"stage6_{product_code}",
        first_name=name,
        last_name="Stage6",
    )
    profile = await BirthProfileRepository(session).create(
        bot_id=bot.id,
        user_id=user.id,
        name=name,
        birth_date=date(1992, 8, 14),
        birth_time=dtime(8, 45),
        birth_city="Москва",
        timezone="Europe/Moscow",
    )
    product = await ProductRepository(session).get_by_code(code=product_code, bot_id=bot.id)
    order = await OrderRepository(session).create(
        bot_id=bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="paid",
    )
    return order


async def async_client_with_session(session: AsyncSession) -> httpx.AsyncClient:
    """Русский комментарий: функция `async_client_with_session` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: функция `override_get_session` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver", follow_redirects=False)


async def login(client: httpx.AsyncClient) -> str:
    """Русский комментарий: функция `login` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    page = await client.get("/admin/login")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    response = await client.post("/admin/login", data={"username": "admin", "password": "password", "csrf_token": token})
    assert response.status_code in {302, 303}
    return token


async def csrf(client: httpx.AsyncClient, path: str) -> str:
    """Русский комментарий: функция `csrf` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    page = await client.get(path)
    assert page.status_code == 200
    match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
    assert match
    return match.group(1)


@pytest.mark.asyncio
async def test_mock_ai_provider_generates_all_report_types():
    """Русский комментарий: функция `test_mock_ai_provider_generates_all_report_types` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider = MockAIProvider()
    for code in PRODUCT_CODES:
        result = await provider.generate_text(
            "system",
            "user",
            metadata={"product_code": code, "context": {"profile": {"name": "Анна", "birth_city": "Москва"}, "astro": {"sun_sign": "Лев", "moon_sign": "Рыбы", "ascendant": "Весы"}}},
        )
        assert result.provider == "mock"
        assert result.input_tokens > 0
        assert result.output_tokens > 0
        assert "Анна" in result.content_text
        assert "дисклеймер" in result.content_text.lower() or "disclaimer" in result.content_text.lower()
        if code == "child_report":
            assert "## Дневник наблюдений" in result.content_text
            assert "## Как проверить способ поддержки" in result.content_text
            assert ReportQualityChecker().check(text=result.content_text, product_code=code, user_name="Анна").passed


@pytest.mark.asyncio
async def test_openai_provider_does_not_call_live_api_when_disabled(monkeypatch):
    """Русский комментарий: функция `test_openai_provider_does_not_call_live_api_when_disabled` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    monkeypatch.setattr(settings, "allow_live_ai_calls", False)
    monkeypatch.setattr(settings, "openai_model", "gpt-4o-mini")

    async def forbidden_post(*args, **kwargs):  # pragma: no cover - should never be called
        """Русский комментарий: функция `forbidden_post` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raise AssertionError("live OpenAI HTTP call attempted")

    monkeypatch.setattr(httpx.AsyncClient, "post", forbidden_post)
    result = await OpenAIProvider().generate_text("system", "user", metadata={"product_code": "finance_report", "context": {"profile": {"name": "Анна"}, "astro": {}}})
    assert result.provider == "openai"
    assert result.raw_response["simulated"] is True
    assert result.finish_reason == "disabled_simulation"


@pytest.mark.asyncio
async def test_prompt_resolution_bot_specific_overrides_global(session, seeded_bot):
    """Русский комментарий: функция `test_prompt_resolution_bot_specific_overrides_global` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    prompt = Prompt(
        bot_id=seeded_bot.id,
        code="finance_report",
        version="bot-v2",
        system_prompt="bot system",
        user_prompt_template="bot template for {name}",
        safety_rules="safe",
        output_structure="finance structure",
        is_active=True,
    )
    session.add(prompt)
    await session.flush()
    resolved = await PromptService(session).resolve_prompt(code="finance_report", bot_id=seeded_bot.id)
    assert resolved.prompt_id == prompt.id
    assert resolved.source == "bot_specific"
    assert resolved.version == "bot-v2"


@pytest.mark.asyncio
async def test_prompt_fallback_works(session):
    """Русский комментарий: функция `test_prompt_fallback_works` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    resolved = await PromptService(session).resolve_prompt(code="unknown_report", bot_id=999)
    assert resolved.prompt_id is None
    assert resolved.source == "builtin_safe_fallback"
    assert "без" in resolved.safety_rules.lower()


@pytest.mark.asyncio
async def test_astro_context_built_for_each_product_code():
    """Русский комментарий: функция `test_astro_context_built_for_each_product_code` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    calculator = MVPAstroCalculator()
    profile = {"name": "Анна", "birth_date": "1992-08-14", "birth_time": "08:45", "birth_city": "Москва"}
    for code in PRODUCT_CODES:
        context = await calculator.build_report_context(profile, code)
        assert context["input"]["name"] == "Анна"
        assert context["chart"]["sun_sign"]
        assert context["interpretation_context"]["recommendations_seed"]
        assert context["disclaimer"].startswith("MVP")


@pytest.mark.asyncio
async def test_report_generator_saves_ai_generation(session, seeded_bot):
    """Русский комментарий: функция `test_report_generator_saves_ai_generation` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    order = await create_paid_order(session, seeded_bot, product_code="finance_report")
    report = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=True)
    generation = (await session.execute(select(AIGeneration).where(AIGeneration.report_id == report.id))).scalar_one()
    assert report.status == "ready"
    assert generation.provider == "mock"
    assert generation.prompt_type == "finance_report"
    assert dict(report_calculation_facts(report.chart_data))["Пояснения"] == (
        "Пояснения и упражнения собраны из материалов Astro AI."
    )


async def test_pdf_recovery_uses_the_saved_chart(session, seeded_bot, monkeypatch, tmp_path):
    """Потеря файла не требует нового расчёта и не меняет карту отчёта."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    order = await create_paid_order(session, seeded_bot)
    service = ReportGenerationService(session)

    async def unavailable(*_args, **_options):
        """Имитирует прерванную запись первого PDF."""
        raise RuntimeError("Test disk interruption")

    with monkeypatch.context() as failure:
        failure.setattr(PDFGenerator, "generate_from_html", unavailable)
        failed = await service.generate_for_order(order=order, create_pdf=True)
    chart = await session.scalar(select(Report.chart_data).where(Report.id == failed.id))
    assert chart["natal"]["positions"]["Луна"]["longitude"] > 0
    assert failed.status == "pdf_failed"

    def redundant_calculation(*_args, **_options):
        """Выявляет лишнее обращение к расчёту при восстановлении."""
        raise AssertionError("The chart has already been saved")

    monkeypatch.setattr("app.services.ai.report_generator.natal_ephemeris", redundant_calculation)
    recovered = await service.generate_for_order(order=order, create_pdf=True)
    assert recovered.id == failed.id and recovered.status == "ready" and recovered.chart_data == chart
    html = Path(recovered.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
    assert "Карта рождения" in html and 'data-point="Луна"' in html


@pytest.mark.asyncio
async def test_token_usage_saved(session, seeded_bot):
    """Русский комментарий: функция `test_token_usage_saved` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    order = await create_paid_order(session, seeded_bot, product_code="relationship_report")
    report = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=False)
    generation = (await session.execute(select(AIGeneration).where(AIGeneration.report_id == report.id))).scalar_one()
    assert generation.input_tokens and generation.input_tokens > 0
    assert generation.output_tokens and generation.output_tokens > 0


@pytest.mark.asyncio
async def test_cost_estimate_saved(session, seeded_bot):
    """Русский комментарий: функция `test_cost_estimate_saved` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    order = await create_paid_order(session, seeded_bot, product_code="solar_year_report")
    report = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=False)
    generation = (await session.execute(select(AIGeneration).where(AIGeneration.report_id == report.id))).scalar_one()
    assert generation.cost_estimate is not None


@pytest.mark.asyncio
async def test_quality_checker_passes_valid_report():
    """Русский комментарий: функция `test_quality_checker_passes_valid_report` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    text = (await MockAIProvider().generate_text("system", "user", metadata={"product_code": "finance_report", "context": {"profile": {"name": "Анна"}, "astro": {}}})).content_text
    result = ReportQualityChecker().check(text=text, product_code="finance_report", user_name="Анна")
    assert result.passed is True
    assert result.score >= 70


@pytest.mark.asyncio
async def test_quality_checker_rejects_forbidden_phrases():
    """Русский комментарий: функция `test_quality_checker_rejects_forbidden_phrases` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    text = "Анна, денежный стиль. сильные стороны. риски. форматы работы. рекомендации. ближайший фокус. дисклеймер. 100% точно случится доход гарантирован."
    result = ReportQualityChecker().check(text=text, product_code="finance_report", user_name="Анна")
    assert result.passed is False
    assert result.errors


@pytest.mark.asyncio
async def test_child_report_safety_check():
    """Русский комментарий: функция `test_child_report_safety_check` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    text = "Анна. темперамент. сильные стороны. обучение. родителю. чего избегать. disclaimer. Это плохой ребёнок и диагноз."
    result = ReportQualityChecker().check(text=text, product_code="child_report", user_name="Анна")
    assert result.passed is False
    assert any("child" in error for error in result.errors)


@pytest.mark.asyncio
async def test_failed_quality_check_does_not_send_report(session, seeded_bot, monkeypatch):
    """Русский комментарий: функция `test_failed_quality_check_does_not_send_report` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.services.reports import order_report_service

    async def bad_generate(self, *, bot_id, product_code, language, profile):
        """Русский комментарий: функция `bad_generate` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return AIReportResponse(
            text="Анна, это 100% точно случится. Дисклеймер отсутствует как нормальная структура.",
            model="bad-model",
            provider="mock",
            input_tokens=10,
            output_tokens=10,
            prompt_version="bad-v1",
            prompt_input="bad",
            prompt_output="bad",
        )

    monkeypatch.setattr(order_report_service.ReportGenerator, "generate", bad_generate)
    order = await create_paid_order(session, seeded_bot, product_code="finance_report")
    report = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=True, send_to_telegram=True)
    assert report.status == "failed_quality_check"
    assert report.pdf_file_path is None
    refreshed_order = await session.get(Order, order.id)
    assert refreshed_order.status == "failed_quality_check"


def test_external_calculations_require_correct_chart_references():
    """Проверяет разные карты, формы записи придуманных значений и некорректные метки."""
    anchors = {"natal:Солнце": "Карта рождения · Солнце (Лев)", "solar:Солнце": "Соляр · Солнце (Лев, дом 2)"}
    resolved, error = resolve_calculated_references(
        "Лев, опора задания: [[natal:Солнце]]. На год: [[solar:Солнце]].", anchors, "vip_all_reports",
    )
    assert error is None and all(label in resolved for label in anchors.values())
    assert "[[" not in resolved and "]]" not in resolved
    assert resolve_calculated_references("Опора: [[solar:Солнце]].", anchors, "solar_year_report")[1] is None
    assert resolve_calculated_references("Опора: [[natal:Солнце]].", anchors, "vip_all_reports")[1] == (
        "missing_calculation_reference"
    )
    for text in ("[[natal:Луна]]", "[[natal:Солнце", "[[natal:Солнце]]] и [[solar:неизвестно]]"):
        assert resolve_calculated_references(text, anchors, "vip_all_reports")[1] == "unknown_calculation_reference"
    for claim in (
        "Солнце - Рыбы", "Луна в знаке Весов", "Солнце во втором доме", "Асцендент в 9-м доме",
        "Долгота 142,56°", "Соляр начнётся 12 августа 2027", "2027-08-12", "Время 09:45",
        "Марс образует квадрат с Юпитером",
    ):
        text = f"Основа: [[natal:Солнце]]. Основа года: [[solar:Солнце]]. {claim}."
        assert resolve_calculated_references(text, anchors, "vip_all_reports")[1] == "unverified_calculation_in_text"


@pytest.mark.parametrize("extra", ["", "Непроверенное обещание. Солнце в Рыбах и 21.02.2030 начнётся цикл."])
async def test_paid_report_renders_calculated_facts_or_uses_checked_local_text(
    session, seeded_bot, monkeypatch, tmp_path, extra,
):
    """Выпускает оплаченный PDF из проверенного ответа или из локального разбора при расхождении."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "ai_cache_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    headings = (
        "Денежный стиль", "Сильные стороны", "Риски", "Форматы работы",
        "Рекомендации", "Ближайший фокус", "Дисклеймер",
    )
    external_text = (
        "Анна, проверь одну договорённость. Основа упражнения: [[natal:Солнце]].\n\n"
        + "\n\n".join(f"## {section}\nЗапиши один результат, который можно сравнить." for section in headings)
        + "\n\n" + extra
    )
    provider = AsyncMock()
    provider.provider_name = "openai"
    provider.model = "synthetic-editor"
    provider.generate_report.return_value = AIReportResponse(text=external_text, model=provider.model, provider="openai")
    monkeypatch.setattr(ReportGenerator, "get_provider", lambda self, product_code: (provider, "external_provider"))

    order = await create_paid_order(session, seeded_bot)
    report = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=True)
    provider.generate_report.assert_awaited_once()
    assert "natal:Солнце" in provider.generate_report.call_args.args[0].system_prompt
    assert report.status == "ready" and report.quality_status == "passed"
    assert report.chart_data["natal"]["positions"]["Солнце"]["sign"] == "Лев"
    assert "Положения на момент рождения" in report.content_text and "[[" not in report.content_text
    assert Path(report.pdf_file_path).read_bytes().startswith(b"%PDF-")
    generation = await session.scalar(select(AIGeneration).where(AIGeneration.report_id == report.id))
    if extra:
        text_origin = "Пояснения и упражнения собраны из материалов Astro AI."
        assert generation.generation_source == "local_fallback"
        assert generation.raw_payload["calculation_reference_error"] == "unverified_calculation_in_text"
        assert "Непроверенное обещание" not in report.content_text and "21.02.2030" not in report.content_text
    else:
        text_origin = "Внешний ИИ подготовил пояснения по данным отчёта."
        assert generation.generation_source == "external_provider"
        assert "Основа упражнения: Карта рождения · Солнце (Лев" in report.content_text
    assert dict(report_calculation_facts(report.chart_data))["Пояснения"] == text_origin
    assert text_origin in Path(report.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")

    repeat = await create_paid_order(session, seeded_bot)
    cached = await ReportGenerationService(session).generate_for_order(order=repeat, create_pdf=False)
    cached_generation = await session.scalar(select(AIGeneration).where(AIGeneration.report_id == cached.id))
    assert cached_generation.generation_source == "application_cache"
    assert dict(report_calculation_facts(cached.chart_data))["Пояснения"] == text_origin
    provider.generate_report.assert_awaited_once()


@pytest.mark.asyncio
async def test_pdf_renders_improved_report_html(session, seeded_bot):
    """Русский комментарий: функция `test_pdf_renders_improved_report_html` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    text = (await MockAIProvider().generate_text("system", "user", metadata={"product_code": "finance_report", "context": {"profile": {"name": "Анна"}, "astro": {}}})).content_text
    renderer = ReportRenderer()
    path = await renderer.render_pdf(
        bot=seeded_bot,
        product_code="finance_report",
        title="Preview Finance",
        content_text=text,
        profile={"name": "Анна", "birth_date": "14.08.1992", "birth_time": "08:45", "birth_city": "Москва"},
        report_id="stage6_test",
        report_settings=None,
    )
    assert path.exists()
    html_path = Path(str(path)).with_suffix(".html")
    assert html_path.exists()
    html = html_path.read_text(encoding="utf-8")
    assert "cover-meta" in html
    assert "Как читать отчёт" in html
    assert "insight-card" in html
    assert "Итоговый чеклист" in html


@pytest.mark.asyncio
async def test_preview_html_works_for_each_product(session, seeded_bot):
    """Русский комментарий: функция `test_preview_html_works_for_each_product` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await async_client_with_session(session) as client:
        await login(client)
        for code in PRODUCT_CODES:
            response = await client.get(f"/admin/reports/preview-html?bot_id={seeded_bot.id}&product_code={code}")
            assert response.status_code == 200
            if code == "free_mini_report":
                assert "Итоговый чеклист" in response.text
            else:
                assert "План на четыре недели" in response.text
                assert "Неделя 4" in response.text
            if code == "child_report":
                assert "Мира" in response.text and "18.03.2018" in response.text
            else:
                assert "Анна" in response.text and "14.08.1992" in response.text


@pytest.mark.asyncio
async def test_preview_pdf_works_with_fallback(session, seeded_bot):
    """Русский комментарий: функция `test_preview_pdf_works_with_fallback` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await async_client_with_session(session) as client:
        await login(client)
        response = await client.get(f"/admin/reports/preview-pdf?bot_id={seeded_bot.id}&product_code=finance_report")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/pdf")


@pytest.mark.asyncio
async def test_admin_ai_page_opens(session, seeded_bot):
    """Русский комментарий: функция `test_admin_ai_page_opens` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await async_client_with_session(session) as client:
        await login(client)
        response = await client.get("/admin/ai")
        assert response.status_code == 200
        assert "AI provider" in response.text or "Provider" in response.text


@pytest.mark.asyncio
async def test_admin_prompt_test_generation_works(session, seeded_bot):
    """Русский комментарий: функция `test_admin_prompt_test_generation_works` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    prompt = (await session.execute(select(Prompt).where(Prompt.code == "finance_report"))).scalars().first()
    async with await async_client_with_session(session) as client:
        await login(client)
        token = await csrf(client, f"/admin/prompts/{prompt.id}/preview")
        response = await client.post(f"/admin/prompts/{prompt.id}/test-generate", data={"csrf_token": token})
        assert response.status_code == 200
        assert "Mock AI output" in response.text
        assert "Анна" in response.text


@pytest.mark.asyncio
async def test_report_detail_shows_ai_metadata(session, seeded_bot):
    """Русский комментарий: функция `test_report_detail_shows_ai_metadata` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    order = await create_paid_order(session, seeded_bot, product_code="finance_report")
    report = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=False)
    async with await async_client_with_session(session) as client:
        await login(client)
        response = await client.get(f"/admin/reports/{report.id}")
        assert response.status_code == 200
        assert "AI generation" in response.text
        assert "tokens" in response.text
        assert "quality" in response.text.lower()


@pytest.mark.asyncio
async def test_regenerate_report_with_latest_prompt_works(session, seeded_bot):
    """Русский комментарий: функция `test_regenerate_report_with_latest_prompt_works` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    order = await create_paid_order(session, seeded_bot, product_code="finance_report")
    report = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=False)
    async with await async_client_with_session(session) as client:
        await login(client)
        token = await csrf(client, f"/admin/reports/{report.id}")
        response = await client.post(f"/admin/reports/{report.id}/regenerate", data={"csrf_token": token})
        assert response.status_code in {302, 303}
    refreshed = await session.get(Report, report.id)
    assert refreshed.status == "ready"


@pytest.mark.asyncio
async def test_no_live_ai_call_when_allow_live_ai_calls_false(monkeypatch):
    """Русский комментарий: функция `test_no_live_ai_call_when_allow_live_ai_calls_false` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    monkeypatch.setattr(settings, "allow_live_ai_calls", False)
    called = {"value": False}

    async def forbidden_post(self, *args, **kwargs):
        """Русский комментарий: функция `forbidden_post` в `tests/test_stage6_ai_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        called["value"] = True
        raise AssertionError("live call attempted")

    monkeypatch.setattr(httpx.AsyncClient, "post", forbidden_post)
    result = await OpenAIProvider().generate_text("system", "user", metadata={"product_code": "free_mini_report", "context": {"profile": {"name": "Анна"}, "astro": {}}})
    assert called["value"] is False
    assert result.raw_response["simulated"] is True
