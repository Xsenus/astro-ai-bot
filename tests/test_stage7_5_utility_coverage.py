"""Русский комментарий: дополнительные тесты Stage 7.5 закрывают утилиты, provider base и edge cases."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.config import settings
from app.services.astro.timezone import infer_timezone
from app.services.payments.base import PaymentCreateRequest, PaymentProvider
from app.services.payments.mock_provider import MockPaymentProvider
from app.services.settings.report_settings import ReportSettingsService
from app.utils.dates import (
    DateParseError,
    TimeParseError,
    format_date_ru,
    format_time_ru,
    parse_birth_date,
    parse_birth_time,
    to_timezone,
    utc_now,
    validate_city,
    validate_name,
)


class MinimalPaymentProvider(PaymentProvider):
    """Русский комментарий: минимальный provider для проверки базовых методов PaymentProvider."""

    provider_name = "minimal"

    async def create_payment(self, request, settings):
        """Русский комментарий: в этом тесте create_payment не нужен."""

        raise NotImplementedError

    async def parse_webhook(self, payload, headers, settings):
        """Русский комментарий: в этом тесте parse_webhook не нужен."""

        raise NotImplementedError


def test_date_utils_parse_valid_values_and_formatting():
    """Русский комментарий: проверяет успешный парсинг даты, времени, имени и города."""

    assert parse_birth_date("14.08.1992").year == 1992
    assert parse_birth_date("1992-08-14").month == 8
    assert parse_birth_time("08:45").hour == 8
    assert parse_birth_time("не знаю") is None
    assert validate_name("  Анна  ") == "Анна"
    assert validate_city("  Москва  ") == "Москва"
    assert format_date_ru(parse_birth_date("14.08.1992")) == "14.08.1992"
    assert format_time_ru(parse_birth_time("08:45")) == "08:45"
    assert format_date_ru(None) == "—"
    assert format_time_ru(None) == "—"


def test_date_utils_reject_invalid_values():
    """Русский комментарий: проверяет ошибки даты, времени, имени и города."""

    with pytest.raises(DateParseError):
        parse_birth_date("01.01.1800")
    with pytest.raises(DateParseError):
        parse_birth_date("not-a-date")
    with pytest.raises(TimeParseError):
        parse_birth_time("25:99")
    with pytest.raises(ValueError):
        validate_name("А")
    with pytest.raises(ValueError):
        validate_city("М")


@pytest.mark.parametrize("value", [
    "14 августа 1992 г.", "14 авг. 1992", "14-08-1992", "14авг1992", "14‑авг‑1992", "140892", "14−08−1992",
    "Д. Р.: 14.08.1992 г. р.", "Дата рождения — 14 августа 1992 года рождения",
    "14 Aug. 1992", "Date of birth: August 14, 1992", "DOB: August 14th, 1992", "14th Aug. 1992.",
    "Дата рождения — 14.08.1992.", "08/14/1992",
    "\ufeff14.\u200b08.1992\u200e", "\u206614,08,1992\u2069",
])
def test_telegram_birth_date_formats(value):
    """Проверяет три пользовательских варианта одной и той же даты рождения."""
    assert parse_birth_date(value) == date(1992, 8, 14)


@pytest.mark.parametrize(("value", "expected"), [
    ("0845", time(8, 45)), ("8 ч 45 мин", time(8, 45)), ("8:45 вечера", time(20, 45)),
    ("полдень", time(12)), ("полночь", time(0)),
    ("11:45 ночи", time(23, 45)), ("12 часов ночи", time(0)),
    ("8:45 p. m.", time(20, 45)), ("12:15 AM", time(0, 15)), ("12:15 PM", time(12, 15)),
    ("22:45 вечером", time(22, 45)), ("в половине девятого утра", time(8, 30)),
    ("полпервого дня", time(12, 30)), ("полвторого ночи", time(1, 30)),
    ("пол‑одиннадцатого вечера", time(22, 30)), ("четверть девятого утра", time(8, 15)),
    ("четверть первого ночи", time(0, 15)), ("без четверти девять вечера", time(20, 45)),
    ("без четверти двенадцать ночи", time(23, 45)), ("без 5 минут 7 утра", time(6, 55)),
    ("без двадцати пяти минут семь вечера", time(18, 35)), ("без четверти 21", time(20, 45)),
    ("Время рождения: восемь часов сорок пять минут вечера", time(20, 45)),
    ("в двадцать три сорок восемь", time(23, 48)), ("в три ноль пять ночи", time(3, 5)),
    ("ноль пять", time(0, 5)), ("четырнадцать часов", time(14)),
    ("8ч45м", time(8, 45)), ("в 8:45:00", time(8, 45)), ("время рождения: 0845 PM", time(20, 45)),
    ("08–45", time(8, 45)), ("08:45 вечера.", time(20, 45)), ("не помню", None),
    ("\u200f08:45\u202c", time(8, 45)), ("пять минут девятого утра", time(8, 5)),
    ("десять минут восьмого вечера", time(19, 10)), ("пятнадцать мин первого дня", time(12, 15)),
    ("полпервого утра", time(0, 30)),
    ("Время рождения неизвестно.", None), ("Не знаю время!", None),
    ("Время рождения — 08:45", time(8, 45)), ("Time of birth: 8h45", time(8, 45)),
    ("Birth time: 8h45 p.m.", time(20, 45)), ("Родилась в 08:45.", time(8, 45)),
])
def test_telegram_birth_time_formats(value, expected):
    """Проверяет минутную точность, части суток и пограничные значения часов."""
    assert parse_birth_time(value) == expected


def test_telegram_impossible_birth_date():
    """Февраль с невозможным днём должен приводить к понятной ошибке разбора."""
    with pytest.raises(DateParseError):
        parse_birth_date("31 февраля 1992")


@pytest.mark.parametrize("value", [
    "24:45", "13 вечера", "45 минут", "8 мин", "двадцать три минуты", "двадцать четыре часа",
    "восемь часов шестьдесят минут", "без нуля девять", "без четверти 24", "без четверти 13 утра", "?...",
])
def test_telegram_invalid_birth_times(value):
    """Неверные часы и длительность в минутах не должны становиться временем рождения."""
    with pytest.raises(TimeParseError):
        parse_birth_time(value)


@pytest.mark.parametrize(("value", "options"), [
    ("без десяти семь", ("06:50", "18:50")),
    ("четверть первого", ("00:15", "12:15")),
    ("без четверти девять", ("08:45", "20:45")),
    ("восемь часов сорок пять минут", ("08:45", "20:45")),
    ("двенадцать часов", ("00:00", "12:00")),
    ("12:15 утра", ("00:15", "12:15")),
    ("двенадцать часов утра", ("00:00", "12:00")),
    ("пять минут девятого", ("08:05", "20:05")),
])
def test_spoken_birth_time_suggests_only_plausible_values(value, options):
    """Оставляет пользователю выбор части суток вместо догадки о местном времени."""
    with pytest.raises(TimeParseError) as caught:
        parse_birth_time(value)
    assert caught.value.suggestions == options
    assert all(parse_birth_time(candidate).strftime("%H:%M") == candidate for candidate in options)


@pytest.mark.parametrize("value", ["около восьми утра", "примерно в 8:45", "с 8 до 9 утра", "≈ 20:30"])
def test_approximate_birth_time_needs_an_explicit_answer(value):
    """Запрашивает уточнение и сохраняет возможность явно указать неизвестное время."""
    with pytest.raises(TimeParseError, match="приблизительное время") as caught:
        parse_birth_time(value)
    assert not caught.value.suggestions
    assert parse_birth_time("не знаю") is None


@pytest.mark.parametrize("value", ["8–9 утра", "08-09", "23-02", "с 08:30—09:30", "8–9 PM"])
def test_hour_intervals_need_exact_input_before_creating_a_birth_chart(value):
    """Просит уточнить часы через двоеточие без догадки о минутах интервала."""
    with pytest.raises(TimeParseError, match="интервал времени") as caught:
        parse_birth_time(value)
    assert not caught.value.suggestions


def test_timezone_utils_and_utc_now():
    """Русский комментарий: проверяет timezone helper без сетевых зависимостей."""

    now = utc_now()
    assert now.tzinfo is UTC
    assert to_timezone(datetime(2026, 1, 1, tzinfo=UTC), "Europe/Amsterdam").tzinfo is not None
    assert infer_timezone("Амстердам") == "Europe/Amsterdam"
    assert infer_timezone("Berlin") == "Europe/Berlin"
    assert infer_timezone("Лондон") == "Europe/London"
    assert infer_timezone("Москва") == "Europe/Moscow"
    assert infer_timezone("Unknown City") == "UTC"
    assert infer_timezone(None, explicit_timezone="Asia/Tbilisi") == "Asia/Tbilisi"


@pytest.mark.asyncio
async def test_payment_provider_base_defaults():
    """Русский комментарий: проверяет default check/refund/status/url методы provider base."""

    provider = MinimalPaymentProvider()
    checked = await provider.check_payment("pay_1", {})
    refunded = await provider.refund_payment("pay_1", Decimal("10.00"), {})

    assert checked.status == "pending"
    assert refunded.status == "refunded"
    assert await provider.verify_webhook_signature({}, {}, {}) is True
    assert provider.normalize_status("payment.succeeded") == "succeeded"
    assert provider.normalize_status("canceled") == "cancelled"
    assert provider.normalize_status("expired") == "failed"
    assert provider.normalize_status("refund") == "refunded"
    assert provider.normalize_status("strange") == "pending"
    assert provider.get_public_payment_url(SimpleNamespace(payment_url="https://pay.example")) == "https://pay.example"


@pytest.mark.asyncio
async def test_mock_payment_provider_edge_parsing(monkeypatch):
    """Русский комментарий: проверяет mock provider create/parse и устойчивость к плохим числам."""

    monkeypatch.setattr(settings, "base_url", "http://localhost:8000")
    provider = MockPaymentProvider()
    request = PaymentCreateRequest(
        bot_id=1,
        order_id=2,
        user_id=3,
        product_code="finance_report",
        amount=Decimal("990.00"),
        currency="RUB",
        description="Тестовый платёж",
    )
    created = await provider.create_payment(request, {})
    event = await provider.parse_webhook(
        {
            "provider_payment_id": created.provider_payment_id,
            "status": "success",
            "bot_id": "bad-int",
            "order_id": "2",
            "user_id": "",
            "amount": "bad-decimal",
            "currency": "RUB",
        },
        {},
        {},
    )

    assert created.payment_url == "http://localhost:8000/mock-payments/pending"
    assert event.status == "succeeded"
    assert event.bot_id is None
    assert event.order_id == 2
    assert event.user_id is None
    assert event.amount is None


@pytest.mark.asyncio
async def test_report_settings_service_get_existing_and_create(session, seeded_bot):
    """Русский комментарий: проверяет get_or_create для существующего и нового report settings."""

    service = ReportSettingsService(session)
    existing = await service.get_or_create(seeded_bot.id)
    again = await service.get_or_create(seeded_bot.id)

    assert existing.id == again.id
    assert existing.primary_color == seeded_bot.brand_primary_color

    with pytest.raises(ValueError):
        await service.get_or_create(999999)

@pytest.mark.asyncio
async def test_openai_provider_live_success_is_sanitized(monkeypatch):
    """Русский комментарий: проверяет live-ветку OpenAIProvider через fake httpx без сети."""

    from app.services.ai.openai_provider import OpenAIProvider

    class FakeResponse:
        """Русский комментарий: fake response имитирует успешный OpenAI-compatible ответ."""

        headers = {"x-request-id": "srv_req_1"}

        def raise_for_status(self):
            """Русский комментарий: успешный fake response не выбрасывает исключение."""

            return None

        def json(self):
            """Русский комментарий: возвращает usage и content для проверки токенов."""

            return {
                "model": "fake-model",
                "choices": [{"message": {"content": "Готовый AI ответ"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 7},
                "headers": {"Authorization": "secret"},
            }

    class FakeClient:
        """Русский комментарий: fake AsyncClient перехватывает post без сетевого вызова."""

        def __init__(self, timeout):
            """Русский комментарий: сохраняет timeout для совместимости с httpx.AsyncClient."""

            self.timeout = timeout

        async def __aenter__(self):
            """Русский комментарий: async context manager вход."""

            return self

        async def __aexit__(self, exc_type, exc, tb):
            """Русский комментарий: async context manager выход."""

            return False

        async def post(self, url, json, headers):
            """Русский комментарий: проверяет payload и возвращает fake response."""

            assert json["store"] is False
            assert "Authorization" in headers
            assert headers["X-Client-Request-Id"]
            return FakeResponse()

    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    monkeypatch.setattr(settings, "openai_model", "fake-model")
    monkeypatch.setattr(settings, "ai_input_usd_per_million", Decimal("1.00"))
    monkeypatch.setattr(settings, "ai_output_usd_per_million", Decimal("2.00"))
    monkeypatch.setattr("app.services.ai.openai_provider.httpx.AsyncClient", FakeClient)

    result = await OpenAIProvider().generate_text("system", "user", metadata={"bot_id": 1})

    assert result.content_text == "Готовый AI ответ"
    assert result.input_tokens == 11
    assert result.output_tokens == 7
    assert result.raw_response["server_request_id"] == "srv_req_1"
    assert "headers" not in result.raw_response
    assert result.cost_estimate > 0


@pytest.mark.asyncio
async def test_openai_provider_live_error_returns_safe_result(monkeypatch):
    """Русский комментарий: проверяет ошибку OpenAIProvider без retry storm и без сети."""

    from app.services.ai.openai_provider import OpenAIProvider

    class FailingClient:
        """Русский комментарий: fake AsyncClient всегда падает на post."""

        def __init__(self, timeout):
            """Русский комментарий: принимает timeout как настоящий httpx клиент."""

            self.timeout = timeout

        async def __aenter__(self):
            """Русский комментарий: async context manager вход."""

            return self

        async def __aexit__(self, exc_type, exc, tb):
            """Русский комментарий: async context manager выход."""

            return False

        async def post(self, url, json, headers):
            """Русский комментарий: имитирует сетевую ошибку."""

            raise RuntimeError("network down")

    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    monkeypatch.setattr(settings, "openai_model", "fake-model")
    monkeypatch.setattr(settings, "ai_max_retries", 0)
    monkeypatch.setattr("app.services.ai.openai_provider.httpx.AsyncClient", FailingClient)

    result = await OpenAIProvider().generate_text("system", "user")

    assert result.error_code == "openai_request_failed"
    assert result.content_text == ""
    assert result.output_tokens == 0
    assert result.raw_response["client_request_id"]
