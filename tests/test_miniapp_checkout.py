"""Проверяет новые форматы анкеты, Mini App и штатные квитанции Telegram Stars."""

import hashlib
import hmac
import json
import os
from calendar import monthrange
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from functools import partial
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm.attributes import set_committed_value

from app.api.routes import miniapp_journal as miniapp_routes
from app.api.routes.miniapp import verify_init_data
from app.bot.handlers.payments import stars_success
from app.bot.handlers.start import start
from app.config import settings
from app.services.reports.samples import (
    CHILD_SAMPLE_CODES,
    DATE_ONLY_SAMPLES,
    FINANCE_SAMPLE_CODES,
    PAIR_SAMPLE,
    report_sample_pages,
    report_sample_reading,
)
from app.database import get_session
from app.main import create_app
from app.models.admin_log import AdminLog
from app.models.birth_profile import BirthProfile
from app.models.bot import BotPaymentSetting
from app.models.daily_practice_note import DailyPracticeNote
from app.models.month_note import MonthNote
from app.models.order import Order
from app.models.payment import Payment
from app.models.report import Report
from app.models.report_practice import ReportPracticeProgress
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.repositories.reports import ReportRepository
from app.services.admin.secrets import encrypt_json
from app.services.ai.report_generator import ReportGenerator
from app.services.astro import daily_practice_journal
from app.services.astro.numerology import recent_day_practices
from app.services.reports.career import CAREER_PRODUCT, CAREER_WORKSHEET_TITLE
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.stars_checkout import prepare_stars_invoice, validate_stars_receipt
from app.services.payments.base import PaymentCreateRequest
from app.services.payments.cryptopay_testnet import CryptoPayTestnetProvider
from app.services.payments.yookassa_provider import YooKassaProvider
from app.services.reports.generation import ReportGenerationService
from app.services.reports.finance_focus import finance_calendar_focus
from app.services.reports.month_journal import ADDITIONAL_MONTH_PLAN
from app.services.reports.order_report_service import OrderReportService
from app.services.reports.practice_plan import practice_plan
from app.services.reports.renderer import ReportRenderer
from app.services.telegram_delivery import TelegramDeliveryResult, TelegramDeliveryService
from app.utils.dates import (
    DateParseError, TimeParseError, parse_birth_date, parse_birth_time, parse_birth_time_with_offset,
    split_birth_datetime, split_birth_details, split_birth_form_fields,
)

TOKEN = "123456:" + "a" * 34
TERMS_URL = "https://shop.example/terms/v1"


def signed_init_data(user_id=12345, age=0):
    """Подписывает синтетические данные так же, как Telegram."""
    body = {"auth_date": str(int(datetime.now(UTC).timestamp()) - age),
            "user": json.dumps({"id": user_id, "first_name": "Анна"}, ensure_ascii=False)}
    check = "\n".join(f"{key}={value}" for key, value in sorted(body.items()))
    secret = hmac.digest(b"WebAppData", TOKEN.encode(), "sha256")
    return urlencode({**body, "hash": hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()})


@pytest.mark.parametrize("value", [
    "10071992", "10,07,1992", "10, 7, 1992", "１９９２／０７／１０", "19920710", "10 июля 1992",
    "10/07 1992", "1992/07/10", "10.07.92", "10 июля 92 г.", "Дата рождения: 1992.7.10",
])
def test_birth_date_formats_from_chat(value):
    """Распознаёт варианты из переписки и разные клавиатуры."""
    assert parse_birth_date(value) == date(1992, 7, 10)
    with pytest.raises(DateParseError):
        parse_birth_date("31021992")


def test_period_without_hour_is_not_an_exact_time():
    """Просит уточнить часы у неточного ответа и читает числовые варианты."""
    assert parse_birth_time("08 45") == time(8, 45)
    assert parse_birth_time("2 часа дня") == time(14, 0)
    with pytest.raises(TimeParseError, match="период суток"):
        parse_birth_time("днём")


def test_ambiguous_century_and_night_require_an_explicit_choice():
    """Предлагает уточнить дату и час перед записью неоднозначного ввода."""
    with pytest.raises(DateParseError, match="1905 или 2005") as short_year:
        parse_birth_date("10.07.05")
    assert short_year.value.suggestions == ("10.07.1905", "10.07.2005")
    with pytest.raises(DateParseError, match="Проверь день") as impossible:
        parse_birth_date("31.02.05")
    assert not impossible.value.suggestions
    assert parse_birth_date("29.02.00") == date(2000, 2, 29)
    with pytest.raises(TimeParseError, match="08:45 или 20:45") as night:
        parse_birth_time("8:45 ночи")
    assert night.value.suggestions == ("08:45", "20:45")
    with pytest.raises(TimeParseError, match="Добавь часть суток") as half:
        parse_birth_time("полдевятого")
    assert half.value.suggestions == ("08:30", "20:30")


def test_slash_birth_date_offers_both_orders_without_guessing():
    """Учитывает оба международных порядка и отбрасывает невозможные даты."""
    assert parse_birth_date("08/14/1992") == parse_birth_date("14/08/1992") == date(1992, 8, 14)
    assert parse_birth_date("02/29/00") == date(2000, 2, 29)
    assert parse_birth_date("03/03/1992") == date(1992, 3, 3)
    with pytest.raises(DateParseError, match="день и месяц") as different_order:
        parse_birth_date("０３／０８／１９９２")
    assert different_order.value.suggestions == ("03.08.1992", "08.03.1992")
    with pytest.raises(DateParseError) as order_and_year:
        parse_birth_date("03/08/05")
    assert order_and_year.value.suggestions == ("03.08.1905", "03.08.2005", "08.03.1905", "08.03.2005")
    assert all(parse_birth_date(value).strftime("%d.%m.%Y") == value for value in order_and_year.value.suggestions)
    with pytest.raises(DateParseError, match="Проверь день"):
        parse_birth_date("02/30/1992")


@pytest.mark.parametrize(("value", "expected"), [
    ("14.08.1992 в 08:45", (date(1992, 8, 14), time(8, 45))),
    ("14.08.1992 08 45", (date(1992, 8, 14), time(8, 45))),
    ("14 августа 1992 в восемь сорок пять утра", (date(1992, 8, 14), time(8, 45))),
    ("14 августа 1992 8.45, PM", (date(1992, 8, 14), time(20, 45))),
    ("1992-08-14T08:45:00", (date(1992, 8, 14), time(8, 45))),
    ("14th Aug 1992 at 8h45 PM", (date(1992, 8, 14), time(20, 45))),
    ("14.08.1992\nвремя неизвестно", (date(1992, 8, 14), None)),
])
def test_pasted_birth_date_and_clock_use_the_same_parsers(value, expected):
    """Проверяет раздельный разбор вставленной даты, времени и явного пропуска."""
    day, clock = split_birth_datetime(value)
    assert (parse_birth_date(day), parse_birth_time(clock)) == expected
    assert split_birth_datetime("14 08.92") == ("14 08.92", None)
    assert split_birth_datetime("10.07.05, без четверти девять") == ("10.07.05", "без четверти девять")


def test_pasted_birth_offsets_preserve_the_clock_and_do_not_turn_ranges_into_times():
    """Отличает смещение в метке времени от интервала и сохраняет его при объединении полей."""
    day, clock, city = split_birth_details("2024-11-03T01:30:00.123-05:00, Нью-Йорк")
    assert (day, city) == ("2024-11-03", "Нью-Йорк")
    assert parse_birth_time_with_offset(clock) == (time(1, 30), -18000)
    assert parse_birth_time_with_offset("08:45, GMT+7") == (time(8, 45), 25200)
    assert parse_birth_time_with_offset("08:45 UTC−04:30") == (time(8, 45), -16200)
    assert parse_birth_time_with_offset("08:45+00:19:32") == (time(8, 45), 1172)
    assert parse_birth_time_with_offset("08:45Z") == (time(8, 45), 0)
    with pytest.raises(TimeParseError, match="интервал времени"):
        parse_birth_time_with_offset("08:30-09:00")
    with pytest.raises(TimeParseError, match="смещение неизвестно"):
        parse_birth_time_with_offset("08:45-0000")
    with pytest.raises(TimeParseError, match="Проверь смещение UTC"):
        parse_birth_time_with_offset("08:45+05:90")
    combined = "2024-10-27T02:30+01:00"
    expected = ("2024-10-27", "02:30+01:00", "Амстердам")
    assert split_birth_form_fields(combined, "02:30", "Амстердам") == expected
    assert split_birth_details(f"Дата рождения: {combined}\nВремя рождения: 02:30\nГород: Амстердам") == expected
    with pytest.raises(TimeParseError, match="разные значения"):
        split_birth_form_fields(combined, "02:30+02:00", "Амстердам")


def test_pasted_birth_details_keep_commas_in_places_and_time_qualifiers():
    """Отделяет город от времени и оставляет уточнения часов в нужном поле."""
    day, clock, city = split_birth_details("10, 7, 1992, 08,45, с. Старая Ладога, Ленинградская обл.")
    assert parse_birth_date(day) == date(1992, 7, 10) and parse_birth_time(clock) == time(8, 45)
    assert city == "с. Старая Ладога, Ленинградская обл."
    assert split_birth_details("１４.０８.１９９２\nне знаю\nМосква") == ("14.08.1992", "не знаю", "Москва")
    assert split_birth_details("14.08.1992, днём, Искитим") == ("14.08.1992", "днём", "Искитим")
    assert split_birth_details("14.08.1992, Искитим") == ("14.08.1992", None, "Искитим")
    assert split_birth_details("14.08.1992, днём")[2] is None
    assert split_birth_details("14.08.1992, 08:45, утром")[2] is None
    assert split_birth_details("31.02.1992, 08 45, Москва")[2] is None
    day, clock, city = split_birth_details("14.08.1992, 08:45, GMT+07:00, Москва")
    assert parse_birth_date(day) == date(1992, 8, 14) and city == "Москва"
    with pytest.raises(TimeParseError, match="местное время рождения"):
        parse_birth_time(clock)
    for value in (
        "Город рождения: Новосибирск\r\nДата рождения: 14.08.1992\r\nМестное время: 08:45",
        "DOB: 14.08.1992 | Birthplace: Новосибирск | Birth time: 08:45",
        "14.08.1992 · 08:45 · Новосибирск",
        "Рождение: 14.08.1992 · 08:45 · Город: Новосибирск · Время: 8h45",
    ):
        day, clock, city = split_birth_details(value)
        assert parse_birth_date(day) == date(1992, 8, 14) and parse_birth_time(clock) == time(8, 45)
        assert city == "Новосибирск"
    with pytest.raises(DateParseError, match="два разных времени"):
        split_birth_details("Рождение: 14.08.1992 · 08:45 | Время: 09:15 | Город: Новосибирск")
    with pytest.raises(DateParseError, match="два значения"):
        split_birth_details("Город: Москва\nД. р.: 14.08.1992\nГород рождения: Новосибирск")


def test_sample_index_refreshes_after_replacing_manifest(tmp_path, monkeypatch):
    """Витрина берёт новые номера страниц после обновления комплекта."""
    monkeypatch.setattr("app.services.reports.samples.SAMPLES_DIRECTORY", tmp_path)
    (tmp_path / "finance_report.pdf").write_bytes(b"%PDF-1.4")
    index = tmp_path / "reading.json"
    payload = {"finance_report": {"chapters": [{"heading": "Личный месяц", "page": 4}], "page_count": 9}}
    index.write_text(json.dumps(payload), encoding="utf-8")
    assert report_sample_reading("finance_report")["chapters"][0]["page"] == 4
    assert report_sample_pages("finance_report") == 9
    assert report_sample_pages("child_report") is None
    first = index.stat()
    payload["finance_report"]["chapters"][0]["page"] = 8
    payload["finance_report"]["page_count"] = 13
    index.write_text(json.dumps(payload), encoding="utf-8")
    os.utime(index, ns=(first.st_atime_ns, first.st_mtime_ns + 1_000_000_000))
    assert report_sample_reading("finance_report")["chapters"][0]["page"] == 8
    assert report_sample_pages("finance_report") == 13
    payload["finance_report"]["page_count"] = True
    updated = index.stat()
    index.write_text(json.dumps(payload), encoding="utf-8")
    os.utime(index, ns=(updated.st_atime_ns, updated.st_mtime_ns + 1_000_000_000))
    assert report_sample_pages("finance_report") is None


def test_miniapp_telegram_signature():
    """Отсекает просроченные, изменённые и неоднозначные данные Telegram."""
    raw = signed_init_data()
    assert verify_init_data(raw, TOKEN)["id"] == 12345
    for bad in (signed_init_data(age=3601), raw.replace("12345", "12346"), raw + "&auth_date=1"):
        with pytest.raises(ValueError):
            verify_init_data(bad, TOKEN)


async def test_miniapp_account_is_private(session, seeded_bot, monkeypatch):
    """Проверяет авторизацию и привязку анкеты к пользователю Mini App."""
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "astro_fixture_bot"
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    await session.commit()
    app = create_app()

    async def test_session():
        """Передаёт запросам транзакцию из теста."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        menu = (await client.get(path + "/catalog")).json()
        assert any(p["edition"] and p["code"] == "finance_report" for p in menu["products"])
        samples = {p["code"]: p["sample_pdf"] for p in menu["products"]}
        assert len(samples) == 6 and samples["finance_report"] == "/report-assets/samples/finance_report.pdf"
        assert all(product["sample_reading"] for product in menu["products"])
        for product in menu["products"]:
            expected = f"https://t.me/astro_fixture_bot?start=try_{product['id']}" if product["has_trial"] else None
            assert product["trial_url"] == expected
        preview = (await client.get("/report-assets/samples/reading.json")).raise_for_status().json()
        finance_codes = set(FINANCE_SAMPLE_CODES.values())
        # Образцы карьерного разбора доступны для просмотра отдельно от витрины.
        career_codes = {CAREER_PRODUCT, DATE_ONLY_SAMPLES[CAREER_PRODUCT]}
        full_codes = set(samples) | {PAIR_SAMPLE, CAREER_PRODUCT} | finance_codes | set(CHILD_SAMPLE_CODES.values())
        assert set(preview) == full_codes | set(DATE_ONLY_SAMPLES.values())
        for code, sample in preview.items():
            worksheet = await client.get(f"/report-assets/samples/worksheets/{code}.pdf")
            if code in {"free_mini_report", "free_mini_report_date_only"}:
                assert worksheet.status_code == 404 and "worksheet_sha256" not in sample
                continue
            worksheet.raise_for_status()
            assert worksheet.headers["content-type"] == "application/pdf"
            assert hashlib.sha256(worksheet.content).hexdigest() == sample["worksheet_sha256"]
        for code in career_codes:
            assert any(item["heading"] == CAREER_WORKSHEET_TITLE for item in preview[code]["chapters"])
        aspect_codes = finance_codes | {"relationship_report", "relationship_pair_report", "solar_year_report",
                                        "vip_all_reports"}
        seen = {code: chapter for code, example in preview.items() for chapter in example["chapters"]
                if chapter["heading"] == "Практики по аспектам"}
        assert seen.keys() == aspect_codes
        assert all(1 <= len(chapter["entries"]) <= 3 for chapter in seen.values())
        assert all(len(entry["bullets"]) == 2 for chapter in seen.values() for entry in chapter["entries"])
        vip_goal = next(chapter for chapter in preview["vip_all_reports"]["chapters"] if chapter["heading"] == "План одной цели")
        assert [entry["heading"] for entry in vip_goal["entries"]] == [
            "Шаг к годовой цели", "Время и бюджет", "Договорённость", "Дата и признак результата",
        ]
        assert preview["free_mini_report"]["chapters"][-1]["heading"].startswith("Число дня рождения · 14")
        assert all(1 <= chapter["page"] <= item["page_count"] for item in preview.values() for chapter in item["chapters"])
        assert any(chapter["heading"] == "Рабочий лист проверки" for chapter in preview["finance_report"]["chapters"])
        for code in ("solar_year_report", "vip_all_reports"):
            chapters = {chapter["heading"]: chapter for chapter in preview[code]["chapters"]}
            roadmap = chapters["Годовой план действий"]
            assert len(roadmap["entries"]) == 12 and roadmap["entries"][0]["heading"] == "Выбрать приоритет"
            assert roadmap["entries"][-1]["heading"] == "Подготовить следующий цикл"
            first = chapters["Планер соляра · первое полугодие"]
            second = chapters["Планер соляра · второе полугодие"]
            assert first["page"] < second["page"]
            assert len(first["entries"]) == len(second["entries"]) == 6
            assert second["entries"][-1]["heading"].startswith("Период 12 · ")
        for code in full_codes - {"free_mini_report"}:
            chapters = {chapter["heading"]: chapter for chapter in preview[code]["chapters"]}
            plan = chapters["План на четыре недели"]
            guide = chapters["12 домов карты"]
            assert plan["page"] < guide["page"]
            assert len(plan["entries"]) == 4 and all(entry["paragraphs"] for entry in plan["entries"])
            assert len(guide["entries"]) == 12 and guide["entries"][0]["heading"] == "1 · Первый шаг"
            assert any("Проба по карте" in paragraph for paragraph in guide["paragraphs"])
        for code in ("relationship_report", DATE_ONLY_SAMPLES["relationship_report"]):
            personal = {chapter["heading"]: chapter for chapter in preview[code]["chapters"]}
            request, review = personal["Одна ясная просьба"], personal["Как сработала просьба"]
            assert review["page"] == request["page"] + 1
            assert [row["heading"] for row in request["entries"]] == ["Факт", "Реакция", "Просьба", "Отклик"]
            assert [row["heading"] for row in review["entries"]][:3] == [
                "Что получилось", "Что повторю или уточню", "Когда вернусь к записи",
            ]
            assert request["paragraphs"][-1].partition(" · ")[2] == review["paragraphs"][-1].partition(" · ")[2]
        for code in (PAIR_SAMPLE, DATE_ONLY_SAMPLES[PAIR_SAMPLE]):
            headings = [chapter["heading"] for chapter in preview[code]["chapters"]]
            year_index = headings.index("Личные месяцы для двоих")
            assert headings.index("Сверка договорённости") < year_index
            assert headings[year_index + 1:year_index + 5] == [
                "Вопросы для двоих · месяцы 4-6", "Вопросы для двоих · месяцы 7-9",
                "Вопросы для двоих · месяцы 10-12", "Пример сверки за три месяца",
            ]
        for code, item in preview.items():
            examples = [chapter for chapter in item["chapters"] if chapter["heading"] == "Пример сверки за три месяца"]
            if code in {"free_mini_report", DATE_ONLY_SAMPLES["free_mini_report"]}:
                assert not examples
                continue
            example, = examples
            year = next(chapter for chapter in item["chapters"] if chapter["heading"] in (
                "Личные месяцы на год", "Личные месяцы для двоих",
            ))
            assert example["page"] > year["page"]
            assert [entry["heading"] for entry in example["entries"]] == [
                "Месяц 1", "Месяц 2", "Месяц 3", "Вывод", "Следующий шаг",
            ]
        assert any(chapter["heading"] == "Сверка поддержки" for chapter in preview["child_report"]["chapters"])
        assert preview["finance_report"]["chapters"][1]["heading"] == "Финансовый календарь на 30 дней"
        assert preview["relationship_pair_report"]["chapters"][0]["heading"] == "Десять минут для разговора"
        for code in (PAIR_SAMPLE, DATE_ONLY_SAMPLES[PAIR_SAMPLE]):
            chapters = {item["heading"]: item for item in preview[code]["chapters"]}
            conversation, worked = chapters["Десять минут для разговора"], chapters["Пример разговора и сверки"]
            assert worked["page"] == conversation["page"] + 1
            assert len(worked["entries"]) == 4 and worked["paragraphs"][0]
        pair_chapters = {chapter["heading"]: chapter for chapter in preview["relationship_pair_report"]["chapters"]}
        assert len(pair_chapters["Два взгляда на одну ситуацию"]["entries"]) == 3
        pair_exercises = pair_chapters["Совместные упражнения"]
        assert len(pair_exercises["entries"]) == 3
        assert all(any(line.startswith("Через неделю") for line in item["paragraphs"])
                   for item in pair_exercises["entries"])
        pair_numbers = pair_chapters["Числа для двоих"]
        pair_birthday_practice = pair_chapters["Как попробовать два подхода"]
        assert [entry["heading"].split(" · ")[1] for entry in pair_numbers["entries"][:2]] == ["14", "23"]
        assert sum(entry.get("page", 0) > pair_numbers["page"] for entry in pair_numbers["entries"]) == 2
        assert pair_birthday_practice["heading"] == "Как попробовать два подхода" and len(pair_birthday_practice["bullets"]) == 3
        for code in ("finance_report", "relationship_report", "child_report", "solar_year_report", "vip_all_reports", *career_codes):
            chapters = {chapter["heading"]: chapter for chapter in preview[code]["chapters"]}
            cycle = chapters["Числа рождения и личный месяц"]
            year = chapters["Личные месяцы на год"]
            assert any("12 месяцев" in paragraph for paragraph in cycle["paragraphs"])
            assert len(year["entries"]) == 12
            assert all(entry["paragraphs"] for entry in year["entries"])
            worksheets = [chapters[f"Личные пробы · месяцы {start}-{start + 2}"] for start in (1, 4, 7, 10)]
            assert [sheet["page"] for sheet in worksheets] == list(range(year["page"] + 1, year["page"] + 5))
            exercises = [entry for sheet in worksheets for entry in sheet["entries"]]
            for month, exercise in zip(year["entries"], exercises, strict=True):
                assert month["heading"].endswith(exercise["heading"])
                assert any(line.endswith("?") for line in exercise["paragraphs"])
        assert {code for code, item in preview.items() for chapter in item["chapters"]
                if chapter["heading"] == "Личный год и девятилетний цикл"} == {
            "relationship_report", "solar_year_report", "vip_all_reports", DATE_ONLY_SAMPLES["relationship_report"],
        } | finance_codes | {DATE_ONLY_SAMPLES[code] for code in finance_codes} | career_codes
        for product in menu["products"]:
            code = product["code"]
            if code == "child_report" and settings.astro_ephemeris_enabled:
                choices = product["child_samples"]
                assert [item["focus"] for item in choices] == ["start", "transition", "rest"]
                for item in choices:
                    focus = item["focus"]
                    assert item["trial_url"] == f"https://t.me/astro_fixture_bot?start=try_{product['id']}_{focus}"
                    for sample_code in (CHILD_SAMPLE_CODES[focus], DATE_ONLY_SAMPLES[CHILD_SAMPLE_CODES[focus]]):
                        variant = item["exact"] if sample_code == CHILD_SAMPLE_CODES[focus] else item["date_only"]
                        assert variant["code"] == sample_code and variant["reading"]
                        pdf = (await client.get(variant["pdf"])).raise_for_status()
                        assert hashlib.sha256(pdf.content).hexdigest() == preview[sample_code]["pdf_sha256"]
                        assert any(chapter["heading"] == "Как сравнить четыре эпизода"
                                   for chapter in preview[sample_code]["chapters"])
                assert [item["id"] for item in product["child_examples"]] == [3, 6, 12, 18]
                assert all([row["focus"] for row in group["situations"]] == ["start", "transition", "rest"]
                           for group in product["child_examples"])
                assert product["child_example_trial_urls"]["rest"] == (
                    f"https://t.me/astro_fixture_bot?start=try_{product['id']}_rest"
                )
            else:
                assert product["child_examples"] == [] and product["child_example_trial_urls"] == {}
            if code == "finance_report" and settings.astro_ephemeris_enabled:
                tasks = product["finance_samples"]
                assert [item["focus"] for item in tasks] == ["spending", "income", "work"]
                for task, metric in zip(tasks, ("Обычные расходы", "Явный интерес", "Число уточнений"), strict=True):
                    assert task["trial_url"] == f"https://t.me/astro_fixture_bot?start=try_{product['id']}_{task['focus']}"
                    exact = FINANCE_SAMPLE_CODES[task["focus"]]
                    for kind, sample_code in (
                        ("exact", exact), ("date_only", DATE_ONLY_SAMPLES[exact]),
                    ):
                        sample = task[kind]
                        assert sample["code"] == sample_code and sample["reading"]
                        assert sample["pages"] == preview[sample_code]["page_count"]
                        chapters = {chapter["heading"]: chapter for chapter in preview[sample_code]["chapters"]}
                        sample_chapter = chapters["Рабочий лист проверки"]
                        assert sample_chapter["page"] < chapters["План на четыре недели"]["page"]
                        assert sample_chapter["paragraphs"][0] == task["label"]
                        assert metric in {entry["heading"] for entry in sample_chapter["entries"]}
                        samples[sample_code] = sample["pdf"]
            else:
                assert product["finance_samples"] == []
            if settings.astro_ephemeris_enabled and code in DATE_ONLY_SAMPLES:
                variant = DATE_ONLY_SAMPLES[code]
                assert product["date_only_sample"] == {
                    "code": variant, "pdf": f"/report-assets/samples/{variant}.pdf",
                    "pages": preview[variant]["page_count"], "reading": True,
                }
            else:
                assert product["date_only_sample"] is None
        for variant in DATE_ONLY_SAMPLES.values():
            headings = {chapter["heading"] for chapter in preview[variant]["chapters"]}
            assert not {"12 домов карты", "Практики по аспектам", "Финансовый календарь на 30 дней"} & headings
        assert preview[DATE_ONLY_SAMPLES["finance_report"]]["chapters"][0]["heading"] == "Знаки по дате рождения"
        assert len(menu["covers"]) == 20 and menu["covers"]["lunar"] == "Фазы Луны"
        assert menu["covers"]["jupiter"] == "Юпитер и спутники"
        assert menu["covers"]["pleiades"] == "Плеяды"
        assert menu["covers"]["cassiopeia"] == "Кассопея"
        assert menu["covers"]["neptune"] == "Нептун"
        assert menu["covers"]["orion"] == "Пояс Ориона"
        cover = await client.get("/report-assets/covers/lunar.webp")
        assert cover.status_code == 200 and cover.headers["content-type"] == "image/webp"
        samples[PAIR_SAMPLE] = "/report-assets/samples/relationship_pair_report.pdf"
        samples.update({code: f"/report-assets/samples/{code}.pdf" for code in finance_codes | {CAREER_PRODUCT}})
        samples.update({variant: f"/report-assets/samples/{variant}.pdf" for variant in DATE_ONLY_SAMPLES.values()})
        for code, address in samples.items():
            sample = await client.get(address)
            assert sample.status_code == 200
            assert sample.headers["content-type"] == "application/pdf" and sample.content.startswith(b"%PDF")
            assert hashlib.sha256(sample.content).hexdigest() == preview[code]["pdf_sha256"]
        assert (await client.get("/report-assets/samples/unknown.pdf")).status_code == 404
        assert (await client.get(path + "/account")).status_code == 401
        headers = {"X-Telegram-Init-Data": signed_init_data()}
        profile = {"name": "Анна", "birth_date": "\ufeff10.07.92\u200e", "birth_time": "Birth time: 11h45 PM", "birth_city": "Искитим"}
        slash_date = await client.post(path + "/profile", headers=headers, json={**profile, "birth_date": "07/10/1992"})
        assert slash_date.status_code == 422 and slash_date.json()["birth_field"] == "birth_date"
        assert slash_date.json()["birth_suggestions"] == ["07.10.1992", "10.07.1992"]
        combined = await client.post(path + "/profile", headers=headers, json={
            **profile, "birth_date": "07/10/1992 11 45 PM", "birth_time": "",
        })
        assert combined.status_code == 422 and combined.json()["birth_field"] == "birth_date"
        assert combined.json()["birth_values"] == {"birth_date": "07/10/1992", "birth_time": "11 45 pm"}
        assert combined.json()["birth_suggestions"] == slash_date.json()["birth_suggestions"]
        conflicting = await client.post(path + "/profile", headers=headers, json={
            **profile, "birth_date": "10.07.1992 08 45",
        })
        assert conflicting.status_code == 422 and conflicting.json()["birth_field"] == "birth_time"
        assert "разные значения" in conflicting.json()["detail"] and "birth_values" not in conflicting.json()
        explicit_offset = await client.post(path + "/profile", headers=headers, json={
            **profile, "birth_date": "1992-07-10T08:45:00+07:00", "birth_time": "",
        })
        assert explicit_offset.status_code == 422 and explicit_offset.json()["birth_field"] == "birth_time"
        assert "Часовой пояс определяется" in explicit_offset.json()["detail"]
        assert (await client.post(path + "/profile", headers=headers, json={**profile, "birth_time": ""})).status_code == 422
        assert (await client.get(path + "/account", headers=headers)).json()["profiles"] == []
        ambiguous_date = await client.post(path + "/profile", headers=headers, json={**profile, "birth_date": "10.07.05"})
        assert ambiguous_date.status_code == 422 and ambiguous_date.json()["birth_field"] == "birth_date"
        assert "1905 или 2005" in ambiguous_date.json()["detail"]
        assert ambiguous_date.json()["birth_suggestions"] == ["10.07.1905", "10.07.2005"]
        ambiguous_time = await client.post(path + "/profile", headers=headers, json={**profile, "birth_time": "8:45 ночи"})
        assert ambiguous_time.status_code == 422 and ambiguous_time.json()["birth_field"] == "birth_time"
        assert ambiguous_time.json()["birth_suggestions"] == ["08:45", "20:45"]
        twelve = await client.post(path + "/profile", headers=headers, json={**profile, "birth_time": "12:15 утра"})
        assert twelve.status_code == 422 and twelve.json()["birth_suggestions"] == ["00:15", "12:15"]
        interval = await client.post(path + "/profile", headers=headers, json={**profile, "birth_time": "8–9 утра"})
        assert interval.status_code == 422 and interval.json()["birth_field"] == "birth_time"
        assert "интервал времени" in interval.json()["detail"] and not interval.json()["birth_suggestions"]
        create = await client.post(path + "/profile", headers=headers, json={
            **profile, **combined.json()["birth_values"], "birth_date": combined.json()["birth_suggestions"][1],
        })
        assert create.status_code == 200 and create.json()["profile"]["birth_time"] == "23:45"
        owner = await client.get(path + "/account", headers={"X-Telegram-Init-Data": signed_init_data()})
        other = await client.get(path + "/account", headers={"X-Telegram-Init-Data": signed_init_data(67890)})
        assert owner.json()["brand"] == seeded_bot.brand_name
        assert owner.json()["profile"]["birth_date"] == "1992-07-10"
        assert [profile["name"] for profile in owner.json()["profiles"]] == ["Анна"]
        cycle = owner.json()["profiles"][0]["personal_month"]
        assert 1 <= cycle["number"] <= 9 and cycle["action"] and cycle["question"]
        assert other.json()["profile"] is None
        assert other.json()["profiles"] == []
        endpoint = f"{path}/numerology/{owner.json()['profiles'][0]['id']}"
        assert (await client.get(endpoint)).status_code == 401
        assert (await client.get(endpoint, headers={"X-Telegram-Init-Data": signed_init_data(67890)})).status_code == 404
        plan = await client.get(endpoint, headers=headers)
        assert plan.status_code == 200 and plan.headers["cache-control"] == "private, no-store"
        months = plan.json()["months"]
        assert len(months) == 12 and len({month["period"] for month in months}) == 12
        assert months[0] == cycle and all(month["year_formula"] and month["formula"] for month in months)
        calendar = await client.get(endpoint + "/calendar.ics", headers=headers)
        assert calendar.is_success and calendar.headers["cache-control"] == "private, no-store"
        assert calendar.headers["content-disposition"].endswith('"astro-ai-personal-months.ics"')
        assert (await client.get(endpoint + "/calendar.ics")).status_code == 401
        assert (await client.get(endpoint + "/calendar.ics", headers={"X-Telegram-Init-Data": signed_init_data(67890)})).status_code == 404
        lines = calendar.text.replace("\r\n ", "").splitlines()
        dates = [line.split(":", 1)[1] for line in lines if line.startswith("DTSTART;VALUE=DATE:")]
        periods = [tuple(map(int, month["period"].split("-"))) for month in months]
        assert dates == [f"{year:04d}{month:02d}{monthrange(year, month)[1]:02d}" for year, month in periods]
        assert all(month["question"] in calendar.text.replace("\r\n ", "").replace(r"\,", ",") for month in months)
        assert all(value not in calendar.text for value in ("Анна", "Искитим", "1992-07-10"))
        profile_id = owner.json()["profiles"][0]["id"]
        assert [line for line in lines if line.startswith("URL:")] == [
            f"URL:https://t.me/astro_fixture_bot?start=month_{profile_id}_{year:04d}{month:02d}"
            for year, month in periods
        ]
        downloaded_again = (await client.get(endpoint + "/calendar.ics", headers=headers)).raise_for_status().text
        assert [line for line in downloaded_again.replace("\r\n ", "").splitlines() if line.startswith("UID:")] == [
            line for line in lines if line.startswith("UID:")
        ]
        params = {"period": cycle["period"]}
        single = (await client.get(endpoint + "/calendar.ics", headers=headers, params=params)).raise_for_status()
        assert single.text.count("BEGIN:VEVENT") == 1
        assert f"DTSTART;VALUE=DATE:{dates[0]}" in single.text
        assert next(line for line in lines if line.startswith("UID:")) in single.text.replace("\r\n ", "")
        assert f'astro-ai-month-review-{cycle["period"]}.ics' in single.headers["content-disposition"]
        first_day = date.fromisoformat(cycle["period"] + "-01")
        previous = (first_day - timedelta(days=1)).isoformat()[:7]
        previous_plan = (await client.get(endpoint, headers=headers, params={"period": previous})).raise_for_status().json()
        assert previous_plan["months"][0]["period"] == previous and previous_plan["months"][1:] == months
        assert (await client.get(endpoint, headers=headers, params={"period": "1992-05"})).status_code == 422
        assert (await client.get(endpoint, headers=headers, params={"period": "9999-12"})).status_code == 422
        state = SimpleNamespace(clear=AsyncMock(), get_state=AsyncMock(return_value=None))
        for user_id in (12345, 67890):
            locator = f"month_{profile_id}_{previous.replace('-', '')}"
            message = SimpleNamespace(text=f"/start {locator}", chat=SimpleNamespace(type="private"),
                                      from_user=SimpleNamespace(id=user_id), answer=AsyncMock())
            await start(message, state, seeded_bot.id, session)
            reply = message.answer.await_args
            if user_id == 12345:
                button = next(button for row in reply.kwargs["reply_markup"].inline_keyboard for button in row if button.web_app)
                assert button.web_app.url == f"https://miniapp.example{path}?view=month-plan&profile={profile_id}&month={previous}"
                assert previous_plan["months"][0]["question"] in reply.args[0]
            else:
                assert "reply_markup" not in reply.kwargs
        state.clear.assert_not_awaited()
        daily = endpoint + "?view=days"
        assert (await client.get(daily)).status_code == 401
        assert (await client.get(daily, headers={"X-Telegram-Init-Data": signed_init_data(67890)})).status_code == 404
        recent = (await client.get(daily, headers=headers)).raise_for_status()
        assert recent.headers["cache-control"] == "private, no-store"
        days = recent.json()["days"]
        assert len(days) == 7 and all(day["action"] and day["formula"] for day in days)
        assert days[0]["day"][:7] == cycle["period"] and days[0]["month_formula"] == cycle["formula"]


async def test_daily_practice_notes_keep_private_dates_and_the_original_prompt(session, seeded_bot, monkeypatch):
    """Проверяет отдельные дни, конфликт изменений, архив и сохранение исходной практики."""
    instant = datetime(2026, 12, 31, 18, tzinfo=UTC)
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(miniapp_routes, "recent_day_practices", partial(recent_day_practices, now=instant))
    monkeypatch.setattr(
        miniapp_routes, "save_daily_practice_note", partial(daily_practice_journal.save_daily_practice_note, now=instant),
    )
    monkeypatch.setattr(
        miniapp_routes, "daily_practice_week", partial(daily_practice_journal.daily_practice_week, now=instant),
    )
    monkeypatch.setattr(miniapp_routes, "personal_month_daily_notes", partial(miniapp_routes.personal_month_daily_notes, now=instant))
    monkeypatch.setattr(miniapp_routes, "recent_daily_note_months", partial(miniapp_routes.recent_daily_note_months, now=instant))
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    buyer = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ольга"))
    profile = await flow.create_birth_profile(
        seeded_bot.id, buyer.id, BirthProfileInput("Анна", "10.07.1992", "не знаю", "Новосибирск"),
    )
    session.add(MonthNote(birth_profile_id=profile.id, period="2026-12", text="Старый дневник", revision="f" * 32))
    await session.commit()
    app = create_app()

    async def test_session():
        """Подключает изолированную SQLite-сессию к маршрутам дневника."""
        yield session

    app.dependency_overrides[get_session] = test_session
    base = f"/miniapp/{seeded_bot.id}"
    root = f"{base}/daily-notes/{profile.id}"
    week = root + "/week"
    by_month = root + "/month"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    current = root + "/2027-01-01"
    previous = root + "/2026-12-31"
    form = {"text": "Сравнил время до и после.", "revision": None}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.get(root)).status_code == 401
        assert (await client.get(root, headers=other)).status_code == 404
        assert (await client.get(week)).status_code == 401
        assert (await client.get(week, headers=other)).status_code == 404
        assert (await client.get(by_month, params={"period": "2027-01"})).status_code == 401
        assert (await client.get(by_month, params={"period": "2027-01"}, headers=other)).status_code == 404
        for invalid in ("2027-02", "1992-06", "2026-13"):
            assert (await client.get(by_month, headers=headers, params={"period": invalid})).status_code == 422
        for invalid in ("2026-02-29", "2027-01-02", "1992-07-09"):
            assert (await client.get(week, headers=headers, params={"on": invalid})).status_code == 422
        assert (await client.put(current, headers=other, json=form)).status_code == 404
        assert (await client.get(root + "/export.txt", headers=other)).status_code == 404
        assert (await client.put(root + "/2027-01-02", headers=headers, json=form)).status_code == 422
        assert (await client.put(root + "/2026-11-30", headers=headers, json=form)).status_code == 422
        assert (await client.put(root + "/2026-02-29", headers=headers, json=form)).status_code == 422
        assert (await client.put(current, headers=headers, json={**form, "text": "\x00"})).status_code == 422
        saved = (await client.put(current, headers=headers, json=form)).raise_for_status().json()["day"]
        assert saved["day"] == "2027-01-01" and saved["entry"]["text"] == form["text"]
        assert (await client.put(current, headers=headers, json=form)).raise_for_status().json()["day"] == saved
        assert (await client.put(current, headers=headers, json={**form, "text": "Конфликт"})).status_code == 409
        updated = (await client.put(current, headers=headers, json={
            "text": "Новая запись за день.", "revision": saved["entry"]["revision"],
        })).raise_for_status().json()["day"]
        assert updated["question"] == saved["question"] and updated["entry"]["revision"] != saved["entry"]["revision"]
        separate = (await client.put(previous, headers=headers, json={
            **form, "text": "Отдельная запись за декабрь.",
        })).raise_for_status().json()["day"]
        recent = (await client.get(f"{base}/numerology/{profile.id}?view=days", headers=headers)).raise_for_status().json()
        assert recent["days"][:2] == [updated, separate]
        summary = (await client.get(week, headers=headers)).raise_for_status()
        assert summary.headers["cache-control"] == "private, no-store"
        assert summary.json() == {
            "on": "2027-01-01", "today": "2027-01-01", "earliest": "1992-07-10",
            "start": "2026-12-28", "end": "2027-01-03",
            "previous": "2026-12-21", "next": None, "previous_with_notes": None, "next_with_notes": None,
            "available_days": 5, "review_month": "2027-01", "question": daily_practice_journal.WEEK_REVIEW_QUESTION,
            "days": [separate, updated],
        }
        for period, note in (("2026-12", separate), ("2027-01", updated)):
            monthly = (await client.get(by_month, params={"period": period}, headers=headers)).raise_for_status()
            assert monthly.headers["cache-control"] == "private, no-store"
            label = "31 декабря 2026 г." if period == "2026-12" else "1 января 2027 г."
            assert monthly.json()["period"] == period
            assert monthly.json()["days"] == [{**note, "month_excerpt": f"{label}\n{note['entry']['text']}"}]
            assert "Какое наблюдение стоит повторить" in monthly.json()["question"]
        journal_url = f"{base}/journal/{profile.id}"
        journal = (await client.get(journal_url, headers=headers)).raise_for_status().json()
        assert journal["daily_periods"] == ["2027-01", "2026-12"]
        assert [note["period"] for note in journal["entries"]] == ["2026-12"]
        earlier = (await client.get(week, params={"on": "2026-12-25"}, headers=headers)).raise_for_status().json()
        assert earlier["days"] == [] and earlier["next"] == "2026-12-28"
        original = (await client.get(week, params={"on": "1992-07-10"}, headers=headers)).raise_for_status().json()
        assert original["start"] == "1992-07-06" and original["previous"] is None
        archive = (await client.get(root, headers=headers)).raise_for_status()
        assert archive.headers["cache-control"] == "private, no-store"
        assert archive.json()["days"] == [updated, separate]
        assert (await client.get(root, params={"before": saved["day"]}, headers=headers)).json()["days"] == [separate]
        output = (await client.get(root + "/export.txt", headers=headers)).raise_for_status()
        assert "Отдельная запись за декабрь." in output.text and "Новая запись за день." in output.text
        assert saved["question"] in output.text and "Старый дневник" not in output.text
        removed = await client.put(previous, headers=headers, json={"revision": separate["entry"]["revision"], "text": ""})
        assert removed.raise_for_status().json()["day"] is None
        assert (await client.get(previous, headers=headers)).raise_for_status().json()["day"] is None
        assert (await client.get(week, headers=headers)).raise_for_status().json()["days"] == [updated]
        assert (await client.get(by_month, params={"period": "2026-12"}, headers=headers)).raise_for_status().json()["days"] == []
        assert (await client.get(journal_url, headers=headers)).raise_for_status().json()["daily_periods"] == ["2027-01"]
        assert await session.get(DailyPracticeNote, (profile.id, date(2026, 12, 31))) is None
        assert (await session.get(MonthNote, (profile.id, "2026-12"))).text == "Старый дневник"
        assert not (await session.scalars(select(Order.id))).all()

        archived_day = date(2026, 11, 25)
        practice = recent_day_practices(
            profile.birth_date, profile.timezone, now=datetime(2026, 11, 25, 12, tzinfo=UTC),
        )["days"][0]
        session.add(DailyPracticeNote(birth_profile_id=profile.id, day=archived_day,
                                      practice=practice, text="Дальняя архивная запись.", revision="d" * 32))
        await session.commit()
        current_week = (await client.get(week, headers=headers)).raise_for_status().json()
        assert current_week["previous_with_notes"] == "2026-11-25"
        distant_week = (await client.get(week, params={"on": "2026-11-25"}, headers=headers)).raise_for_status().json()
        assert distant_week["available_days"] == 7 and distant_week["next_with_notes"] == "2027-01-01"
        assert distant_week["review_month"] == "2026-11"


async def test_miniapp_journal_keeps_private_months_and_detects_stale_writes(session, seeded_bot):
    """Проверяет доступ, повтор записи, конфликты, архив и удаление через штатные маршруты."""
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    profile = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id, user_id=owner.id, name="Анна", birth_date=date(1992, 7, 10),
        birth_time=None, birth_city="Новосибирск", timezone="Asia/Novosibirsk",
    )
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    sibling = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id, user_id=owner.id, name="Вера", birth_date=date(1993, 8, 11),
        birth_time=None, birth_city="Новосибирск", timezone="Asia/Novosibirsk",
    )
    session.add(MonthNote(birth_profile_id=sibling.id, period="2025-01", text="Запись другой анкеты", revision="2" * 32))
    await session.commit()
    app = create_app()

    async def test_session():
        """Крепит изолированную сессию к подписанному сценарию."""
        yield session

    app.dependency_overrides[get_session] = test_session
    endpoint = f"/miniapp/{seeded_bot.id}"
    path = f"{endpoint}/journal/{profile.id}"
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        account = (await client.get(endpoint + "/account", headers=signed)).json()
        period = account["profiles"][0]["personal_month"]["period"]
        edit = f"{path}/{period}"
        export = f"{path}/export.txt"
        assert (await client.get(path)).status_code == 401
        assert (await client.get(path, headers=foreign)).status_code == 404
        assert (await client.get(export)).status_code == 401
        assert (await client.get(export, headers=foreign)).status_code == 404
        assert (await client.get(export, headers=signed)).status_code == 404
        assert (await client.put(edit, headers=foreign, json={"text": "Чужой ввод", "revision": None})).status_code == 404
        assert (await client.put(edit, headers=signed, json={"text": "а" * 1201, "revision": None})).status_code == 422
        assert (await client.put(f"{path}/9999-01", headers=signed, json={"text": "Будущее", "revision": None})).status_code == 422
        assert (await client.put(f"{path}/1992-06", headers=signed, json={"text": "До рождения", "revision": None})).status_code == 422

        payload = {"text": "  Попробовала новый порядок работы.\nСтало спокойнее.  ", "revision": None}
        response = await client.put(edit, headers=signed, json=payload)
        assert response.status_code == 200 and response.headers["cache-control"] == "private, no-store"
        entry = response.json()["entry"]
        assert entry["period"] == period and entry["text"] == payload["text"].strip()
        assert entry["practice"]["period"] == period
        assert entry["practice"]["action"] and entry["practice"]["question"]
        assert (await client.put(edit, headers=signed, json=payload)).json()["entry"] == entry
        stale = await client.put(edit, headers=signed, json={"text": "Другая версия", "revision": None})
        assert stale.status_code == 409
        updated = await client.put(edit, headers=signed, json={"text": "Заметила новый результат.", "revision": entry["revision"]})
        newer = updated.json()["entry"]
        assert newer["revision"] != entry["revision"]
        assert newer["practice"] == entry["practice"]
        profile.birth_date = date(1992, 8, 11)
        await session.commit()
        reopened = (await client.get(path, headers=signed, params={"period": period})).raise_for_status().json()
        assert reopened["selected_entry"]["practice"] == entry["practice"]
        file = (await client.get(export, headers=signed, params={"include_practice": True})).raise_for_status().text
        assert entry["practice"]["formula"] in file and entry["practice"]["question"] in file
        assert (await client.put(edit, headers=signed, json={"text": "", "revision": entry["revision"]})).status_code == 409

        for month in range(1, 13):
            session.add(MonthNote(
                birth_profile_id=profile.id, period=f"2025-{month:02d}", text=f"Старая запись {month}",
                revision="1" * 32,
            ))
        await session.commit()
        page = (await client.get(path, headers=signed)).json()
        assert page["entries"][0] == newer and len(page["entries"]) == 12
        remaining = (await client.get(path, headers=signed, params={"before": page["next_before"]})).json()
        assert [item["period"] for item in remaining["entries"]] == ["2025-01"]
        assert remaining["next_before"] is None
        selected = await client.get(path, headers=signed, params={"period": "2025-01"})
        assert selected.status_code == 200 and selected.headers["cache-control"] == "private, no-store"
        assert selected.json()["entries"] == page["entries"]
        assert selected.json()["next_before"] == page["next_before"]
        assert selected.json()["selected_entry"] == remaining["entries"][0]
        assert (await client.get(path, headers=foreign, params={"period": "2025-01"})).status_code == 404
        assert (await client.get(path, headers=signed, params={"period": "2024-13"})).status_code == 422

        empty = await client.get(path, headers=signed, params={"period": "2024-12"})
        assert empty.json()["selected_entry"] is None
        archived = await client.put(f"{path}/2024-12", headers=signed, json={"text": "Наблюдение из календаря", "revision": None})
        assert archived.status_code == 200
        reloaded = await client.get(path, headers=signed, params={"period": "2024-12"})
        assert reloaded.json()["selected_entry"] == archived.json()["entry"]
        assert len(reloaded.json()["entries"]) == 12
        downloaded = await client.get(export, headers=signed)
        assert downloaded.status_code == 200 and downloaded.headers["cache-control"] == "private, no-store"
        assert downloaded.headers["content-type"] == "text/plain; charset=utf-8"
        assert downloaded.headers["content-disposition"] == 'attachment; filename="astro-ai-month-journal.txt"'
        expected = ["Личный дневник Astro AI", "2024-12\nНаблюдение из календаря"]
        expected.extend(f"2025-{month:02d}\nСтарая запись {month}" for month in range(1, 13))
        expected.append(f"{period}\n{newer['text']}")
        assert downloaded.text == "\n\n".join(expected) + "\n"

        deleted = await client.put(edit, headers=signed, json={"text": "", "revision": newer["revision"]})
        assert deleted.status_code == 200 and deleted.json()["entry"] is None
        assert await session.get(MonthNote, (profile.id, period)) is None
        assert newer["text"] not in (await client.get(export, headers=signed)).text


async def test_miniapp_transits_use_owned_profile_and_respect_unknown_time(session, seeded_bot, monkeypatch):
    """Ограничивает персональные расчёты анкетами подписанного владельца."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://preview.example")
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "test_astro_bot"
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    profiles = BirthProfileRepository(session)
    exact = await profiles.create(
        bot_id=seeded_bot.id, user_id=owner.id, name="Анна", birth_date=date(1992, 7, 10),
        birth_time=time(8, 45), birth_city="Санкт-Петербург", timezone="Europe/Moscow",
    )
    date_only = await profiles.create(
        bot_id=seeded_bot.id, user_id=owner.id, name="Яна", birth_date=date(1993, 9, 15),
        birth_time=None, birth_city="Новосибирск", timezone="Asia/Novosibirsk",
    )
    ambiguous = await profiles.create(
        bot_id=seeded_bot.id, user_id=owner.id, name="Нина", birth_date=date(2020, 11, 1),
        birth_time=time(1, 30), birth_city="Нью-Йорк", timezone="America/New_York",
    )
    await session.commit()
    app = create_app()

    async def test_session():
        """Подставляет изолированную тестовую БД."""
        yield session

    app.dependency_overrides[get_session] = test_session
    endpoint = f"/miniapp/{seeded_bot.id}/transits"
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        path = f"{endpoint}/{exact.id}"
        assert (await client.get(path)).status_code == 401
        assert (await client.get(path, headers=foreign)).status_code == 404
        result = await client.get(path, headers=signed)
        assert result.status_code == 200 and result.headers["cache-control"] == "private, no-store"
        payload = result.json()
        timing = f"/miniapp/{seeded_bot.id}/birth-time-comparison"
        assert (await client.get(f"{timing}/{exact.id}")).status_code == 401
        assert (await client.get(f"{timing}/{exact.id}", headers=foreign)).status_code == 404
        exact_comparison = (await client.get(f"{timing}/{exact.id}", headers=signed)).raise_for_status()
        assert exact_comparison.headers["cache-control"] == "private, no-store"
        assert [sample["local_time"][11:16] for sample in exact_comparison.json()["samples"]] == ["08:30", "08:45", "09:00"]
        assert (await client.get(f"{timing}/{date_only.id}", headers=signed)).status_code == 422
        assert (await client.get(f"{timing}/{date_only.id}", headers=signed, params={
            "around": "12:00", "minutes": "30",
        })).raise_for_status().json()["samples"][1]["local_time"][11:16] == "12:00"
        await session.refresh(date_only)
        assert date_only.birth_time is None
        ambiguous_check = await client.get(f"{timing}/{ambiguous.id}", headers=signed, params={"around": "01:50"})
        assert ambiguous_check.status_code == 422
        assert [choice["seconds"] for choice in ambiguous_check.json()["birth_time_options"]] == [-14400, -18000]
        switched = (await client.get(f"{timing}/{ambiguous.id}", headers=signed, params={
            "around": "01:50", "utc_offset_seconds": -14400,
        })).raise_for_status().json()
        assert [sample["local_time"][11:] for sample in switched["samples"]] == [
            "01:35-04:00", "01:50-04:00", "01:05-05:00",
        ]
        assert (await client.get(f"{timing}/{exact.id}", headers=signed, params={"minutes": "45"})).status_code == 422
        numerology_path = f"/miniapp/{seeded_bot.id}/numerology"
        overview_path = f"{numerology_path}/{exact.id}"
        overview_query = {"view": "overview", "period": "2024-02"}
        assert (await client.get(overview_path, params=overview_query)).status_code == 401
        assert (await client.get(overview_path, headers=foreign, params=overview_query)).status_code == 404
        assert (await client.get(overview_path, headers=signed, params={**overview_query, "period": "9999-12"})).status_code == 422
        overview = (await client.get(overview_path, headers=signed, params=overview_query)).raise_for_status()
        assert overview.headers["cache-control"] == "private, no-store"
        details = overview.json()
        assert details["month"]["period"] == "2024-02" and details["month"]["question"]
        assert details["review_on"] == "2024-02-29"
        transits = details["transits"]
        assert (transits["start_date"], transits["end_date"], transits["timezone"]) == (
            "2024-02-01", "2024-02-29", "Europe/Moscow",
        )
        dates = [event["local_time"][:10] for event in transits["events"]]
        assert dates == sorted(set(dates)) and 1 <= len(dates) <= 3
        assert all(day.startswith("2024-02") for day in dates)
        date_only_view = (await client.get(
            f"{numerology_path}/{date_only.id}", headers=signed, params={"view": "overview"},
        )).raise_for_status().json()
        assert date_only_view["transits"] == {"status": "date_only"} and date_only_view["month"]["action"]
        unavailable = (await client.get(
            f"{numerology_path}/{ambiguous.id}", headers=signed, params={"view": "overview"},
        )).raise_for_status().json()
        assert unavailable["transits"] == {"status": "unavailable"} and unavailable["review_on"]
        assert payload["timezone"] == "Europe/Moscow" and isinstance(payload["events"], list)
        assert "profile" not in payload and "birth_utc" not in payload
        current_sky = payload["current_sky"]
        assert current_sky["local_time"].endswith("+03:00")
        assert current_sky["threshold_degrees"] == 1 and current_sky["sky_query"]
        observation_path = f"{path}/observation"
        observation_query = {"at": current_sky["utc_minute"]}
        assert (await client.get(observation_path, params=observation_query)).status_code == 401
        assert (await client.get(observation_path, headers=foreign, params=observation_query)).status_code == 404
        reopened = (await client.get(observation_path, headers=signed, params=observation_query)).raise_for_status()
        assert reopened.headers["cache-control"] == "private, no-store"
        assert reopened.json() == current_sky
        for invalid_moment in ("2100-01-01T00:00Z", "2026-02-30T18:00Z", "1990-01-01T12:00Z", "2026-01-01"):
            assert (await client.get(
                observation_path, headers=signed, params={"at": invalid_moment},
            )).status_code == 422
        assert (await client.get(
            f"{endpoint}/{date_only.id}/observation", headers=signed, params=observation_query,
        )).status_code == 422
        assert (await client.get(path, headers=foreign, params={"period": "week4"})).status_code == 404
        assert (await client.get(path, headers=signed, params={"period": "far"})).status_code == 422
        local_offset = timedelta(hours=3)
        for offset, period in enumerate(("next", "week3", "week4"), start=1):
            before = (datetime.now(UTC) + local_offset).date()
            week = await client.get(path, headers=signed, params={"period": period})
            after = (datetime.now(UTC) + local_offset).date()
            assert week.status_code == 200 and week.headers["cache-control"] == "private, no-store"
            start_day = date.fromisoformat(week.json()["start_date"])
            end = date.fromisoformat(week.json()["end_date"])
            assert before + timedelta(weeks=offset) <= start_day <= after + timedelta(weeks=offset)
            assert end == start_day + timedelta(days=6)
            assert "current_sky" not in week.json()
            assert all(start_day <= date.fromisoformat(event["local_time"][:10]) <= end for event in week.json()["events"])

        single_week = (await client.get(path, headers=signed, params={"on": "2028-02-29"})).raise_for_status().json()
        assert single_week["calendar_ics"].count("BEGIN:VEVENT") == len(single_week["events"]) > 0
        one_week_link = next(line for line in single_week["calendar_ics"].replace("\r\n ", "").splitlines()
                             if line.startswith("URL:"))
        assert one_week_link == (
            f"URL:https://t.me/test_astro_bot?start=transit_{exact.id}_20280229_1_{single_week['events'][0]['key']}"
        )
        week_uids = {
            line for line in single_week["calendar_ics"].replace("\r\n ", "").splitlines() if line.startswith("UID:")
        }
        for mode, days, count in (("four_weeks", 7, 4), ("twelve_weeks", 28, 3)):
            params = {"period": mode, "on": "2028-02-29"}
            assert (await client.get(path, params=params)).status_code == 401
            assert (await client.get(path, headers=foreign, params=params)).status_code == 404
            overview = await client.get(path, headers=signed, params=params)
            assert overview.status_code == 200 and overview.headers["cache-control"] == "private, no-store"
            data = overview.json()
            assert len(data["periods"]) == count
            assert data["start_date"] == data["periods"][0]["start_date"] == "2028-02-29"
            assert data["end_date"] == data["periods"][-1]["end_date"]
            assert date.fromisoformat(data["end_date"]) - date.fromisoformat(data["start_date"]) == timedelta(days=days * count - 1)
            calendar = data["calendar_ics"]
            lines = calendar.replace("\r\n ", "").splitlines()
            events = [event for group in data["periods"] for event in group["events"]]
            assert [line for line in lines if line.startswith("DTSTART")] == [
                datetime.fromisoformat(event["local_time"]).astimezone(UTC).strftime("DTSTART:%Y%m%dT%H%M%SZ")
                for event in events
            ]
            assert lines.count("BEGIN:VEVENT") == lines.count("CLASS:PRIVATE") == len(events)
            weeks = 4 if mode == "four_weeks" else 12
            links = [line.removeprefix("URL:") for line in lines if line.startswith("URL:")]
            assert links == [
                f"https://t.me/test_astro_bot?start=transit_{exact.id}_20280229_{weeks}_{event['key']}" for event in events
            ]
            state = SimpleNamespace(clear=AsyncMock())
            for user_id, chat_type in ((12345, "private"), (67890, "private"), (12345, "group")):
                value = parse_qs(urlsplit(links[0]).query)["start"][0]
                assert len(value) <= 64
                message = SimpleNamespace(
                    text=f"/start {value}", from_user=SimpleNamespace(id=user_id),
                    chat=SimpleNamespace(type=chat_type), answer=AsyncMock(),
                )
                await start(message, state, seeded_bot.id, session)
                sent = message.answer.await_args
                if user_id == 12345 and chat_type == "private":
                    assert events[0]["question"] in sent.args[0]
                    assert events[0]["practice"]["action"] in sent.args[0]
                    assert events[0]["practice"]["evidence"] in sent.args[0]
                    assert datetime.fromisoformat(events[0]["local_time"]).strftime("%d.%m.%Y, %H:%M") in sent.args[0]
                    button = sent.kwargs["reply_markup"].inline_keyboard[0][0]
                    assert parse_qs(urlsplit(button.web_app.url).query) == {
                        "view": ["sky"], "transit_profile": [str(exact.id)], "transit_from": ["2028-02-29"],
                        "transit_period": [mode], "transit_event": [events[0]["key"]],
                    }
                else:
                    assert events[0]["question"] not in sent.args[0] and not sent.kwargs.get("reply_markup")
            state.clear.assert_not_awaited()
            assert max(len(line.encode("utf-8")) for line in calendar.splitlines()) <= 75
            assert "Анна" not in calendar and "1992-07-10" not in calendar and "Europe/Moscow" not in calendar
            assert "Записать наблюдение" in "\n".join(lines)
            descriptions = [line.replace(r"\,", ",") for line in lines if line.startswith("DESCRIPTION:")]
            assert len(descriptions) == len(events)
            for description, event in zip(descriptions, events, strict=True):
                assert "Что попробовать" in description and "Что записать" in description
                assert event["practice"]["action"] in description and event["practice"]["evidence"] in description
            if mode == "four_weeks":
                assert week_uids <= set(lines)
            else:
                assert any(group.get("closest") for group in data["periods"])
            for group in data["periods"]:
                assert all(
                    group["start_date"] <= event["local_time"][:10] <= group["end_date"] for event in group["events"]
                )

        shifted = await client.get(path, headers=signed, params={"period": "next", "on": "2025-12-20"})
        assert shifted.status_code == 200
        assert (shifted.json()["start_date"], shifted.json()["end_date"]) == ("2025-12-27", "2026-01-02")
        shifted_with_events = (await client.get(
            path, headers=signed, params={"period": "next", "on": "2028-02-22"},
        )).raise_for_status().json()
        assert shifted_with_events["events"] == single_week["events"]
        assert one_week_link in shifted_with_events["calendar_ics"].replace("\r\n ", "")
        seeded_bot.telegram_username = None
        await session.flush()
        fallback = (await client.get(path, headers=signed, params={"on": "2028-02-29"})).raise_for_status().json()
        fallback_lines = fallback["calendar_ics"].replace("\r\n ", "").splitlines()
        assert not any(line.startswith("URL:") for line in fallback_lines)
        assert {line for line in fallback_lines if line.startswith("UID:")} == week_uids
        for invalid in ("2026-02-29", "1899-12-31", "2101-01-01", "29.02.2028"):
            assert (await client.get(path, headers=signed, params={"on": invalid})).status_code == 422

        result = await client.get(f"{endpoint}/{date_only.id}", headers=signed)
        assert result.status_code == 200 and result.json()["timezone"] == "Asia/Novosibirsk"
        assert "events" not in result.json() and result.json()["stable_signs"]
        assert "current_sky" not in result.json()
        assert result.json()["calendar_ics"] is None
        date_overview = await client.get(f"{endpoint}/{date_only.id}", headers=signed, params={"period": "twelve_weeks"})
        assert date_overview.status_code == 200 and date_overview.json()["stable_signs"] == result.json()["stable_signs"]
        assert "periods" not in date_overview.json()
        result = await client.get(f"{endpoint}/{ambiguous.id}", headers=signed)
        assert result.status_code == 422 and result.headers["cache-control"] == "private, no-store"
        monkeypatch.setattr(settings, "astro_ephemeris_enabled", False)
        assert (await client.get(path, headers=signed)).status_code == 409


async def test_pdf_link_opens_an_older_paid_plan_only_for_its_owner(session, seeded_bot, tmp_path, monkeypatch):
    """Проводит ссылку из PDF через /start и возвращает старый план владельцу."""
    monkeypatch.setattr(settings, "miniapp_public_url", "https://mini.example")
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    seeded_bot.telegram_username = "astro_fixture_bot"
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    profile = await flow.create_birth_profile(
        seeded_bot.id, owner.id, BirthProfileInput("Анна", "10.07.1992", "08:45", "Новосибирск"),
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    fields = dict(bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id,
                  birth_profile_id=profile.id, amount=product.price, currency=product.currency)
    order = await OrderRepository(session).create(**fields, status="paid")
    report = await ReportGenerationService(session).generate_for_order(order=order)
    assert report.status == "ready"
    original_pdf = Path(report.pdf_file_path)
    original_bytes = original_pdf.read_bytes()
    published = original_pdf.with_suffix(".html").read_text(encoding="utf-8")
    assert f'https://t.me/astro_fixture_bot?start=plan_{report.id}' in published
    assert "Открыть мой план" in published
    newer_orders = [Order(**fields, status="completed") for _ in range(50)]
    session.add_all(newer_orders)
    await session.flush()
    newer_reports = [
        Report(order_id=new_order.id, bot_id=seeded_bot.id, user_id=owner.id, status="ready",
               title="Другой отчёт", product_code=product.code, pdf_file_path=str(original_pdf))
        for new_order in newer_orders
    ]
    session.add_all(newer_reports)
    earlier_orders = [Order(**fields, status="completed") for _ in range(52)]
    session.add_all(earlier_orders)
    await session.flush()
    earlier_reports = [
        Report(order_id=order.id, bot_id=seeded_bot.id, user_id=owner.id, status="ready",
               title="Ранний отчёт", product_code=product.code, pdf_file_path=str(original_pdf),
               created_at=report.created_at - timedelta(days=3))
        for order in earlier_orders
    ]
    session.add_all(earlier_reports)
    await session.commit()

    state = SimpleNamespace(clear=AsyncMock())
    message = SimpleNamespace(text=f"/start plan_{report.id}", chat=SimpleNamespace(type="private"),
                              from_user=SimpleNamespace(id=12345), answer=AsyncMock(), answer_document=AsyncMock())
    await start(message, state, seeded_bot.id, session)
    response = message.answer.await_args
    reply = next(button for row in response.kwargs["reply_markup"].inline_keyboard for button in row if button.web_app)
    assert reply.web_app.url == f"https://mini.example/miniapp/{seeded_bot.id}?view=library&report={report.id}&week=1"
    assert "Неделя 1" in response.args[0]
    state.clear.assert_not_awaited()
    message.answer_document.assert_not_awaited()
    message.from_user.id = 67890
    await start(message, state, seeded_bot.id, session)
    assert "недоступен" in message.answer.await_args.args[0] and not message.answer.await_args.kwargs

    app = create_app()

    async def test_session():
        """Подставляет изолированную тестовую БД."""
        yield session

    app.dependency_overrides[get_session] = test_session
    base = f"/miniapp/{seeded_bot.id}"
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        public = await client.get(base + "/account", params={"report": report.id})
        assert public.status_code == 401
        first_page = (await client.get(base + "/account", headers=signed)).raise_for_status().json()
        ordinary = first_page["reports"]
        assert len(ordinary) == 50 and report.id not in {item["id"] for item in ordinary}
        assert [item["id"] for item in ordinary] == sorted((item.id for item in newer_reports), reverse=True)
        boundary = first_page["next_report_before"]
        assert boundary == ordinary[-1]["id"]
        older_url = base + "/account"
        older_params = {"before_report": boundary}
        assert (await client.get(older_url, params=older_params)).status_code == 401
        denied = await client.get(older_url, params=older_params, headers=foreign)
        assert denied.status_code == 404 and denied.headers["cache-control"] == "private, no-store"
        response = await client.get(older_url, params=older_params, headers=signed)
        older = response.raise_for_status().json()
        assert response.headers["cache-control"] == "private, no-store" and "profiles" not in older
        expected = [report.id, *sorted((item.id for item in earlier_reports), reverse=True)]
        assert [item["id"] for item in older["reports"]] == expected[:50]
        assert older["reports"][0]["readable"] and older["reports"][0]["has_report_months"]
        assert older["reports"][1]["issued_on"] == earlier_reports[0].created_at.date().isoformat()
        last = (await client.get(older_url, params={"before_report": older["next_report_before"]},
                                 headers=signed)).raise_for_status().json()
        assert last["next_report_before"] is None and [item["id"] for item in last["reports"]] == expected[50:]
        boundary_report = next(item for item in newer_reports if item.id == boundary)
        boundary_order = next(item for item in newer_orders if item.id == boundary_report.order_id)
        boundary_order.status = "refunded"
        await session.commit()
        assert (await client.get(older_url, params=older_params, headers=signed)).raise_for_status().json() == older
        boundary_order.status = "completed"
        await session.commit()
        account = await client.get(base + "/account", params={"report": report.id}, headers=signed)
        assert account.json()["reports"][-1]["id"] == report.id and account.json()["reports"][-1]["has_practice"]
        assert account.json()["next_report_before"] == boundary and account.json()["linked_report_id"] == report.id
        forwarded = await client.get(base + "/account", params={"report": report.id}, headers=foreign)
        assert forwarded.json()["reports"] == []
        path = base + f"/reports/{report.id}/practice"
        reading = base + f"/reports/{report.id}/reading"
        assert (await client.get(path, headers=signed)).status_code == 200
        assert (await client.get(path, headers=foreign)).status_code == 404
        assert account.json()["reports"][-1]["readable"]
        assert (await client.get(reading, headers=signed)).status_code == 200
        order.status = "refunded"
        await session.commit()
        assert (await client.get(path, headers=signed)).status_code == 404
        assert (await client.get(reading, headers=signed)).status_code == 404
        refunded = await client.get(base + "/account", params={"report": report.id}, headers=signed)
        assert report.id not in {item["id"] for item in refunded.json()["reports"]}
        older_after_refund = (await client.get(older_url, params=older_params, headers=signed)).raise_for_status().json()
        assert report.id not in {item["id"] for item in older_after_refund["reports"]}
    message.from_user.id = 12345
    await start(message, state, seeded_bot.id, session)
    assert "недоступен" in message.answer.await_args.args[0] and not message.answer.await_args.kwargs
    assert original_pdf.read_bytes() == original_bytes


async def test_miniapp_preserves_private_report_practice_across_requests(session, seeded_bot, tmp_path, monkeypatch):
    """Проверяет права, календарь, повтор отметки и смену версии сохранённого плана."""
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "astro_fixture_bot"
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    profile = await flow.create_birth_profile(
        seeded_bot.id, owner.id, BirthProfileInput("Анна", "10.07.1992", "08:45", "Новосибирск"),
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    steps = practice_plan(product.code)
    finance = {
        "start_date": "2028-02-24", "end_date": "2028-03-24",
        "events": [
            {"local_date": "2028-02-29", "topic": "Расходы", "question": "Какую трату проверить?",
             "measure": "Сумма и число операций."},
            {"local_date": "2028-03-24", "topic": "Нагрузка", "question": "Сколько времени ушло на задачу?"},
        ],
    }
    reports = []
    for chart_data in ({"practice_plan": steps, "finance_calendar": finance}, {}):
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, amount=Decimal(product.price),
            birth_profile_id=profile.id, status="completed",
        )
        report = Report(
            bot_id=seeded_bot.id, user_id=owner.id, order_id=order.id, product_code=product.code,
            status="ready", title="Финансы", chart_data=chart_data, pdf_file_path=str(tmp_path / "report.pdf"),
        )
        session.add(report)
        reports.append(report)
    await session.commit()
    report, legacy = reports
    app = create_app()

    async def test_session():
        """Передаёт изолированную БД в подписанный запрос."""
        yield session

    app.dependency_overrides[get_session] = test_session
    base = f"/miniapp/{seeded_bot.id}"
    path = f"{base}/reports/{report.id}/practice"
    calendar_path = f"{path}-calendar.ics"
    results_path = f"{path}-results.txt"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.get(path)).status_code == 401
        assert (await client.get(path, headers=foreign)).status_code == 404
        assert (await client.get(calendar_path)).status_code == 401
        assert (await client.get(calendar_path, headers=foreign)).status_code == 404
        assert (await client.get(calendar_path, headers=headers)).status_code == 404
        finance_query = {"period": "finance"}
        assert (await client.get(calendar_path, params=finance_query)).status_code == 401
        assert (await client.get(calendar_path, headers=foreign, params=finance_query)).status_code == 404
        finance_file = (await client.get(calendar_path, headers=headers, params=finance_query)).raise_for_status()
        assert finance_file.headers["cache-control"] == "private, no-store"
        assert "DTSTART;VALUE=DATE:20280229" in finance_file.text
        assert "Сумма и число операций." in finance_file.text.replace("\r\n ", "")
        urls = [line for line in finance_file.text.replace("\r\n ", "").splitlines() if line.startswith("URL:")]
        assert urls == [
            f"URL:https://t.me/astro_fixture_bot?start=plan_{report.id}_fin_{day}" for day in ("20280229", "20280324")
        ]
        assert "Анна" not in finance_file.text
        assert (await client.get(f"{base}/reports/{legacy.id}/practice-calendar.ics", headers=headers,
                                 params=finance_query)).status_code == 404
        state = SimpleNamespace(clear=AsyncMock(), get_state=AsyncMock(return_value=None))
        for user_id, linked_report, allowed in ((12345, report, True), (67890, report, False), (12345, legacy, False)):
            message = SimpleNamespace(text=f"/start plan_{linked_report.id}_fin", chat=SimpleNamespace(type="private"),
                                      from_user=SimpleNamespace(id=user_id), answer=AsyncMock())
            await start(message, state, seeded_bot.id, session)
            reply = message.answer.await_args
            if allowed:
                assert "Финансовые даты" in reply.args[0]
                buttons = [button for row in reply.kwargs["reply_markup"].inline_keyboard for button in row]
                assert buttons[0].callback_data == f"rfin:{report.id}:20280229"
                button = next(button for button in buttons if button.web_app)
                expected = f"https://miniapp.example{base}?view=library&report={report.id}&section=finance-dates"
                assert button.web_app.url == expected
            else:
                assert "Финансовые даты недоступны" in reply.args[0] and "reply_markup" not in reply.kwargs
        state.clear.assert_not_awaited()
        for user_id, raw, expected in (
            (12345, "20280229", "2028-02-29"), (67890, "20280229", None), (12345, "20280301", None),
        ):
            message = SimpleNamespace(text=f"/start plan_{report.id}_fin_{raw}", chat=SimpleNamespace(type="private"),
                                      from_user=SimpleNamespace(id=user_id), answer=AsyncMock())
            await start(message, state, seeded_bot.id, session)
            reply = message.answer.await_args
            if expected:
                assert "Какую трату проверить?" in reply.args[0]
                buttons = [button for row in reply.kwargs["reply_markup"].inline_keyboard for button in row]
                assert buttons[0].callback_data == f"rfin:{report.id}:20280229:note"
                button = next(button for button in buttons if button.web_app)
                assert button.web_app.url.endswith(f"&section=finance-dates&finance_day={expected}")
            else:
                assert "reply_markup" not in reply.kwargs
        assert (await client.get(results_path)).status_code == 401
        assert (await client.get(results_path, headers=foreign)).status_code == 404
        assert (await client.get(results_path, headers=headers)).status_code == 404
        account = (await client.get(base + "/account", headers=headers)).raise_for_status().json()
        cards = {card["id"]: card for card in account["reports"]}
        assert cards[report.id]["has_practice"] and cards[report.id]["profile_id"] == profile.id
        assert cards[report.id]["finance_next_review"] == {"next_review_on": "2028-02-29", "next_title": "Расходы"}
        assert cards[legacy.id]["practice_summary"]["source"] == "additional"
        assert not cards[legacy.id]["practice_summary"]["started"]
        legacy_path = f"{base}/reports/{legacy.id}/practice"
        assert (await client.get(legacy_path, headers=foreign)).status_code == 404
        draft = (await client.get(legacy_path, headers=headers)).raise_for_status().json()
        assert draft["summary"]["source"] == "additional" and len(draft["weeks"]) == 4
        assert await session.get(ReportPracticeProgress, legacy.id) is None
        legacy_mark = await client.put(
            f"{legacy_path}/1", headers=headers, json={"plan_key": draft["plan_key"], "completed": True},
        )
        assert legacy_mark.raise_for_status().json()["summary"]["next_week"] == 2
        assert (await session.get(ReportPracticeProgress, legacy.id)).extra_steps == steps

        def revised_practice(*args, **kwargs):
            """Представляет изменение редакционного плана в следующем выпуске."""
            return [{**steps[0], "title": "Будущая редакция"}, *steps[1:]]

        monkeypatch.setattr("app.services.reports.interactive_practice.practice_plan", revised_practice)
        resumed = (await client.get(legacy_path, headers=headers)).raise_for_status().json()
        assert resumed["plan_key"] == draft["plan_key"] and resumed["weeks"][0]["title"] == steps[0]["title"]
        assert resumed["summary"]["completed"] == 1 and legacy.chart_data == {}
        cards = {
            card["id"]: card for card in (await client.get(base + "/account", headers=headers)).json()["reports"]
        }
        assert cards[legacy.id]["practice_summary"] == resumed["summary"]

        initial = await client.get(path, headers=headers)
        assert initial.status_code == 200 and initial.headers["cache-control"] == "private, no-store"
        data = initial.json()
        first_date, last_date = data["finance_calendar"]["events"]
        assert (first_date["week"], last_date["week"]) == (1, 4)
        assert first_date["note_template"].startswith("Финансовая сверка 29.02.2028 · Расходы\n\n")
        assert first_date["measure"] in first_date["note_template"]
        assert last_date["measure"] is None and "None" not in last_date["note_template"]
        assert not data["has_results"]
        assert "Как менялись твои цифры" in data["comparison_question"]
        assert data["starts_on"] is None and len(data["weeks"]) == 4
        assert data["weeks"][0]["action"] == steps[0]["action"]
        assert data["plan_key"] == hashlib.sha256(json.dumps(steps, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        key = {"plan_key": data["plan_key"]}
        entry_path = f"{path}/1/result"
        entry_form = {**key, "text": "Список помог.\nПроверю ещё раз.", "revision": None}
        assert (await client.put(entry_path, headers=foreign, json=entry_form)).status_code == 404
        assert (await client.put(entry_path, headers=headers, json={**entry_form, "text": "ж" * 601})).status_code == 422
        saved = (await client.put(entry_path, headers=headers, json=entry_form)).raise_for_status().json()
        entry = saved["weeks"][0]["entry"]
        tracked = await session.get(ReportPracticeProgress, report.id)
        assert tracked.first_activity_at is not None
        tracked.first_activity_at = datetime.now(UTC) - timedelta(days=2)
        await session.commit()
        assert saved["has_results"]
        text_file = (await client.get(results_path, headers=headers)).raise_for_status()
        assert text_file.headers["cache-control"] == "private, no-store"
        assert text_file.headers["x-content-type-options"] == "nosniff"
        assert text_file.headers["content-type"] == "text/plain; charset=utf-8"
        assert text_file.headers["content-disposition"] == 'attachment; filename="astro-ai-practice-results.txt"'
        assert "Неделя 1 · " + steps[0]["title"] in text_file.text and entry["text"] in text_file.text
        assert "Неделя ещё открыта" in text_file.text and "Выполнено 0 из 4 недель." in text_file.text
        assert all(value not in text_file.text for value in ("Анна", "Новосибирск", key["plan_key"], entry["revision"]))
        assert (await client.get(results_path, headers=headers)).content == text_file.content
        await session.refresh(tracked)
        assert tracked.week_return_at is None
        duplicate = (await client.put(entry_path, headers=headers, json=entry_form)).raise_for_status().json()
        assert entry["text"] == entry_form["text"] and duplicate["weeks"][0]["entry"] == entry
        assert tracked.week_return_at is None
        assert (await client.put(entry_path, headers=headers, json={**entry_form, "text": "Чужой черновик"})).status_code == 409
        modified = (await client.put(entry_path, headers=headers, json={
            **entry_form, "revision": entry["revision"], "text": "Понадобилось пять минут.",
        })).raise_for_status().json()["weeks"][0]["entry"]
        assert tracked.week_return_at is not None
        library = (await client.get(base + "/account", headers=headers)).raise_for_status()
        assert modified["text"] not in library.text
        set_date = {**key, "day": "2028-02-29"}
        assert (await client.put(path, headers=foreign, json=set_date)).status_code == 404
        assert (await client.put(path, headers=headers, json={**key, "day": "9999-12-05"})).status_code == 422
        scheduled = (await client.put(path, headers=headers, json=set_date)).raise_for_status().json()
        assert scheduled["weeks"][0]["starts_on"] == "2028-02-29"
        assert scheduled["weeks"][0]["review_on"] == "2028-03-06"
        assert scheduled["weeks"][-1]["review_on"] == "2028-03-27"
        assert scheduled["summary"]["next_review_on"] == "2028-03-06"
        attachment = (await client.get(calendar_path, headers=headers)).raise_for_status()
        assert attachment.headers["cache-control"] == "private, no-store"
        assert attachment.headers["content-type"].startswith("text/calendar")
        assert attachment.headers["content-disposition"] == 'attachment; filename="astro-ai-practice.ics"'
        assert all(len(line) <= 75 for line in attachment.content.splitlines())
        assert all(value not in attachment.text for value in (modified["text"], "Анна", "Новосибирск", "Финансы"))
        dates = [line.removeprefix("DTSTART;VALUE=DATE:") for line in attachment.text.splitlines()
                 if line.startswith("DTSTART;VALUE=DATE:")]
        assert dates == [week["review_on"].replace("-", "") for week in scheduled["weeks"]]
        unfolded = attachment.text.replace("\r\n ", "")
        ids = {line for line in unfolded.splitlines() if line.startswith("UID:")}
        assert len(ids) == 4
        selected = (await client.get(calendar_path, headers=headers, params={"week": 2})).raise_for_status()
        assert "DTSTART;VALUE=DATE:20280313" in selected.text and selected.text.count("BEGIN:VEVENT") == 1
        assert any(identity in selected.text.replace("\r\n ", "") for identity in ids)
        assert (await client.get(calendar_path, headers=headers, params={"week": 5})).status_code == 422
        legacy_start = {**set_date, "plan_key": resumed["plan_key"]}
        (await client.put(legacy_path, headers=headers, json=legacy_start)).raise_for_status()
        other_calendar = (await client.get(f"{legacy_path}-calendar.ics", headers=headers)).raise_for_status()
        assert all(identity not in other_calendar.text.replace("\r\n ", "") for identity in ids)

        done = {**key, "completed": True}
        mark = (await client.put(f"{path}/1", headers=headers, json=done)).raise_for_status().json()
        assert (await client.put(f"{path}/1", headers=headers, json=done)).json() == mark
        await client.put(f"{path}/3", headers=headers, json=done)
        now = (await client.get(path, headers=headers)).json()
        assert [week["completed"] for week in now["weeks"]] == [True, False, True, False]
        assert now["summary"]["next_week"] == 2 and now["summary"]["completed"] == 2
        results = (await client.get(results_path, headers=headers)).raise_for_status().text
        assert "Выполнено 2 из 4 недель." in results and "Дата начала плана · 29.02.2028" in results
        assert modified["text"] in results and "Неделя 3 · " + steps[2]["title"] in results
        assert (await client.get(calendar_path, headers=headers)).content == attachment.content
        assert (await client.get(calendar_path, headers=headers, params=finance_query)).content == finance_file.content
        observed = {**entry_form, "revision": modified["revision"], "text": first_date["note_template"] + "\nПроверила расходы."}
        recorded = (await client.put(entry_path, headers=headers, json=observed)).raise_for_status().json()
        assert recorded["finance_calendar"]["events"][0]["recorded"]
        account_after = (await client.get(base + "/account", headers=headers)).raise_for_status()
        card_after = next(item for item in account_after.json()["reports"] if item["id"] == report.id)
        assert card_after["finance_next_review"]["next_review_on"] == "2028-03-24"
        assert "Проверила расходы." not in account_after.text
        restored = {**entry_form, "revision": recorded["weeks"][0]["entry"]["revision"], "text": modified["text"]}
        modified = (await client.put(entry_path, headers=headers, json=restored)).raise_for_status().json()["weeks"][0]["entry"]
        updated = (await client.put(f"{path}/1", headers=headers, json={**key, "completed": False})).json()
        assert [week["completed"] for week in updated["weeks"]] == [False, False, True, False]
        update_date = (await client.put(path, headers=headers, json={**key, "day": "2028-03-03"})).json()
        assert update_date["weeks"][2]["completed"] and update_date["starts_on"] == "2028-03-03"
        assert update_date["weeks"][0]["entry"] == modified
        moved = (await client.get(calendar_path, headers=headers)).raise_for_status()
        assert "DTSTART;VALUE=DATE:20280309" in moved.text
        assert all(identity not in moved.text.replace("\r\n ", "") for identity in ids)

        report.chart_data = {"practice_plan": [{**steps[0], "title": "Другая практика"}, *steps[1:]]}
        await session.commit()
        stale = await client.put(f"{path}/4", headers=headers, json=done)
        assert stale.status_code == 409
        changed = (await client.get(path, headers=headers)).json()
        assert changed["weeks"][0]["title"] == "Другая практика" and changed["starts_on"] is None
        assert (await client.get(calendar_path, headers=headers)).status_code == 404
        assert not any(week["completed"] for week in changed["weeks"])
        assert changed["weeks"][0]["entry"] is None and changed["archived_entries"] == [modified]
        archived = (await client.get(results_path, headers=headers)).raise_for_status().text
        assert "Выполнено 0 из 4 недель." in archived and "Дата начала" not in archived
        assert archived.split("Записи к прежним версиям плана", 1)[1].strip() == (
            f"Неделя 1 · {steps[0]['title']}\n{modified['text']}"
        )
        assert (await client.put(entry_path, headers=headers, json={**entry_form, "revision": modified["revision"]})).status_code == 409
        deleted = await client.put(entry_path, headers=headers, json={
            **entry_form, "revision": modified["revision"], "text": "",
        })
        assert deleted.raise_for_status().json()["archived_entries"] == []
        assert (await client.get(results_path, headers=headers)).status_code == 404
        new_done = {"plan_key": changed["plan_key"], "completed": True}
        await client.put(f"{path}/4", headers=headers, json=new_done)
        stored = await session.get(ReportPracticeProgress, report.id)
        assert stored.completed_mask == 8 and stored.starts_on is None
        report.status = "refunded"
        await session.commit()
        assert (await client.get(path, headers=headers)).status_code == 404
        assert (await client.get(calendar_path, headers=headers)).status_code == 404
        assert (await client.get(results_path, headers=headers)).status_code == 404
        assert (await client.put(f"{path}/4", headers=headers, json=new_done)).status_code == 404
        assert resumed["plan_key"] != data["plan_key"]
        legacy.chart_data = {"practice_plan": steps}
        await session.commit()
        refreshed = (await client.get(legacy_path, headers=headers)).raise_for_status().json()
        assert refreshed["summary"]["source"] == "report" and not refreshed["summary"]["started"]
        assert (await client.put(
            f"{legacy_path}/2", headers=headers, json={"plan_key": draft["plan_key"], "completed": True},
        )).status_code == 409


async def test_miniapp_calendar_exports_selected_day_without_private_fields(session, seeded_bot):
    """Проверяет високосную дату, формат файла и независимость от профиля и заметок."""
    app = create_app()

    async def test_session():
        """Даёт календарю изолированную тестовую базу."""
        yield session

    app.dependency_overrides[get_session] = test_session
    url = f"/miniapp/{seeded_bot.id}/calendar/practice.ics"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.get(url, params={"day": "2027-02-29"})).status_code == 422
        assert (await client.get(url, params={"day": "2028-02-29\r\nSUMMARY:test"})).status_code == 422
        params = {"day": "2028-02-29", "user": "Анна", "note": "Личная заметка"}
        result = await client.get(url, params=params)
        assert result.status_code == 200
        assert result.headers["content-type"].startswith("text/calendar")
        assert result.headers["access-control-allow-origin"] == "https://web.telegram.org"
        assert result.headers["content-disposition"] == 'attachment; filename="astro-ai-review.ics"'
        assert result.content.endswith(b"END:VCALENDAR\r\n")
        assert max(len(line) for line in result.content.split(b"\r\n")) <= 75
        assert "DTSTART;VALUE=DATE:20280229" in result.text
        assert "Анна" not in result.text and "Личная заметка" not in result.text
        assert f"UID:practice-{seeded_bot.id}-20280229@astro-ai.invalid" in result.text


async def test_miniapp_chooses_ambiguous_city_and_supports_unknown_time(session, seeded_bot, monkeypatch):
    """Проверяет выбор региона в настоящем маршруте анкеты Mini App."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    await session.commit()
    app = create_app()

    async def test_session():
        """Подключает изолированную SQLite-сессию теста."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    profile = {"name": "Анна", "birth_date": "21.06.2000", "birth_time": "не знаю", "birth_city": "Киров"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        catalog = (await client.get(path + "/catalog")).json()
        assert "Astronomy Engine" in catalog["methodology"][0]
        assert "GeoNames" in catalog["methodology"][0] and "IANA" in catalog["methodology"][0]
        example = next(step for step in catalog["methodology"] if step.startswith("Для примера"))
        assert "Новосибирск и дату 05.01.2000" in example
        assert "06:00, Луна в знаке «Стрелец»" in example
        assert "20:00 Луна уже в знаке «Козерог»" in example
        assert "покажет устойчивый знак Солнца «Козерог»" in example
        assert any("из локальных материалов" in step for step in catalog["methodology"])
        assert any("сравнить две даты или дату и текущий момент без анкеты" in step for step in catalog["methodology"])
        assert any("Таблицу положений с датой расчёта можно скачать в CSV." in step for step in catalog["methodology"])
        moon_dates = parse_qs(catalog["methodology_moon_comparison"])
        assert moon_dates["view"] == ["sky"]
        first_moon_day = date.fromisoformat(moon_dates["on"][0])
        assert moon_dates["compare_on"] == [(first_moon_day + timedelta(days=10)).isoformat()]
        for key in ("on", "compare_on"):
            day = moon_dates[key][0]
            snapshot = (await client.get(f"{path}/sky", params={"on": day})).raise_for_status().json()
            assert snapshot["calculated_at"] == f"{day}T12:00:00Z"
            assert 350_000 < snapshot["moon_distance_km"] < 410_000
        timing = next(step for step in catalog["methodology"] if step.startswith("В готовом PDF зафиксированы"))
        assert "30 дней со дня выпуска" in timing and "Новый период можно рассчитать по той же карте" in timing
        periods = next(step for step in catalog["methodology"] if step.startswith("Одна анкета, два периода"))
        assert "При выпуске сегодня" in periods and "Через 30 дней" in periods and "283,94°" in periods
        finance_example = next(step for step in catalog["methodology"] if step.startswith("Пример из «Финансов»"))
        assert "22.01.2026" in finance_example and "60°" in finance_example and "сумму и число операций" in finance_example
        comparison = next(step for step in catalog["methodology"] if step.startswith("Два примера отчёта «Финансы»"))
        assert "Выпуск 15.01.2026" in comparison and "Новосибирск и время рождения 06:00" in comparison
        spending = next(step for step in catalog["methodology"] if step.startswith("Дата рождения 03.05.1997"))
        work = next(step for step in catalog["methodology"] if step.startswith("Дата рождения 14.08.1992"))
        assert "15.01.2026" in spending and "Разобраться с расходами" in spending and "два периода по семь дней" in spending
        assert "22.01.2026" in work and "Уточнить условия работы" in work and "письменно" in work
        sky_query = catalog["methodology_example_sky"]
        assert sky_query == "view=sky&on=2026-01-22&at=03%3A30"
        sky = (await client.get(f"{path}/sky?{sky_query}")).raise_for_status().json()
        venus = next(point for point in sky["positions"] if point["name"] == "Венера")
        assert sky["calculated_at"] == "2026-01-22T03:30:00Z" and abs(venus["longitude"] - 305.80) < .01
        comparison = parse_qs(catalog["methodology_example_comparison"])
        assert comparison == {
            "view": ["sky"], "on": ["2000-01-05"], "at": ["00:00"],
            "compare_on": ["2026-01-22"], "compare_at": ["03:30"],
            "compare_natal": ["Венера"], "compare_transit": ["Венера"],
        }
        birth = (await client.get(f"{path}/sky", params={key: comparison[key][0] for key in ("on", "at")})).json()
        birth_venus = next(point for point in birth["positions"] if point["name"] == "Венера")
        assert birth["calculated_at"] == "2000-01-05T00:00:00Z"
        assert abs((venus["longitude"] - birth_venus["longitude"]) - 60) < .01
        editions = {product["code"]: product["edition"] for product in catalog["products"]}
        assert catalog["ephemeris_enabled"]
        assert "планом на четыре недели" in editions["finance_report"]["birth_details"]
        assert "в обеих анкетах" in editions["relationship_report"]["birth_details"]
        assert "точное время" in editions["solar_year_report"]["birth_details"]
        assert "30 дней с даты расчёта" in editions["finance_report"]["calculation_period"]
        assert "до следующего" in editions["solar_year_report"]["calculation_period"]
        contents = {product["code"]: product["checkout_contents"] for product in catalog["products"]}
        assert "на 30 дней" in contents["finance_report"]["exact_time"]
        assert "нужно точное время" in contents["finance_report"]["date_only"]
        assert "Сопоставление знаков" in contents["relationship_report"]["pair_date_only"]
        assert "углов между планетами" in contents["relationship_report"]["pair_exact_time"]
        assert set(contents["solar_year_report"]) == {"exact_time"}
        pasted = {"name": "Анна", "birth_date": "Место рождения: Киров\nВремя: днём\nДата рождения: 21.06.2000"}
        unknown = await client.post(path + "/profile", headers=headers, json=pasted)
        assert unknown.status_code == 422 and unknown.json()["birth_field"] == "birth_time"
        assert unknown.json()["birth_values"] == {
            "birth_date": "21.06.2000", "birth_time": "днём", "birth_city": "Киров",
        }
        no_clock = await client.post(path + "/profile", headers=headers, json={**pasted, "birth_date": "21.06.2000, Киров"})
        assert no_clock.status_code == 422 and no_clock.json()["birth_values"]["birth_city"] == "Киров"
        conflict = await client.post(path + "/profile", headers=headers, json={**pasted, "birth_city": "Москва"})
        assert conflict.status_code == 422 and conflict.json()["birth_field"] == "birth_city"
        duplicate = await client.post(path + "/profile", headers=headers, json={
            **pasted, "birth_date": pasted["birth_date"] + "\nВремя рождения: 08:45",
        })
        assert duplicate.status_code == 422 and duplicate.json()["birth_field"] == "birth_date"
        assert "два значения" in duplicate.json()["detail"]
        assert await session.scalar(select(BirthProfile.id)) is None
        choices = await client.post(path + "/profile", headers=headers, json={**pasted, "use_unknown_time": True})
        assert choices.status_code == 409
        assert choices.json()["birth_values"] == {key: profile[key] for key in ("birth_date", "birth_time", "birth_city")}
        assert {place["id"] for place in choices.json()["places"]} >= {548408, 548410}
        selected = next(place for place in choices.json()["places"] if "Кировская область" in place["label"])
        profile["geonames_id"] = selected["id"]
        result = await client.post(path + "/profile", headers=headers, json=profile)
        assert result.status_code == 200 and "Карта по дате рождения" in result.json()["mini_report"]
        assert "Асцендент —" not in result.json()["mini_report"]
        assert "Проба на 7 дней" in result.json()["mini_report"]
        account = (await client.get(path + "/account", headers=headers)).json()["profile"]
        assert account["birth_city"] == "Киров, Кировская область, Россия" and account["birth_time"] == ""


async def test_miniapp_reads_latest_saved_mini_report_only_for_its_owner(session, seeded_bot, monkeypatch):
    """Проверяет чтение последнего мини-разбора владельцем без повторной генерации."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    app = create_app()

    async def test_session():
        """Подключает изолированную SQLite-сессию к HTTP-запросам теста."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(user_id=23456)}
    fields = {"name": "Анна", "birth_date": "10.07.1992", "birth_time": "08:45", "birth_city": "Новосибирск"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        created = (await client.post(path + "/profile", headers=headers, json=fields)).raise_for_status().json()
        active_id = created["profile"]["id"]
        assert created["profile"]["has_mini_report"] and created["has_mini_chart"]
        assert "Проба на 7 дней" in created["mini_report"]

        flow = BotFlowService(session)
        owner = await flow.users.get_by_telegram_id(seeded_bot.id, 12345)
        await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(23456, first_name="Ольга"))
        empty = await flow.create_birth_profile(
            seeded_bot.id, owner.id, BirthProfileInput("Вера", "07.10.1992", "08:45", "Новосибирск"),
        )
        latest = await flow.generate_free_mini_report(seeded_bot.id, owner.id, active_id)
        latest.content_text = "Последний сохранённый мини-разбор"
        latest.chart_data = None
        original = await session.get(Report, created["mini_report_id"])
        expected_mars = original.chart_data["natal"]["positions"]["Марс"]
        await session.commit()

        generator = AsyncMock(side_effect=AssertionError("Открытие сохранённого текста вызвало генерацию"))
        monkeypatch.setattr(ReportGenerator, "generate", generator)
        url = f"{path}/mini-report/{active_id}"
        for _ in range(2):
            reopened = (await client.get(url, headers=headers)).raise_for_status()
            assert reopened.json()["mini_report"] == latest.content_text
            assert not reopened.json()["has_mini_chart"]
            assert "private" in reopened.headers["cache-control"] and "no-store" in reopened.headers["cache-control"]
        chart_url = f"{path}/mini-chart/{original.id}"
        assert (await client.get(chart_url)).status_code == 401
        assert (await client.get(chart_url, headers=other)).status_code == 404
        assert (await client.get(f"{path}/mini-chart/{latest.id}", headers=headers)).status_code == 404
        saved = (await client.get(chart_url, headers=headers)).raise_for_status()
        assert saved.headers["cache-control"] == "private, no-store"
        assert saved.json()["profile_name"] == "Анна"
        chart, = saved.json()["charts"]
        mars = next(row for row in chart["rows"] if row["name"] == "Марс")
        assert chart["wheel"] and chart["aspects"] and chart["source"].startswith("Astronomy Engine")
        assert (mars["sign"], mars["house"], mars["longitude"]) == (
            expected_mars["sign"], expected_mars["house"], f"{int(expected_mars['longitude'] * 100) / 100:.2f}°",
        )
        assert "birth_utc" not in saved.text and "birth_date" not in saved.text and "chart_data" not in saved.text
        account = (await client.get(path + "/account", headers=headers)).raise_for_status().json()
        assert {profile["id"]: profile["has_mini_report"] for profile in account["profiles"]} == {
            active_id: True, empty.id: False,
        }
        assert (await client.get(f"{path}/mini-report/{empty.id}", headers=headers)).status_code == 404
        assert (await client.get(url, headers=other)).status_code == 404
        assert (await client.get(url)).status_code == 401
        assert len((await session.scalars(select(Report.id))).all()) == 2
        assert len((await session.scalars(select(Order.id))).all()) == 2
        generator.assert_not_awaited()


async def test_miniapp_date_only_chart_uses_stable_signs_and_checks_anonymization(session, seeded_bot, monkeypatch):
    """Проверяет ограничение расчёта при неизвестном времени и закрытие карты при анонимизации."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    app = create_app()

    async def test_session():
        """Открывает тестовую сессию подписанным запросам."""
        yield session

    app.dependency_overrides[get_session] = test_session
    base = f"/miniapp/{seeded_bot.id}"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    form = {"name": "Ольга", "birth_date": "10.07.1992", "birth_time": "не знаю", "birth_city": "Новосибирск"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        created = (await client.post(base + "/profile", headers=headers, json=form)).raise_for_status().json()
        assert created["has_mini_chart"]
        url = f"{base}/mini-chart/{created['mini_report_id']}"
        chart, = (await client.get(url, headers=headers)).raise_for_status().json()["charts"]
        assert chart["wheel"] is None and chart["aspects"] == []
        assert {"Луна", "Асцендент"}.isdisjoint(row["name"] for row in chart["rows"])
        assert all(row["longitude"] is None and row["house"] is None for row in chart["rows"])
        assert "около 20:17 (UTC+08:00)" in chart["moon_transition"]
        report = await session.get(Report, created["mini_report_id"])
        assert chart["moon_transition"] in report.content_text
        report.product_code = "finance_report"
        await session.commit()
        assert (await client.get(url, headers=headers)).status_code == 404
        report.product_code = "free_mini_report"
        owner = await BotFlowService(session).users.get_by_telegram_id(seeded_bot.id, 12345)
        owner.telegram_id = -owner.id
        owner.first_name = "Удалён"
        await session.commit()
        assert (await client.get(url, headers=headers)).status_code == 404


async def test_miniapp_saves_historical_offset_for_the_paid_report(session, seeded_bot, monkeypatch, tmp_path):
    """Проверяет запрос выбора смещения, сохранение и выдачу отчёта по выбранному моменту."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    app = create_app()

    async def test_session():
        """Использует изолированную SQLite-сессию."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    fields = {"name": "Анна", "birth_date": "2024-10-27", "birth_time": "02:30", "birth_city": "Амстердам"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        gap = await client.post(path + "/profile", headers=headers, json={
            **fields, "birth_date": "2024-03-31", "birth_time": "02:30+01:00",
        })
        assert gap.status_code == 422 and gap.json()["birth_field"] == "birth_time"
        assert not gap.json()["birth_time_options"]
        ambiguous = await client.post(path + "/profile", headers=headers, json={
            **fields, "birth_date": "2024-10-27T02:30", "birth_time": "",
        })
        assert ambiguous.status_code == 409
        assert [item["seconds"] for item in ambiguous.json()["birth_time_options"]] == [7200, 3600]
        assert ambiguous.json()["birth_values"] == {"birth_date": "2024-10-27", "birth_time": "02:30"}
        account = await client.get(path + "/account", headers=headers)
        assert account.json()["profiles"] == []
        mismatch = await client.post(path + "/profile", headers=headers, json={
            **fields, "birth_date": "2024-10-27T02:30+03:00 · Амстердам", "birth_time": "", "birth_city": "",
        })
        assert mismatch.status_code == 409
        assert [item["seconds"] for item in mismatch.json()["birth_time_options"]] == [7200, 3600]
        assert mismatch.json()["birth_values"] == {key: fields[key] for key in ("birth_date", "birth_time", "birth_city")}
        assert (await client.get(path + "/account", headers=headers)).json()["profiles"] == []
        place = await client.post(path + "/profile", headers=headers, json={
            **fields, "birth_date": "2024-11-03T01:30-05:00, Нью-Йорк", "birth_time": "01:30", "birth_city": "",
        })
        assert place.status_code == 409 and place.json()["birth_field"] == "birth_city"
        assert place.json()["birth_values"]["birth_time"] == "01:30 UTC-05:00"
        direct = await client.post(path + "/profile", headers=headers, json={
            **fields, **place.json()["birth_values"], "geonames_id": 5128581,
        })
        assert direct.status_code == 200, direct.json()
        assert direct.json()["profile"]["birth_utc_offset_seconds"] == -18000
        assert "03.11.2024 в 06:30" in direct.json()["mini_report"]
        saved = await client.post(path + "/profile", headers=headers, json={
            **fields, **mismatch.json()["birth_values"], "birth_utc_offset_seconds": 3600,
        })
        assert saved.status_code == 200
        assert saved.json()["profile"]["birth_utc_offset_label"] == "UTC+01:00"
        assert "27.10.2024 в 01:30" in saved.json()["mini_report"]
    flow = BotFlowService(session)
    user = await flow.users.get_by_telegram_id(seeded_bot.id, 12345)
    checkout = await flow.create_order_and_payment(
        bot_id=seeded_bot.id, user=user, product_code="solar_year_report",
        birth_profile_id=saved.json()["profile"]["id"],
    )
    report = await ReportGenerationService(session).generate_for_order(checkout.order.id)
    assert report.status == "ready" and "27.10.2024 в 01:30" in report.content_text
    assert "Солнечное возвращение" in report.content_text


@pytest.mark.parametrize("sandbox", [False, True], ids=["main-api", "test-api"])
@pytest.mark.parametrize(
    "outcome", [
        "success", "receipt-recovery", "startup-recovery", "unconfirmed", "stale-queue", "pdf-recovery",
        "connect-recovery", "generation-recovery",
    ],
)
async def test_stars_quote_owner_and_duplicate_receipt(
    session, seeded_bot, monkeypatch, tmp_path, sandbox, outcome,
):
    """Оформляет отдельную цену в Stars и проверяет, что повтор не отправляет PDF дважды."""
    config = {"currency": "XTR", "test_mode": sandbox, "prices_xtr": {"finance_report": 101}}
    seeded_bot.terms_url = None if sandbox else TERMS_URL
    terms = {"terms_accepted_url": seeded_bot.terms_url}
    session.add(BotPaymentSetting(bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
                                  settings_encrypted=encrypt_json(config)))
    flow = BotFlowService(session)
    user = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    profile = await flow.create_birth_profile(seeded_bot.id, user.id, BirthProfileInput("Анна", "10071992", "08 45", "Искитим"))
    assert profile.timezone == "Asia/Novosibirsk"
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    monkeypatch.setattr(settings, "allow_live_payment_calls", not sandbox)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    monkeypatch.setattr(settings, "telegram_api_test_environment", sandbox)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    focus = "work" if sandbox and outcome in {"success", "pdf-recovery"} else None
    order, payment = await prepare_stars_invoice(
        session, user=user, product=product, cover_theme="saturn", finance_focus=focus, **terms,
    )
    assert order.amount == 101 and order.currency == "XTR"
    assert len(payment.provider_payment_id.encode()) <= 128
    assert payment.raw_payload["test_mode"] is sandbox
    assert order.cover_theme == "saturn"
    assert (await prepare_stars_invoice(
        session, user=user, product=product, cover_theme="saturn", finance_focus=focus, **terms,
    ))[0].id == order.id
    if focus:
        different_focus, _ = await prepare_stars_invoice(
            session, user=user, product=product, cover_theme="saturn", finance_focus="income", **terms,
        )
        assert different_focus.id != order.id and different_focus.amount == order.amount
    other_order, other_payment = await prepare_stars_invoice(session, user=user, product=product, cover_theme="lunar", **terms)
    assert other_order.id != order.id and other_payment.id != payment.id
    with monkeypatch.context() as other:
        other.setattr(settings, "telegram_api_test_environment", not sandbox)
        other.setattr(settings, "allow_live_payment_calls", True)
        with pytest.raises(ValueError, match="недоступна"):
            await prepare_stars_invoice(session, user=user, product=product)
        with pytest.raises(ValueError, match="другой среде"):
            await validate_stars_receipt(session, bot_id=seeded_bot.id, telegram_id=12345,
                                         invoice_payload=payment.provider_payment_id, amount=101, currency="XTR")
    for owner, amount in ((54321, 101), (12345, 990)):
        with pytest.raises(ValueError):
            await validate_stars_receipt(session, bot_id=seeded_bot.id, telegram_id=owner,
                                         invoice_payload=payment.provider_payment_id, amount=amount, currency="XTR")
    await validate_stars_receipt(session, bot_id=seeded_bot.id, telegram_id=12345,
                                 invoice_payload=payment.provider_payment_id, amount=101, currency="XTR",
                                 pre_checkout_id="first")
    with pytest.raises(ValueError, match="подтверждается"):
        await validate_stars_receipt(session, bot_id=seeded_bot.id, telegram_id=12345,
                                     invoice_payload=payment.provider_payment_id, amount=101, currency="XTR",
                                     pre_checkout_id="second")
    await session.commit()
    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    receipt = SimpleNamespace(invoice_payload=payment.provider_payment_id, total_amount=101, currency="XTR",
                              telegram_payment_charge_id="tg-synthetic-1")
    message = SimpleNamespace(from_user=SimpleNamespace(id=12345), successful_payment=receipt, answer=AsyncMock())
    if outcome in {"receipt-recovery", "startup-recovery"}:
        async def stopped_before_send(self, report_id):
            """Имитирует остановку сразу после сохранения очереди PDF."""
            raise ConnectionError("worker stopped before reserving the document")

        with monkeypatch.context() as stopped:
            stopped.setattr(TelegramDeliveryService, "deliver_pending_pdf", stopped_before_send)
            with pytest.raises(ConnectionError, match="worker stopped"):
                await stars_success(message, seeded_bot.id, session)
        report = await ReportRepository(session).get_by_order(order.id)
        assert report.telegram_pdf_delivery == "pending" and payment.status == "succeeded"
        if outcome == "startup-recovery":
            await TelegramDeliveryService(session).recover_pending_pdfs()
            assert report.telegram_pdf_delivery == "simulated"
    elif outcome == "pdf-recovery":
        async def unavailable_renderer(*args, **kwargs):
            """Имитирует временный сбой при создании PDF."""
            raise RuntimeError("Chromium temporarily unavailable")

        with monkeypatch.context() as stopped:
            stopped.setattr(ReportRenderer, "render_pdf", unavailable_renderer)
            await stars_success(message, seeded_bot.id, session)
        report = await ReportRepository(session).get_by_order(order.id)
        assert payment.status == "succeeded"
        assert report.status == "pdf_failed" and report.telegram_pdf_delivery == "pending"
        saved_report = (report.id, report.content_text)
    elif outcome == "connect-recovery":
        async def connection_failed(self, **kwargs):
            """Имитирует две попытки соединения до передачи файла."""
            return TelegramDeliveryResult(ok=False, retryable_before_send=True)

        with monkeypatch.context() as stopped:
            stopped.setattr(TelegramDeliveryService, "send_document", connection_failed)
            await stars_success(message, seeded_bot.id, session)
        report = await ReportRepository(session).get_by_order(order.id)
        assert report.status == "ready" and report.telegram_pdf_delivery == "pending"
        retry_at = report.telegram_pdf_retry_at
        assert retry_at is not None
        await stars_success(message, seeded_bot.id, session)
        assert report.telegram_pdf_delivery == "pending" and report.telegram_pdf_attempt_count == 1
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=UTC)
        await TelegramDeliveryService(session).recover_pending_pdfs(now=retry_at)
    elif outcome == "generation-recovery":
        with monkeypatch.context() as stopped:
            broken = AsyncMock(side_effect=RuntimeError("Synthetic failure before saving the report text"))
            stopped.setattr(ReportGenerator, "generate", broken)
            await stars_success(message, seeded_bot.id, session)
            await stars_success(message, seeded_bot.id, session)
            broken.assert_awaited_once()
        assert payment.status == "succeeded"
        assert payment.raw_payload["stars_charge_id"] == receipt.telegram_payment_charge_id
        message.answer.assert_awaited_once()
        report = await ReportRepository(session).get_by_order(order.id)
        assert report.status == "generation_failed" and report.telegram_pdf_delivery == "pending"
        restored = await OrderReportService(session).finish_paid_report(
            order_id=order.id, bot_id=seeded_bot.id, user_id=user.id, buyer_retry=True,
        )
        assert restored.id == report.id and restored.status == "ready"
        await session.commit()
        await TelegramDeliveryService(session).deliver_pending_pdf(restored.id)
    else:
        if outcome == "unconfirmed":
            send_document = TelegramDeliveryService.send_document

            async def lose_response(self, **kwargs):
                """Имитирует принятый файл и потерю ответа от Telegram."""
                sent = await send_document(self, **kwargs)
                return replace(sent, ok=False, simulated=False, message="Telegram response timeout")

            monkeypatch.setattr(TelegramDeliveryService, "send_document", lose_response)
        await stars_success(message, seeded_bot.id, session)
    await stars_success(message, seeded_bot.id, session)
    await stars_success(message, seeded_bot.id, session)
    report = await ReportRepository(session).get_by_order(order.id)
    assert report.status == "ready"
    if focus:
        assert report.chart_data["finance_focus"]["code"] == order.finance_focus == focus
        assert report.chart_data["practice_plan"][0]["title"] == "Одна рабочая договорённость"
    else:
        assert "finance_focus" not in (report.chart_data or {})
    worksheet = report.chart_data["finance_worksheet"]
    assert worksheet["focus"] == (focus or finance_calendar_focus(report.chart_data) or "standard")
    assert [item["week"] for item in worksheet["note_templates"]] == [1, 3]
    if outcome == "pdf-recovery":
        assert (report.id, report.content_text) == saved_report
    html = Path(report.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
    assert '<body class="theme-saturn">' in html and "Рабочий лист проверки" in html
    assert worksheet["example"] in html
    if outcome == "stale-queue":
        # Другой обработчик ещё видит состояние из момента до отправки.
        set_committed_value(report, "telegram_pdf_delivery", None)
        assert await TelegramDeliveryService(session).complete_paid_report(report, first_confirmation=True) is None
        await session.refresh(report)
    assert report.telegram_pdf_delivery == ("unconfirmed" if outcome == "unconfirmed" else "simulated")
    if outcome in {"unconfirmed", "connect-recovery", "pdf-recovery", "generation-recovery"}:
        message.answer.assert_awaited_once()
        button = message.answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        assert button.web_app.url == f"https://miniapp.example/miniapp/{seeded_bot.id}?view=orders&order={order.id}"
    else:
        message.answer.assert_not_awaited()
    logs = (await session.scalars(select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated"))).all()
    assert sum(log.payload["type"] == "document" for log in logs) == 1


async def test_miniapp_solar_options_are_frozen_and_distinguish_reusable_invoices(
    session, seeded_bot, monkeypatch, tmp_path,
):
    """Проверяет подбор города, повтор счёта и расчёт из первоначального заказа."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.bot.handlers.start import start

    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "allow_live_payment_calls", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "astro_fixture_bot"
    seeded_bot.terms_url = TERMS_URL
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
        settings_encrypted=encrypt_json({"test_mode": False, "prices_xtr": {"solar_year_report": 299}}),
    ))
    flow = BotFlowService(session)
    user = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    profile = await flow.create_birth_profile(
        seeded_bot.id, user.id, BirthProfileInput("Анна", "01.01.2000", "13:00", "Амстердам"),
    )
    product = await ProductRepository(session).get_by_code(code="solar_year_report", bot_id=seeded_bot.id)
    await session.commit()
    app = create_app()
    invoice_calls = []

    class InvoiceBot:
        """Запоминает параметры счёта через заглушку Bot API."""

        def __init__(self, token):
            """Принимает тестовый токен без вызова сети."""
            assert token == TOKEN

        async def __aenter__(self):
            """Поддерживает контекст кассы."""
            return self

        async def __aexit__(self, *exc):
            """Освобождает тестовый контекст."""

        async def create_invoice_link(self, **invoice):
            """Возвращает синтетическую ссылку и фиксирует идентификатор."""
            invoice_calls.append(invoice["payload"])
            return "https://t.me/$fixture-invoice"

    monkeypatch.setattr("app.api.routes.miniapp_checkout.TelegramBot", InvoiceBot)

    async def test_session():
        """Передаёт приложению изолированную сессию."""
        yield session

    app.dependency_overrides[get_session] = test_session
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    path = f"/miniapp/{seeded_bot.id}/checkout/{product.id}"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        query = {"year": 2027, "city": "Киров", "terms_accepted_url": TERMS_URL}
        response = await client.post(path, headers=headers, json=query)
        assert response.status_code == 409 and "places" in response.json() and not invoice_calls, response.text
        assert (await session.scalars(select(Order))).all() == []
        kirov = next(place["id"] for place in response.json()["places"] if "Кировская область" in place["label"])
        query["geonames_id"] = kirov
        preview_url = f"/miniapp/{seeded_bot.id}/solar-preview"
        preview_query = {**query, "birth_profile_id": profile.id}
        assert (await client.post(preview_url, json=preview_query)).status_code == 401
        assert (await client.post(preview_url, headers={"X-Telegram-Init-Data": signed_init_data(67890)},
                                  json=preview_query)).status_code == 404
        ambiguous = await client.post(preview_url, headers=headers, json={**preview_query, "geonames_id": None})
        assert ambiguous.status_code == 409 and any(place["id"] == kirov for place in ambiguous.json()["places"])
        compared = (await client.post(preview_url, headers=headers, json=preview_query)).raise_for_status()
        assert compared.headers["cache-control"] == "private, no-store"
        preview = compared.json()
        assert preview["year"] == 2027 and len(preview["places"]) == 2
        assert [place["timezone"] for place in preview["places"]] == ["Europe/Kirov", "Europe/Amsterdam"]
        assert preview["places"][0]["local_time"] != preview["places"][1]["local_time"]
        assert preview["utc"].endswith("UTC") and not invoice_calls
        trial_url = f"/miniapp/{seeded_bot.id}/report-trial/{product.id}"
        trial_form = {key: value for key, value in preview_query.items() if key != "terms_accepted_url"}
        assert (await client.post(trial_url, json=trial_form)).status_code == 401
        assert (await client.post(trial_url, headers={"X-Telegram-Init-Data": signed_init_data(67890)},
                                  json=trial_form)).status_code == 404
        ambiguous_trial = await client.post(trial_url, headers=headers, json={**trial_form, "geonames_id": None})
        assert ambiguous_trial.status_code == 409 and any(place["id"] == kirov for place in ambiguous_trial.json()["places"])
        response = (await client.post(trial_url, headers=headers, json=trial_form)).raise_for_status()
        assert response.headers["cache-control"] == "private, no-store"
        trial = response.json()
        assert trial["solar_year"] == 2027 and "Europe/Kirov" in trial["context"][0]
        assert trial["step"]["basis"].endswith(f"дом {preview['places'][0]['sun_house']}")
        assert trial["worksheet"]["title"] == "Приоритет на квартал"
        assert [label for label, _ in trial["worksheet"]["fields"]] == [
            "Задача на квартал", "Признак результата", "Первый шаг", "Дата сверки",
        ]
        assert not invoice_calls and not (await session.scalars(select(Payment))).all()
        assert (await session.scalars(select(Order))).all() == []
        for _ in range(2):
            assert (await client.post(path, headers=headers, json=query)).is_success
        assert len(set(invoice_calls)) == 1
        assert (await client.post(path, headers=headers, json={**query, "year": 2028})).is_success
        assert len(set(invoice_calls)) == 2
        unrelated = await client.post(path, headers=headers, json={**query, "city": "Москва"})
        assert unrelated.status_code == 409 and len(invoice_calls) == 3
        invalid_focus = await client.post(path, headers=headers, json={**query, "finance_focus": "work"})
        assert invalid_focus.status_code == 409 and len(invoice_calls) == 3

    order = await session.scalar(select(Order).where(Order.birth_profile_id == profile.id).order_by(Order.id))
    assert order.solar_options["year"] == 2027 and order.solar_options["timezone"] == "Europe/Kirov"
    newer = await flow.create_birth_profile(
        seeded_bot.id, user.id, BirthProfileInput("Анна", "02.01.2000", "14:30", "Москва"),
    )
    profiles = BirthProfileRepository(session)
    assert (await profiles.get_latest_for_user(bot_id=seeded_bot.id, user_id=user.id)).id == newer.id
    assert order.birth_profile_id == profile.id
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", False)
    order.status = "paid"
    await session.commit()
    report = await ReportGenerationService(session).generate_for_order(order.id, create_pdf=True)
    assert report.status == "ready"
    stored_solar = report.chart_data["solar"]
    assert trial["step"] == report.chart_data["practice_plan"][0]
    assert preview["places"][0]["sun_house"] == stored_solar["positions"]["Солнце"]["house"]
    assert preview["places"][0]["ascendant"] == stored_solar["positions"]["Асцендент"]["sign"]
    assert preview["places"][0]["local_time"] == datetime.fromisoformat(stored_solar["local_time"]).strftime("%d.%m.%Y, %H:%M:%S")
    assert "01.01.2027 в 04:08" in report.content_text
    assert "Город для карты соляра — Киров, Кировская область, Россия" in report.content_text
    assert "Даты приведены по местному времени (Europe/Kirov)" in report.content_text
    url = f"/miniapp/{seeded_bot.id}/reports/{report.id}/solar-calendar.ics"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.get(url)).status_code == 401
        foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
        assert (await client.get(url, headers=foreign)).status_code == 404
        downloaded = (await client.get(url, headers=headers)).raise_for_status()
        assert downloaded.headers["cache-control"] == "private, no-store"
        assert downloaded.content == (await client.get(url, headers=headers)).content
        assert b"BEGIN:VEVENT" in downloaded.content
        assert downloaded.text.count("BEGIN:VEVENT") == 4
        assert all(len(line) <= 75 for line in downloaded.content.split(b"\r\n"))
        expected = [quarter["review_date"].replace("-", "") for quarter in report.chart_data["solar_reviews"]["quarters"]]
        assert [line.split(":")[1] for line in downloaded.text.splitlines() if line.startswith("DTSTART")] == expected
        assert "Анна" not in downloaded.text and "Киров" not in downloaded.text and "20000101" not in downloaded.text
        months_url = url + "?period=month"
        assert (await client.get(months_url)).status_code == 401
        assert (await client.get(months_url, headers=foreign)).status_code == 404
        months = (await client.get(months_url, headers=headers)).raise_for_status()
        assert months.headers["cache-control"] == downloaded.headers["cache-control"]
        assert "astro-ai-solar-months.ics" in months.headers["content-disposition"]
        assert months.content == (await client.get(months_url, headers=headers)).content
        assert months.text.count("BEGIN:VEVENT") == 12
        assert all(len(line) <= 75 for line in months.content.split(b"\r\n"))
        month_uris = [line.removeprefix("URL:") for line in months.text.replace("\r\n ", "").splitlines() if line.startswith("URL:")]
        assert month_uris == [f"https://t.me/astro_fixture_bot?start=solar_{report.id}_{n}" for n in range(1, 13)]
        pdf_html = Path(report.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
        assert all(f'href="{uri}"' in pdf_html for uri in month_uris)
        assert f'href="https://t.me/astro_fixture_bot?start=solar_{report.id}"' in pdf_html
        for quarter in downloaded.text.split("BEGIN:VEVENT")[1:]:
            assert quarter.split("END:VEVENT")[0] in months.text
        state = SimpleNamespace(clear=AsyncMock(), get_state=AsyncMock(return_value=None))
        for sender, raw, expected_period in (
            (12345, f"solar_{report.id}_2", 2), (12345, f"solar_{report.id}", None),
            (67890, f"solar_{report.id}_2", None), (12345, f"solar_{report.id}_13", None),
        ):
            target = SimpleNamespace(
                text=f"/start {raw}", chat=SimpleNamespace(type="private"),
                from_user=SimpleNamespace(id=sender), answer=AsyncMock(),
            )
            await start(target, state, seeded_bot.id, session)
            sent = target.answer.await_args
            if sender == 12345 and not raw.endswith("_13"):
                buttons = [button for row in sent.kwargs["reply_markup"].inline_keyboard for button in row]
                assert (f"Период {expected_period} из 12" if expected_period else "Годовой дневник") in sent.args[0]
                button = next(button for button in buttons if button.web_app)
                expected = f"https://miniapp.example/miniapp/{seeded_bot.id}?view=library&report={report.id}&section=solar-journal"
                assert button.web_app.url == expected + (f"&period={expected_period}" if expected_period else "")
            else:
                assert "дневник недоступен" in sent.args[0] and "reply_markup" not in sent.kwargs
        state.clear.assert_not_awaited()
        from app.services.reports.solar_journal import next_solar_reviews

        periods = report.chart_data["solar_months"]["periods"]
        next_day = datetime.fromisoformat(periods[1]["start_date"] + "T00:00:00+03:00")
        monkeypatch.setattr("app.api.routes.miniapp_account.next_solar_reviews", partial(next_solar_reviews, now=next_day))
        account_url = f"/miniapp/{seeded_bot.id}/account"
        cards = (await client.get(account_url, headers=headers)).raise_for_status().json()["reports"]
        card = next(item for item in cards if item["id"] == report.id)
        assert card["has_solar_reviews"] and card["has_solar_months"]
        reading_path = url.replace("solar-calendar.ics", "reading")
        reading = (await client.get(reading_path, headers=headers)).raise_for_status()
        facts = dict(reading.json()["calculation"])
        assert not reading.json()["has_live_transits"]
        assert reading.json()["report"]["profile_id"] == profile.id
        with monkeypatch.context() as live_mode:
            live_mode.setattr(settings, "astro_ephemeris_enabled", True)
            reading_with_calendar = (await client.get(reading_path, headers=headers)).raise_for_status().json()
        assert reading_with_calendar["has_live_transits"] and reading_with_calendar["report"]["profile_id"] != newer.id
        assert reading_with_calendar["version"] == reading.json()["version"]
        transit = datetime.fromisoformat(report.chart_data["transit_reference"])
        assert reading.json()["calculation_sky"] == {
            "query": f"view=sky&on={transit:%Y-%m-%d}&at=00%3A00", "is_transit": True,
        }
        assert reading_with_calendar["calculation_sky"] == reading.json()["calculation_sky"]
        assert facts["Срез транзитов"].endswith(", 00:00 UTC") and "Момент соляра" in facts
        solar_at = datetime.fromisoformat(report.chart_data["solar"]["local_time"]).astimezone(UTC)
        assert reading.json()["solar_return_sky"] == f"view=sky&on={solar_at:%Y-%m-%d}&at={solar_at:%H}%3A{solar_at:%M}"
        assert "меньше 1 угловой секунды" in facts["Долгота Солнца"]
        assert report.chart_data["solar_months"]["annual_focus"] in facts["Тема соляра"]
        assert "дома целых знаков" in facts["Карта рождения"]
        assert facts["Пояснения"] == "Пояснения и упражнения собраны из материалов Astro AI."
        assert facts["Нумерология"] == (
            "Числа рассчитаны по дате рождения. Для личного месяца учтены календарный год и месяц."
        )
        assert reading.headers["cache-control"] == "private, no-store"
        assert (await client.get(reading_path, headers=foreign)).status_code == 404
        natal, solar = reading.json()["charts"]
        assert natal["title"] == "Карта рождения" and solar["title"].startswith("Карта солнечного возвращения")
        assert natal["wheel"]["leaders"] != solar["wheel"]["leaders"]
        assert [(aspect["first"], aspect["second"], aspect["orb"]) for aspect in solar["aspects"]] == [
            (aspect["first"], aspect["second"], f"{aspect['orb']:.2f}°")
            for aspect in report.chart_data["solar"]["aspects"]
        ]
        assert card["solar_next_review"] == {
            "period": 2, "next_review_on": periods[1]["review_date"], "next_title": periods[1]["personal_month"]["theme"],
        }
        assert (await client.get(account_url, headers=foreign)).raise_for_status().json()["reports"] == []
        journal_url = url.replace("solar-calendar.ics", "solar-journal")
        archive_url = journal_url + ".txt"
        assert (await client.get(journal_url)).status_code == 401
        assert (await client.get(journal_url, headers=foreign)).status_code == 404
        journal = (await client.get(journal_url, headers=headers)).raise_for_status()
        assert journal.headers["cache-control"] == "private, no-store"
        assert (await client.get(archive_url, headers=headers)).status_code == 404
        assert len(journal.json()["periods"]) == 12 and journal.json()["count"] == 0
        quarters = journal.json()["quarters"]
        assert [quarter["periods"] for quarter in quarters] == [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]]
        assert [quarter["review_period"] for quarter in quarters] == [item["number"] for item in periods if item["quarterly"]]
        period = journal.json()["periods"][1]
        assert period["personal_month"] == report.chart_data["solar_months"]["periods"][1]["personal_month"]
        assert period["roadmap_step"] == periods[1]["roadmap_step"]
        assert journal.json()["annual_focus"] == report.chart_data["solar_months"]["annual_focus"]
        note = {"text": "На второй сверке обсудили планы.\nПовторить в пятницу.", "revision": None}
        note_path = journal_url + "/2"
        assert (await client.put(note_path, json=note, headers=foreign)).status_code == 404
        assert (await client.put(journal_url + "/13", json=note, headers=headers)).status_code == 422
        saved = (await client.put(note_path, json=note, headers=headers)).raise_for_status().json()
        assert saved["count"] == 1 and saved["periods"][1]["entry"]["text"] == note["text"]
        assert saved["review"]["recorded"] == [2]
        account = (await client.get(account_url, headers=headers)).raise_for_status()
        card = next(item for item in account.json()["reports"] if item["id"] == report.id)
        assert card["solar_next_review"]["period"] == 3
        assert note["text"] not in account.text and saved["periods"][1]["entry"]["revision"] not in account.text
        archive = (await client.get(archive_url, headers=headers)).raise_for_status()
        assert archive.headers["cache-control"] == "private, no-store"
        assert "astro-ai-solar-notes.txt" in archive.headers["content-disposition"]
        assert note["text"] in archive.text and saved["periods"][1]["entry"]["revision"] not in archive.text
        assert f"Шаг · {period['roadmap_step']['title']}" in archive.text
        assert (await client.get(archive_url)).status_code == 401
        assert (await client.get(archive_url, headers=foreign)).status_code == 404
        assert (await client.put(note_path, json=note, headers=headers)).json() == saved
        stale = await client.put(note_path, json={"text": "Устаревшее изменение", "revision": None}, headers=headers)
        assert stale.status_code == 409 and note["text"] not in stale.text
        assert (await client.get(journal_url, headers=headers)).json() == saved
        assert (await client.get(months_url, headers=headers)).content == months.content
        revision = saved["periods"][1]["entry"]["revision"]
        cleared = (await client.put(note_path, json={"text": "", "revision": revision}, headers=headers)).raise_for_status()
        assert cleared.json()["count"] == 0
        cards = (await client.get(account_url, headers=headers)).raise_for_status().json()["reports"]
        assert next(item for item in cards if item["id"] == report.id)["solar_next_review"]["period"] == 2
        assert (await client.get(archive_url, headers=headers)).status_code == 404
        (await client.put(note_path, json=note, headers=headers)).raise_for_status()
        order.status = "refunded"
        await session.commit()
        assert (await client.get(url, headers=headers)).status_code == 404
        assert (await client.get(months_url, headers=headers)).status_code == 404
        assert (await client.get(journal_url, headers=headers)).status_code == 404
        assert (await client.get(archive_url, headers=headers)).status_code == 404
        assert (await client.put(note_path, json=note, headers=headers)).status_code == 404
        cards = (await client.get(account_url, headers=headers)).raise_for_status().json()["reports"]
        assert all(item["id"] != report.id for item in cards)
        target.text = f"/start solar_{report.id}_2"
        await start(target, state, seeded_bot.id, session)
        assert "дневник недоступен" in target.answer.await_args.args[0]


@pytest.mark.parametrize("focus", [None, "transition"])
async def test_miniapp_checkout_uses_selected_child_profile(session, seeded_bot, monkeypatch, tmp_path, focus):
    """Проверяет явный выбор анкеты ребёнка и подпись документа в библиотеке."""
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock

    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "allow_live_payment_calls", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example")
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "astro_test_bot"
    seeded_bot.terms_url = TERMS_URL
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
        settings_encrypted=encrypt_json({"test_mode": False, "prices_xtr": {"child_report": 149}}),
    ))
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    other = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Мария"))
    age_ten_year = date.today().year - 10
    child = await flow.create_birth_profile(
        seeded_bot.id, owner.id, BirthProfileInput("Лиза", f"03.08.{age_ten_year}", "не знаю", "Бердск"),
    )
    adult = await flow.create_birth_profile(
        seeded_bot.id, owner.id, BirthProfileInput("Анна", "01.01.1990", "08:00", "Москва"),
    )
    other_profile = await flow.create_birth_profile(
        seeded_bot.id, other.id, BirthProfileInput("Миша", f"04.08.{age_ten_year}", "не знаю", "Бердск"),
    )
    product = await ProductRepository(session).get_by_code(code="child_report", bot_id=seeded_bot.id)
    await session.commit()
    app = create_app()
    invoice = AsyncMock(return_value="https://t.me/$fixture-invoice")

    @asynccontextmanager
    async def invoice_bot(token):
        """Подменяет сетевую выдачу ссылки на счёт."""
        assert token == TOKEN
        yield SimpleNamespace(create_invoice_link=invoice)

    async def test_session():
        """Подключает изолированную SQLite-сессию."""
        yield session

    monkeypatch.setattr("app.api.routes.miniapp_checkout.TelegramBot", invoice_bot)
    app.dependency_overrides[get_session] = test_session
    base = f"/miniapp/{seeded_bot.id}"
    path = f"{base}/checkout/{product.id}"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        account = (await client.get(base + "/account", headers=headers)).json()
        assert [item["id"] for item in account["profiles"]] == [adult.id, child.id]
        assert [item["is_child"] for item in account["profiles"]] == [False, True]
        for query, reason in (
            ({}, "Выбери, для кого"),
            ({"birth_profile_id": adult.id}, "детского отчёта"),
            ({"birth_profile_id": other_profile.id}, "Анкета недоступна"),
            ({"birth_profile_id": child.id, "cover_theme": "custom"}, "оформление PDF"),
            ({"birth_profile_id": child.id, "child_focus": "unknown"}, "ситуацию для детского разбора"),
        ):
            response = await client.post(path, headers=headers, json={**query, "terms_accepted_url": TERMS_URL})
            assert response.status_code == 409 and reason in response.json()["detail"]
        assert not invoice.await_count and not (await session.scalars(select(Order))).all()
        trial = (await client.post(f"{base}/report-trial/{product.id}", headers=headers, json={
            "birth_profile_id": child.id, "child_focus": focus,
        })).raise_for_status().json()
        response = await client.post(path, headers=headers, json={
            "birth_profile_id": child.id, "cover_theme": "nebula", "terms_accepted_url": TERMS_URL, "child_focus": focus,
        })
        assert response.is_success and invoice.await_count == 1, response.text
        order = await session.scalar(select(Order))
        assert order.birth_profile_id == child.id and order.amount == 149 and order.currency == "XTR"
        assert order.cover_theme == "nebula"
        assert order.child_focus == focus
        monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
        receipt = SimpleNamespace(
            invoice_payload=invoice.await_args.kwargs["payload"], total_amount=149, currency="XTR",
            telegram_payment_charge_id="tg-child-profile",
        )
        update = SimpleNamespace(from_user=SimpleNamespace(id=12345), successful_payment=receipt)
        for _ in range(2):
            await stars_success(update, seeded_bot.id, session)
        library = (await client.get(base + "/account", headers=headers)).json()["reports"]
        assert len(library) == 1 and library[0]["profile_name"] == "Лиза" and library[0]["ready"]
        report = await session.get(Report, library[0]["id"])
        sheet = report.chart_data["child_observations"]
        assert sheet["age_band"] == "от 6 до 11 лет"
        assert trial["step"] == report.chart_data["practice_plan"][0]
        if focus:
            assert sheet["focus_label"] == "Переход между делами"
            assert "понятный сигнал" in sheet["change"]
        else:
            assert "focus_label" not in sheet
        assert sheet["observe"] == report.chart_data["practice_plan"][0]["result"]
        assert "Семь дней записывайте по одному эпизоду" not in report.content_text
        html = Path(report.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
        assert "Лист наблюдений на неделю" in html
        assert f"https://t.me/astro_test_bot?start=plan_{report.id}_obs" in html
        practice_path = base + f"/reports/{report.id}/practice"
        plan = (await client.get(practice_path, headers=headers)).raise_for_status().json()
        assert plan["weeks"][0]["result"] == sheet["observe"]
        observations = plan["child_observations"]
        assert [label for label, _ in trial["worksheet"]["fields"]] == [
            *observations["rows"], "Решение на следующую неделю",
        ]
        assert observations.get("focus_label") == sheet.get("focus_label")
        assert all(observations[field] == sheet[field] for field in ("age_band", "situation", "change", "observe", "example"))
        assert observations["week"] == 1 and len(observations["rows"]) == 4
        comparison = observations["comparison_example"]
        reading_response = await client.get(base + f"/reports/{report.id}/reading", headers=headers)
        reading = next(item for item in reading_response.raise_for_status().json()["chapters"]
                       if item["heading"] == comparison["heading"])
        assert len(reading["entries"]) == 6
        for row, entry in zip(comparison["episodes"], reading["entries"][:4], strict=True):
            assert entry["paragraphs"] == [row["context"], row["action"]]
            assert row["context"] in html and row["action"] in html
        assert reading["entries"][-1]["paragraphs"] == [comparison["next_step"]]
        assert 'href="#child-comparison-example-title"' in html and 'href="#child-observations-title"' in html
        assert "Решение на следующую неделю" in observations["note_template"]
        review = observations["support_review"]
        assert review["activity"]["week"] == 4 and review["example"] in html
        assert plan["weeks"][2]["action"] == sheet["followup"]["trial"]["action"]
        assert plan["weeks"][3]["action"] == review["action"]
        result_path = practice_path + "/1/result"
        note = observations["note_template"].replace("Как обычно · 1 —", "Как обычно · 1 — Открыл тетрадь.")
        actor = {"X-Telegram-Init-Data": signed_init_data(user_id=67890)}
        payload = {"plan_key": plan["plan_key"], "text": note, "revision": None}
        assert (await client.get(practice_path)).status_code == 401
        assert (await client.put(result_path, json=payload, headers=actor)).status_code == 404
        response = (await client.put(result_path, json=payload, headers=headers)).raise_for_status().json()
        assert response["weeks"][0]["entry"]["text"] == note
        resumed = (await client.get(practice_path, headers=headers)).raise_for_status().json()
        assert resumed["weeks"][0]["entry"]["text"] == note and resumed["plan_key"] == plan["plan_key"]
        target = SimpleNamespace(
            text=f"/start plan_{report.id}_obs", chat=SimpleNamespace(type="private"),
            from_user=SimpleNamespace(id=12345), answer=AsyncMock(),
        )
        state = SimpleNamespace(clear=AsyncMock(), get_state=AsyncMock(return_value=None))
        await start(target, state, seeded_bot.id, session)
        button = target.answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        assert button.callback_data == f"rexercise:{report.id}:obs:start" and button.web_app is None
        state.clear.assert_not_awaited()
        target.from_user.id = 67890
        await start(target, state, seeded_bot.id, session)
        assert "Упражнение недоступно" in target.answer.await_args.args[0]
        logs = (await session.scalars(select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated"))).all()
        assert sum(log.payload["type"] == "document" for log in logs) == 1


async def test_miniapp_relationship_preserves_both_owned_charts(session, seeded_bot, monkeypatch, tmp_path):
    """Проверяет выбор пары, идентичность счёта и двукратное подтверждение оплаты."""
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock

    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "allow_live_payment_calls", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    seeded_bot.telegram_username = "astro_fixture_bot"
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.terms_url = TERMS_URL
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
        settings_encrypted=encrypt_json({"test_mode": False, "prices_xtr": {"relationship_report": 149}}),
    ))
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    other = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Мария"))
    first = await flow.create_birth_profile(
        seeded_bot.id, owner.id, BirthProfileInput("Анна", "10.07.1992", "08:45", "Новосибирск"),
    )
    partner = await flow.create_birth_profile(
        seeded_bot.id, owner.id, BirthProfileInput("Михаил", "20.11.1988", "18:05", "Москва"),
    )
    foreign = await flow.create_birth_profile(
        seeded_bot.id, other.id, BirthProfileInput("Мария", "01.01.1990", "08:00", "Москва"),
    )
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    await session.commit()
    invoice = AsyncMock(return_value="https://t.me/$fixture-pair")

    @asynccontextmanager
    async def invoice_bot(token):
        """Записывает параметры счёта без подключения Telegram API."""
        assert token == TOKEN
        yield SimpleNamespace(create_invoice_link=invoice)

    async def test_session():
        """Передаёт приложению изолированную тестовую сессию."""
        yield session

    app = create_app()
    app.dependency_overrides[get_session] = test_session
    monkeypatch.setattr("app.api.routes.miniapp_checkout.TelegramBot", invoice_bot)
    base = f"/miniapp/{seeded_bot.id}"
    address = f"{base}/checkout/{product.id}"
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        menu = (await client.get(base + "/catalog")).json()
        listing = next(item for item in menu["products"] if item["code"] == "relationship_report")
        assert listing["has_partner_option"] and listing["has_trial"]
        assert listing["date_only_sample"]["code"] == DATE_ONLY_SAMPLES["relationship_report"]
        assert listing["pair_date_only_sample"]["code"] == DATE_ONLY_SAMPLES[PAIR_SAMPLE]
        assert listing["pair_date_only_sample"]["reading"] and listing["pair_date_only_sample"]["pages"] > 1
        sample = await client.get(listing["pair_sample_pdf"])
        assert sample.status_code == 200 and sample.content.startswith(b"%PDF")
        for candidate in (first.id, foreign.id):
            result = await client.post(
                address, headers=auth, json={
                    "birth_profile_id": first.id, "partner_profile_id": candidate, "terms_accepted_url": TERMS_URL,
                },
            )
            assert result.status_code == 409
        assert invoice.await_count == 0
        request = {"birth_profile_id": first.id, "partner_profile_id": partner.id, "terms_accepted_url": TERMS_URL}
        trial_address = f"{base}/report-trial/{product.id}"
        for candidate, expected in ((first.id, 422), (foreign.id, 404)):
            refused = await client.post(trial_address, headers=auth, json={**request, "partner_profile_id": candidate})
            assert refused.status_code == expected
        trial = (await client.post(trial_address, headers=auth, json=request)).raise_for_status().json()
        assert any("Личные месяцы для двоих" in line for line in trial["context"])
        assert "Две карты" in trial["step"]["basis"] and invoice.await_count == 0
        solo_trial = (await client.post(trial_address, headers=auth, json={
            "birth_profile_id": first.id,
        })).raise_for_status().json()
        assert [heading for heading, _ in solo_trial["worksheet"]["fields"]] == ["Факт", "Реакция", "Просьба", "Отклик"]
        worksheet = trial["worksheet"]
        sample_reply = "По воскресеньям сверяем планы на неделю."
        trial_note = worksheet["note_template"].replace("Общий шаг —", f"Общий шаг — {sample_reply}")
        saved_trial = (await client.post(f"{base}/saved-trials", headers=auth, json={
            "token": trial["save_token"], "text": trial_note,
        })).raise_for_status().json()
        assert not (await session.scalars(select(Order))).all()
        for _ in range(2):
            assert (await client.post(address, headers=auth, json=request)).is_success
        order = await session.scalar(select(Order))
        assert order.birth_profile_id == first.id and order.partner_profile_id == partner.id
        _, repeated = await prepare_stars_invoice(
            session, user=owner, product=product, birth_profile_id=first.id, partner_profile_id=partner.id,
            terms_accepted_url=TERMS_URL,
        )
        assert repeated.provider_payment_id == invoice.await_args.kwargs["payload"]
        solo, _ = await prepare_stars_invoice(session, user=owner, product=product, birth_profile_id=first.id, terms_accepted_url=TERMS_URL)
        assert solo.id != order.id and solo.amount == order.amount
        monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
        receipt = SimpleNamespace(
            invoice_payload=repeated.provider_payment_id, total_amount=149, currency="XTR",
            telegram_payment_charge_id="tg-pair",
        )
        update = SimpleNamespace(from_user=SimpleNamespace(id=12345), successful_payment=receipt)
        for _ in range(2):
            await stars_success(update, seeded_bot.id, session)
        report = await ReportRepository(session).get_by_order(order.id)
        assert report.status == "ready" and report.chart_data["comparison"]["aspects"]
        assert not report.chart_data["comparison"]["partial"]
        rows = report.chart_data["comparison"]["aspects"]
        assert all(
            abs(abs((report.chart_data["natal"]["positions"][row["first"]]["longitude"]
                     - report.chart_data["partner"]["positions"][row["second"]]["longitude"] + 180) % 360 - 180)
                - row["target_degrees"]) == pytest.approx(row["orb"])
            for row in rows
        )
        html = Path(report.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
        assert "Карта второго человека" in html and "Михаил" in html
        assert report.title == "Парный отчёт об отношениях"
        practices = report.chart_data["comparison"]["practices"]
        assert len(practices) == 3 and all(item["question"] in html for item in practices)
        assert "Совместные упражнения" in html and "Отчёт использует одну анкету" not in html
        assert practices[0]["question"] in report.chart_data["practice_plan"][1]["action"]
        assert trial["step"] == report.chart_data["practice_plan"][1]
        conversation = report.chart_data["pair_conversation"]
        assert [heading for heading, _ in worksheet["fields"]] == [step["label"] for step in conversation["steps"]]
        practice_path = f"{base}/reports/{report.id}/practice"
        stored_trial = (await client.get(practice_path, headers=auth)).raise_for_status().json()["trial_note"]
        assert stored_trial["week"] == 2 and stored_trial["text"] == saved_trial["text"]
        assert stored_trial["worksheet_marker"] == conversation["note_marker"]
        assert sample_reply not in html
        assert conversation["question"] == practices[0]["question"] and conversation["basis"] == practices[0]["basis"]
        assert sum(step["minutes"] for step in conversation["steps"]) == 10
        assert "Десять минут для разговора" in html and "Дата и признак результата" in html
        numbers = report.chart_data["pair_numerology"]
        assert len(numbers["months"]) == 3 and "Числа для двоих" in html
        month = numbers["months"][1]
        period = month["period"]
        deep_link = f"reportmonth_{report.id}_{period.replace('-', '')}"
        assert f'href="https://t.me/astro_fixture_bot?start={deep_link}"' in html
        months_path = f"{base}/reports/{report.id}/months"
        other_headers = {"X-Telegram-Init-Data": signed_init_data(67890)}
        assert (await client.get(months_path)).status_code == 401
        assert (await client.get(months_path, headers=other_headers)).status_code == 404
        archive_url = months_path + ".txt"
        assert (await client.get(archive_url)).status_code == 401
        assert (await client.get(archive_url, headers=auth)).status_code == 404
        assert (await client.get(months_path, headers=auth, params={"period": "1900-01"})).status_code == 404
        journal = (await client.get(months_path, headers=auth, params={"period": period})).raise_for_status()
        assert journal.headers["cache-control"] == "private, no-store"
        year_plan = journal.json()
        assert year_plan["selected"] == period and year_plan["year_plan"]
        assert "Личные месяцы для двоих" in html and 'href="#report-number-year"' in html
        assert html.count("data-number-period=") == 12
        for planned in year_plan["periods"]:
            month_key = planned["period"]
            assert f'data-number-period="{month_key}"' in html
            card_id = f'id="report-pair-month-{month_key}"'
            assert html.count(card_id) == 1
            card = html.split(card_id, 1)[1].split("</article>", 1)[0]
            assert f'<time datetime="{planned["default_review_on"]}">' in card
            assert f'href="#report-pair-month-{month_key}"' in html
            assert f'href="https://t.me/astro_fixture_bot?start=reportmonth_{report.id}_{month_key.replace("-", "")}"' in html
            assert all(person["theme"] in html for person in planned["people"])
            assert all(not person.get("year_from_snapshot") for person in planned["people"])
            invitation = planned["pair_invitation"]
            assert date.fromisoformat(planned["review_on"]).strftime("%d.%m.%Y") in invitation
            assert all(question in invitation for question in planned["questions"])
            assert len(invitation) <= 256 and "https://" not in invitation
            if month_key.endswith("-01"):
                for person, profile in zip(planned["people"], (first, partner), strict=True):
                    birth = profile.birth_date
                    assert person["year_formula"].startswith(f"{birth.day} + {birth.month} + {month_key[:4]} = ")
                    assert person["year_formula"] in html
            for question in planned["questions"]:
                assert question in html
        assert html.count('class="report-section pair-year-practice"') == 3
        assert html.count('К обзору 12 месяцев') == 3
        assert [item["from_pdf"] for item in year_plan["periods"]] == [True] * 3 + [False] * 9
        assert year_plan["periods"][1]["questions"] == [month["first"]["question"], month["second"]["question"]]
        reading_url = f"{base}/reports/{report.id}/reading"
        assert (await client.get(reading_url, headers=other_headers)).status_code == 404
        reading = (await client.get(reading_url, headers=auth)).raise_for_status().json()
        chapters = {item["heading"]: item for item in reading["chapters"]}
        paired_exercises = chapters["Совместные упражнения"]["entries"]
        assert len(paired_exercises) == len(practices)
        for entry, saved_practice in zip(paired_exercises, practices, strict=True):
            assert entry["formula"] == saved_practice["basis"]
            assert entry["calculation_detail"].startswith("Расчётный угол ") and entry["calculation_detail"] in html
            assert entry["pair_note"]["week"] == 2 and saved_practice["review_question"] in entry["pair_note"]["note_template"]
            assert saved_practice["review_question"] in html
            assert saved_practice["question"] in entry["share_card"]
            assert saved_practice["basis"] not in entry["share_card"]
        paired_perspectives = chapters["Два взгляда на одну ситуацию"]["entries"]
        assert [person["question"] for person in paired_perspectives[0]["people"]] == [
            person["question"] for person in report.chart_data["comparison"]["perspectives"][0]["people"]
        ]
        assert reading["month_journal"] == {
            "paired": True, "periods": [row["period"] for row in year_plan["periods"]],
            "review_dates": {row["period"]: row["review_on"] for row in year_plan["periods"]},
        }
        assert not reading["has_month_plan"]
        chapter = chapters["Числа для двоих"]
        exercises = [entry for entry in chapter["entries"] if "month_period" in entry]
        assert [entry["month_period"] for entry in exercises] == [item["period"] for item in numbers["months"]]
        followups = [chapters[f"Вопросы для двоих · месяцы {start}-{start + 2}"] for start in (4, 7, 10)]
        assert all(len(section["entries"]) == 3 for section in followups)
        all_exercises = exercises + [entry for section in followups for entry in section["entries"]]
        for exercise, planned in zip(all_exercises, year_plan["periods"], strict=True):
            assert exercise["month_period"] == planned["period"]
            assert [person["question"] for person in exercise["people"]] == planned["questions"]
        original_key, final_key = chapter["key"], followups[-1]["key"]
        read_root = f"{base}/reports/{report.id}"
        assert (await client.put(f"{read_root}/reading-position/{final_key}", headers=auth)).is_success
        for key in (original_key, final_key):
            bookmarks = await client.put(f"{read_root}/reading-bookmarks/{key}", headers=auth, json={"bookmark": True})
            assert key in bookmarks.raise_for_status().json()["bookmarks"]
        assert (await client.put(f"{read_root}/reading-position/{final_key}", headers=other_headers)).status_code == 404
        continued = (await client.get(reading_url, headers=auth)).raise_for_status().json()
        assert continued["resume_chapter"] == final_key and continued["bookmarks"] == [original_key, final_key]
        first_period = year_plan["periods"][0]["period"]
        trial = year_plan["periods"][0]["birthday"]
        assert all(numbers[side]["birthday"]["practice"] in trial["step"] for side in ("first", "second"))
        assert all("birthday" not in member for member in year_plan["periods"][1:])
        birthday_link = f"https://t.me/astro_fixture_bot?start=reportmonth_{report.id}_{first_period.replace('-', '')}_bday"
        assert f'href="{birthday_link}"' in html
        birthday = next(item for item in reading["chapters"] if item["heading"] == "Как попробовать два подхода")
        assert birthday["entries"][0]["month_period"] == first_period and birthday["entries"][0]["birthday_trial"]
        assert year_plan["review"]["recorded"] == [] and year_plan["review"]["upcoming"]["period"] == first_period
        before = (await client.get(base + "/account", headers=auth)).raise_for_status().json()["reports"]
        assert before[0]["pair_next_review"] == year_plan["review"]["upcoming"]
        first_note = {"text": "На первой сверке выбрали один шаг.", "revision": None}
        first_result = (await client.put(f"{months_path}/{first_period}", headers=auth,
                                         json=first_note)).raise_for_status().json()
        assert first_result["review"]["recorded"] == [first_period]
        assert first_result["review"]["upcoming"]["period"] == period
        assert len(numbers["following_months"]) == 9
        last = numbers["following_months"][-1]["period"]
        assert last == year_plan["periods"][-1]["period"]
        last_link = f"https://t.me/astro_fixture_bot?start=reportmonth_{report.id}_{last.replace('-', '')}"
        assert f'href="{last_link}"' in html
        calendar_url = months_path + ".ics"
        assert (await client.get(calendar_url, headers=other_headers)).status_code == 404
        calendar = (await client.get(calendar_url, headers=auth)).raise_for_status()
        assert calendar.headers["cache-control"] == "private, no-store"
        assert calendar.text.count("BEGIN:VEVENT") == 12
        assert f"URL:{last_link}" in calendar.text
        assert "Михаил" not in calendar.text and "Анна" not in calendar.text
        assert all(len(line) <= 75 for line in calendar.content.split(b"\r\n"))
        future = {"text": "Запланировали совместную сверку.", "revision": None}
        saved_future = (await client.put(f"{months_path}/{last}", headers=auth, json=future)).raise_for_status().json()
        assert saved_future["periods"][-1]["entry"]["text"] == future["text"]
        assert saved_future["review"]["compared"] == [first_period, last]
        legacy = {key: value for key, value in numbers.items() if key not in {"following_months", "timezone"}}
        report.chart_data = {**report.chart_data, "pair_numerology": legacy}
        await session.flush()
        from_legacy = (await client.get(months_path, headers=auth, params={"period": last})).raise_for_status().json()
        for older, current in zip(from_legacy["periods"], saved_future["periods"], strict=True):
            assert all(older[key] == current[key] for key in ("period", "questions", "review_on", "entry", "pair_invitation"))
        older_reading = (await client.get(reading_url, headers=auth)).raise_for_status().json()
        assert older_reading["month_journal"] == reading["month_journal"]
        assert [item["key"] for item in older_reading["chapters"]] == [item["key"] for item in reading["chapters"]]
        assert older_reading["resume_chapter"] == final_key and older_reading["bookmarks"] == [original_key, final_key]
        assert (await client.get(calendar_url, headers=auth)).content == calendar.content
        legacy_snapshot = report.chart_data
        report.chart_data = {
            **{key: value for key, value in legacy_snapshot.items() if key != "pair_numerology"},
            ADDITIONAL_MONTH_PLAN: {"numbers": numbers, "paired": True},
        }
        await session.flush()
        supplemented = (await client.get(reading_url, headers=auth)).raise_for_status().json()
        assert supplemented["month_journal"] == reading["month_journal"] and not supplemented["has_month_plan"]
        assert supplemented["chapters"] == reading["chapters"]
        assert supplemented["resume_chapter"] == final_key
        report.chart_data = legacy_snapshot
        await session.flush()
        draft = {"text": "", "intention": "Проведём короткий разговор в пятницу.",
                 "review_on": f"{period}-14", "revision": None}
        saved_draft = (await client.put(f"{months_path}/{period}", headers=auth, json=draft)).raise_for_status().json()
        assert saved_draft["review"]["upcoming"]["period"] == period
        assert saved_draft["review"]["recorded"] == [first_period, last]
        monthly_note = {"text": "Сравнили два наблюдения.", "revision": saved_draft["periods"][1]["entry"]["revision"]}
        assert (await client.put(f"{months_path}/{period}", headers=other_headers, json=monthly_note)).status_code == 404
        result = (await client.put(f"{months_path}/{period}", headers=auth, json=monthly_note)).raise_for_status().json()
        assert result["periods"][1]["entry"]["text"] == monthly_note["text"]
        assert result["periods"][1]["entry"]["intention"] == draft["intention"]
        invitation = result["periods"][1]["pair_invitation"]
        assert date.fromisoformat(draft["review_on"]).strftime("%d.%m.%Y") in invitation
        assert all(secret not in invitation for secret in (draft["intention"], monthly_note["text"], "Анна", "Михаил"))
        reading_after = (await client.get(reading_url, headers=auth)).raise_for_status()
        assert reading_after.json()["month_journal"]["review_dates"][period] == draft["review_on"]
        assert reading_after.json()["version"] == older_reading["version"]
        assert reading_after.json()["resume_chapter"] == final_key
        assert draft["intention"] not in reading_after.text and monthly_note["text"] not in reading_after.text
        assert result["review"]["recorded"] == [first_period, period, last]
        assert result["review"]["compared"] == [first_period, last]
        assert (await client.put(f"{months_path}/{period}", headers=auth,
                                 json={**monthly_note, "text": "Другой черновик"})).status_code == 409
        archive = (await client.get(archive_url, headers=auth)).raise_for_status()
        assert archive.headers["content-type"] == "text/plain; charset=utf-8"
        assert archive.headers["cache-control"] == "private, no-store"
        assert archive.headers["content-disposition"].endswith('"astro-ai-report-month-notes.txt"')
        assert all(item in archive.text for item in year_plan["periods"][1]["questions"])
        assert archive.text.index(first_note["text"]) < archive.text.index(monthly_note["text"]) < archive.text.index(future["text"])
        assert "Другой черновик" not in archive.text and "Михаил" not in archive.text and "Анна" not in archive.text
        assert year_plan["periods"][2]["label"] not in archive.text
        assert (await client.get(archive_url, headers=other_headers)).status_code == 404
        state = SimpleNamespace(clear=AsyncMock(), get_state=AsyncMock(return_value=None))
        opened = SimpleNamespace(text=f"/start {deep_link}", chat=SimpleNamespace(type="private"),
                                 from_user=SimpleNamespace(id=12345), answer=AsyncMock())
        await start(opened, state, seeded_bot.id, session)
        button = opened.answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        assert button.web_app.url.endswith(f"&section=report-months&month={period}")
        state.clear.assert_not_awaited()
        assert all(numbers[key]["formula"] in html for key in ("first", "second"))
        practice_path = f"{base}/reports/{report.id}/practice"
        activity = (await client.get(practice_path, headers=auth)).raise_for_status().json()
        assert activity["pair_conversation"] == conversation
        assert activity["pair_perspectives"] == report.chart_data["comparison"]["perspectives"]
        assert activity["pair_cards"] == {entry["heading"]: entry["share_card"] for entry in paired_exercises}
        assert len(activity["pair_perspectives"]) == 3 and "Два взгляда на одну ситуацию" in html
        follow_up = activity["relationship_practice"]
        assert follow_up == report.chart_data["relationship_practice"]
        assert follow_up["activity"]["week"] == 4
        assert "Что заметил первый участник" in follow_up["activity"]["note_template"]
        assert "Что заметил второй участник" in follow_up["activity"]["note_template"]
        assert follow_up["heading"] in html and follow_up["intro"] == activity["weeks"][3]["action"]
        assert (await client.get(practice_path, headers={"X-Telegram-Init-Data": signed_init_data(67890)})).status_code == 404
        note = conversation["note_template"].replace("Мой взгляд", "Мой взгляд\nПопросила согласовать время накануне.")
        recorded = (await client.put(
            f"{practice_path}/{conversation['week']}/result", headers=auth,
            json={"plan_key": activity["plan_key"], "text": note, "revision": None},
        )).raise_for_status().json()
        assert recorded["weeks"][conversation["week"] - 1]["entry"]["text"] == note
        assert activity["weeks"][2]["title"] == "Одна проба для двоих"
        form = {"plan_key": activity["plan_key"], "text": "Договорились вместе проверить расписание.", "revision": None}
        denied = await client.put(f"{practice_path}/3/result", headers={"X-Telegram-Init-Data": signed_init_data(67890)}, json=form)
        assert denied.status_code == 404
        saved = (await client.put(f"{practice_path}/3/result", headers=auth, json=form)).raise_for_status().json()
        assert saved["weeks"][2]["entry"]["text"] == form["text"]
        library = (await client.get(base + "/account", headers=auth)).json()["reports"]
        assert len(library) == 1 and library[0]["partner_name"] == "Михаил"
        assert library[0]["has_report_months"]
        assert library[0]["pair_next_review"] == result["review"]["upcoming"]
        logs = (await session.scalars(select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated"))).all()
        assert sum(log.payload["type"] == "document" for log in logs) == 1
        paid_order = await session.get(Order, report.order_id)
        paid_order.status = "refunded"
        await session.commit()
        assert (await client.get(months_path, headers=auth)).status_code == 404
        assert (await client.get(calendar_url, headers=auth)).status_code == 404
        assert (await client.get(archive_url, headers=auth)).status_code == 404


@pytest.mark.parametrize("broken_profile", [0, 1], ids=["primary", "partner"])
async def test_pair_report_rejects_unavailable_chart_after_checkout(session, seeded_bot, broken_profile):
    """Останавливает выдачу парного PDF, если одна из закреплённых анкет перестала рассчитываться."""
    buyer = await BotFlowService(session).upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    repository = BirthProfileRepository(session)
    profiles = [
        await repository.create(
            bot_id=seeded_bot.id, user_id=buyer.id, name=name, birth_date=day,
            birth_time=time(8, 45), birth_city="Новосибирск", timezone="Asia/Novosibirsk",
        )
        for name, day in (("Анна", date(1992, 8, 14)), ("Михаил", date(1991, 5, 23)))
    ]
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    order = await OrderRepository(session).create(
        bot_id=seeded_bot.id, user_id=buyer.id, product_id=product.id, amount=Decimal(product.price),
        birth_profile_id=profiles[0].id, partner_profile_id=profiles[1].id, status="paid",
    )
    profiles[broken_profile].timezone = "Invalid/Legacy_Zone"
    await session.flush()

    report = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=True)
    assert report.status == "failed_quality_check"
    assert "Для парного разбора нужны две рассчитываемые анкеты." in report.quality_errors
    assert report.pdf_file_path is None and report.telegram_pdf_delivery is None


@pytest.mark.parametrize("method", ["sbp", "yoo_money"])
async def test_yookassa_quote_and_authoritative_status(method, monkeypatch):
    """Проверяет выбранный способ оплаты и сверку фактического статуса через API."""
    provider = YooKassaProvider()
    quote = await provider.create_payment(PaymentCreateRequest(
        bot_id=1, order_id=2, amount=Decimal("990"), currency="RUB", description="Финансы",
    ), {"test_mode": True, "payment_method": method})
    assert quote.raw_payload["request_payload"]["payment_method_data"] == {"type": method}
    monkeypatch.setattr(settings, "allow_live_payment_calls", True)
    external_id = "264e0b53-000f-5000-8000-17409ff6554a"
    requests = []

    def respond(request):
        """Отдаёт фактическое состояние заказа из имитации API ЮKassa."""
        requests.append(request)
        if request.url.path.endswith("/me"):
            return httpx.Response(200, json={"account_id": "demo-shop", "test": True, "status": "enabled"})
        return httpx.Response(200, json={
            "id": external_id, "status": "pending", "test": True, "amount": {"value": "990.00", "currency": "RUB"},
            "metadata": {"bot_id": "1", "order_id": "2", "user_id": "3"},
        })

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs))
    event = await provider.parse_webhook(
        {"event": "payment.succeeded", "object": {"id": external_id, "status": "succeeded"}},
        {}, {"shop_id": "demo-shop", "secret_key": "test-only"},
    )
    assert len(requests) == 2 and requests[0].url.path.endswith("/me")
    assert requests[1].url.path.endswith(f"/payments/{external_id}")
    assert event.status == "pending" and event.order_id == 2 and event.amount == Decimal("990")


async def test_crypto_checkout_addresses_only_testnet(monkeypatch):
    """Проверяет, что тестовый криптосчёт сверяется по API песочницы."""
    provider = CryptoPayTestnetProvider()
    request = PaymentCreateRequest(bot_id=1, order_id=2, amount=Decimal("990"), currency="RUB", description="Финансы")
    config = {"secret_key": "testnet-example"}
    disabled = await provider.create_payment(request, config)
    assert disabled.error_code == "testnet_disabled"
    monkeypatch.setattr(settings, "crypto_pay_testnet_calls", True)
    seen = []

    def respond(call):
        """Моделирует ответ на создание счёта и проверку квитанции."""
        payload = json.loads(call.content)
        assert call.url.host == "testnet-pay.crypt.bot"
        seen.append(call.url.path)
        invoice = {"invoice_id": 7, "status": "paid", "paid_asset": "JET", "currency_type": "fiat",
                   "fiat": "RUB", "amount": "990", "payload": '{"bot":1,"order":2}'}
        if call.url.path.endswith("createInvoice"):
            assert payload["accepted_assets"] == "JET" and payload["amount"] == "990"
            data = {**invoice, "web_app_invoice_url": "https://testnet-pay.crypt.bot/invoice"}
        else:
            assert payload == {"invoice_ids": "7"}
            data = {"items": [invoice]}
        return httpx.Response(200, json={"ok": True, "result": data})

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs))
    created = await provider.create_payment(request, config)
    event = await provider.check_invoice(7, config)
    assert seen == ["/api/createInvoice", "/api/getInvoices"]
    assert created.provider_payment_id == "7" and event.amount == request.amount and event.order_id == 2
