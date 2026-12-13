"""Проверяет внешнюю витрину от анкеты до выдачи оплаченного файла."""

import hashlib
import hmac
import json
import re
from html import unescape
from datetime import UTC, date, datetime, timedelta
from functools import partial
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import func, select

from app.api import trial_worksheet as trial_worksheet_routes
from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.admin_log import AdminLog
from app.models.birth_profile import BirthProfile
from app.models.bot import BotPaymentSetting
from app.models.month_note import MonthNote
from app.models.personal_year_reflection import PersonalYearReflection
from app.models.daily_practice_note import DailyPracticeNote
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.report import Report, ReportFirstStepFeedback, ReportReadingActivity, ReportReadingBookmark, ReportReadingPosition
from app.models.report_aspect_note import ReportAspectNote, ReportAspectReminder
from app.models.report_finance_note import ReportFinanceNote
from app.models.report_house_note import ReportHouseNote, ReportHouseReminder
from app.models.report_month_note import ReportMonthNote
from app.models.report_quarter_note import ReportQuarterNote
from app.models.report_practice import PracticeReminderDelivery, ReportPracticeProgress
from app.models.saved_report_trial import SavedReportTrial
from app.models.solar_journal import SolarGoalMeasurement, SolarJournalNote, SolarReminder
from app.services.reports.month_journal import report_month_end
from app.services.reports.career import CAREER_PRODUCT, CAREER_TITLE, CAREER_WEEKS, CAREER_WORKSHEET_TITLE
from app.services.reports.child_observations import child_observation_practice
from app.services.reports.practice_exercises import (
    career_exercise, child_observation_exercise, exercise_answers, render_exercise_note,
)
from app.services.reports.practice_queue import collect_practice_queue
from app.models.user import User
from app.repositories.products import ProductRepository
from app.repositories.reports import ReportRepository
from app.services.ai.report_generator import ReportGenerator
from app.services.astro.numerology import recent_day_practices
from app.services.admin.secrets import encrypt_json
from app.services.payments.base import PaymentWebhookEvent
from app.services.payments.processing import PaymentProcessingService
from app.services.payments.web_checkout import web_customer
from app.services.reports.practice_links import report_practice_link
from app.services.reports.chart_figure import chart_review

TERMS_URL = "https://shop.example/terms/v1"
DOWNLOAD_HINT = "Заказ и скачивание доступны в этом браузере."


def test_local_solar_journal_links_are_allowed_only_on_loopback(monkeypatch):
    """Проверяет ссылки тестовой витрины и ограничения адресов вне неё."""
    monkeypatch.setattr(settings, "web_shop_enabled", True)
    bot = SimpleNamespace(id=1)
    order = SimpleNamespace(id=2, amount=1199, web_payment_method="sbp")
    for environment, origin, expected in (
        ("development", "http://127.0.0.1:8016", "http://127.0.0.1:8016/shop/1/orders/2/solar-journal?period=3#solar-period-3"),
        ("development", "http://shop.example", None),
        ("production", "http://127.0.0.1:8016", None),
        ("production", "https://shop.ex\nample", None),
    ):
        monkeypatch.setattr(settings, "app_env", environment)
        monkeypatch.setattr(settings, "base_url", origin)
        link = report_practice_link(bot, order, 3)
        assert link.url is None and link.journal_period_url(3) == expected
        key = "0011223344556677"
        origin_link = expected.split("/solar-journal")[0] if expected else None
        assert link.aspect_url(key) == (f"{origin_link}?aspect={key}#aspect-{key}" if origin_link else None)
        assert link.aspect_url("../test") is None


def _field(html: str, name: str) -> str:
    """Читает значение поля магазина, в том числе многострочной даты."""
    textarea = re.search(rf'<textarea\b[^>]+name="{name}"[^>]*>(.*?)</textarea>', html, re.S)
    if textarea:
        return unescape(textarea[1])
    field = re.search(rf'name="{name}"[^>]+value="([^"]+)"', html)
    assert field
    return field[1]


@pytest.fixture
async def browser(session, monkeypatch, tmp_path):
    """Изолирует браузерные запросы, базу и выходные файлы."""
    monkeypatch.setattr(settings, "web_shop_enabled", True)
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    app = create_app()

    async def test_session():
        """Передаёт веб-маршрутам тестовую сессию."""
        yield session

    app.dependency_overrides[get_session] = test_session
    return httpx.ASGITransport(app=app)


async def _make_order(
    client: httpx.AsyncClient, session, bot_id: int, method: str, cover_theme: str | None = None,
    finance_focus: str | None = None, *, product_code: str = "finance_report",
) -> tuple[str, str]:
    """Один раз фиксирует заказ, даже если браузер повторяет форму."""
    product = await ProductRepository(session).get_by_code(code=product_code, bot_id=bot_id)
    path = f"/shop/{bot_id}/products/{product.id}"
    page = (await client.get(path)).raise_for_status().text
    csrf = _field(page, "csrf")
    form = {
        "csrf": csrf, "request_key": _field(page, "request_key"), "method": method,
        "name": "Анна", "birth_date": "10 июля 1992", "birth_time": "08:45", "birth_city": "Бердск",
    }
    if cover_theme:
        form["cover_theme"] = cover_theme
    if finance_focus:
        form["finance_focus"] = finance_focus
    if 'name="terms_accepted_url"' in page:
        form["terms_accepted_url"] = _field(page, "terms_accepted_url")
    result = await client.post(path, data=form)
    assert result.status_code == 303, result.text
    changed = dict(form)
    if cover_theme:
        changed["cover_theme"] = "mars"
    if finance_focus:
        changed["finance_focus"] = "work"
    duplicate = await client.post(path, data=changed)
    assert duplicate.status_code == 303 and duplicate.headers["location"] == result.headers["location"]
    return result.headers["location"], csrf


async def test_career_trial_to_two_saved_role_observations(session, seeded_bot, browser, monkeypatch):
    """Проверяет пробу, одну выдачу и перенос сохранённой сверки в закрытый план."""
    origin = "https://shop.example"
    monkeypatch.setattr(settings, "base_url", origin)
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    product = Product(bot_id=seeded_bot.id, code=CAREER_PRODUCT, title=CAREER_TITLE,
                      price=Decimal("100"), currency="RUB", is_active=False)
    session.add(product)
    await session.commit()
    catalog_path = f"/shop/{seeded_bot.id}"
    product_path = f"{catalog_path}/products/{product.id}"
    async with httpx.AsyncClient(transport=browser, base_url=origin) as client:
        assert (await client.get(product_path)).status_code == 404
        assert CAREER_TITLE not in (await client.get(catalog_path)).raise_for_status().text
        product.is_active = True
        await session.commit()
        page = (await client.get(product_path)).raise_for_status().text
        trial_form = {
            "csrf": _field(page, "csrf"), "request_key": _field(page, "request_key"),
            "name": "Анна", "birth_date": "10 июля 1992", "birth_time": "не знаю", "birth_city": "Бердск",
            "method": "sbp",
        }
        trial = (await client.post(product_path, data={**trial_form, "preview_trial": "1"})).raise_for_status().text
        for text in ("Две роли для сравнения", "Общий критерий и условие", "устойчивые"):
            assert text in trial
        assert _field(trial, "worksheet_token")
        assert await session.scalar(select(func.count()).select_from(Order)) == 0

        csrf = trial_form["csrf"]
        saved_trial = await client.post(product_path, data={
            **trial_form, "save_trial": "1", "trial_save_token": _field(trial, "trial_save_token"),
        })
        assert saved_trial.status_code == 303
        trial_path = saved_trial.headers["location"]
        trial_id = int(trial_path.rsplit("/", 1)[-1])
        detail = (await client.get(trial_path)).raise_for_status().text
        assert (await client.post(trial_path, data={
            "csrf": csrf, "revision": _field(detail, "revision"), "text": "Сравню две роли по одному критерию.",
        })).status_code == 303
        original = await session.get(SavedReportTrial, trial_id)
        session.add(SavedReportTrial(
            user_id=original.user_id, profile_id=original.profile_id, product_id=original.product_id,
            snapshot=original.snapshot, fingerprint="e2" * 32, revision="2a" * 16, text="Другая карьерная проба",
        ))
        await session.commit()
        checkout = (await client.get(product_path, params={"from_trial": trial_id})).raise_for_status().text
        order_form = {**trial_form, "request_key": _field(checkout, "request_key"), "from_trial": trial_id}
        started = await client.post(product_path, data=order_form)
        assert started.status_code == 303
        order_path = started.headers["location"]
        assert (await client.post(product_path, data=order_form)).headers["location"] == order_path
        order = (await session.scalars(select(Order))).one()
        assert order.source_trial_id == trial_id
        assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        for _ in range(2):
            assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        assert await session.scalar(select(func.count()).select_from(Report)) == 1
        report = await session.scalar(select(Report))
        assert report.status == "ready" and report.quality_status == "passed"
        assert report.chart_data["career_worksheet"]["title"] == CAREER_WORKSHEET_TITLE
        assert "finance_worksheet" not in report.chart_data
        assert [step["title"] for step in report.chart_data["practice_plan"]] == [step[0] for step in CAREER_WEEKS]
        assert "Меркурий ·" in report.content_text and "Сатурн ·" in report.content_text
        pdf = (await client.get(order_path + "/pdf")).raise_for_status()
        assert pdf.content.startswith(b"%PDF")
        html = Path(report.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
        assert CAREER_WORKSHEET_TITLE in html and "37 минут" in html and "42 минуты" in html

        practice_path = order_path + "/practice"
        notes = {2: "Аналитик: 37 минут. Коллега смог выбрать приоритет.",
                 3: "Наставник: 42 минуты. Коллега предложил добавить пример."}
        practice = (await client.get(practice_path)).raise_for_status().text
        assert "Сравню две роли по одному критерию." in practice and "Другая карьерная проба" not in practice
        source_url = f"{trial_path}?return_order={order.id}&return_week=1"
        source_anchor = source_url.replace("&", "&amp;") + "#trial-notes"
        assert source_anchor in practice and "Открыть исходную пробу" in practice
        source_detail = (await client.get(source_url)).raise_for_status().text
        back = f"{practice_path}?write_week=1#result-1"
        assert back in source_detail and source_anchor in source_detail
        unlinked = (await client.get(trial_path, params={"return_order": order.id + 1_000, "return_week": 1})).raise_for_status()
        assert "К неделе 1 отчёта" not in unlinked.text
        unchanged = await client.post(source_url, data={
            "csrf": csrf, "revision": _field(source_detail, "revision"), "text": "",
        })
        assert unchanged.status_code == 303
        assert unchanged.headers["location"] == f"{trial_path}?saved=1&return_order={order.id}&return_week=1#trial-notes"
        emptied = (await client.get(back)).raise_for_status().text
        assert source_anchor in emptied and "есть запись из пробы" not in emptied and "Другая карьерная проба" not in emptied
        plan_key = _field(practice, "plan_key")
        assert "/report-assets/shop-practice.js" in practice and "Вставить поля для записи" in practice
        for week, note in notes.items():
            assert f'href="{origin}{practice_path}?write_week={week}#result-{week}"' in html
            saved = await client.post(f"{practice_path}/{week}/result", data={
                "csrf": csrf, "plan_key": plan_key, "text": note,
            })
            assert saved.status_code == 303
        practice = (await client.get(practice_path, params={"compare": 1})).raise_for_status().text
        assert all(note in practice for note in notes.values())
        numbers = report.chart_data["numerology"]
        assert len(numbers["months"] + numbers["following_months"]) == 12
        period = numbers["months"][1]["period"]
        date_value, expected_day = f"15.{period[5:7]}.{period[:4]}", f"{period}-15"
        final_sheet = career_exercise(4, report.chart_data["practice_plan"][3])
        observed, step, criterion = "Памятка оказалась понятнее.", "Показать памятку новичку.", "Он назовёт первый шаг."
        week_path = f"{practice_path}/4/result"
        note = render_exercise_note(final_sheet, "", [observed, step, f"{date_value} · {criterion}"])
        assert (await client.post(week_path, data={"csrf": csrf, "plan_key": plan_key, "text": note})).status_code == 303
        monthly = f"{order_path}/months?period={period}&from_career=1"
        practice = (await client.get(practice_path)).raise_for_status().text
        assert monthly.replace("&", "&amp;") + "#report-month-career" in practice
        page = (await client.get(monthly)).raise_for_status().text
        assert 'id="report-month-career" open>' in page and observed in page and criterion in page
        reuse = _field(page.split('id="report-month-career"', 1)[1].split("</details>", 1)[0], "reuse_step")
        progress = await session.get(ReportPracticeProgress, report.id)
        revision = next(entry["revision"] for entry in progress.week_results if entry["week"] == 4)
        next_criterion = "Коллега перескажет оба действия."
        changed = render_exercise_note(final_sheet, "", [observed, step, f"{date_value} · {next_criterion}"])
        edited = await client.post(week_path, data={
            "csrf": csrf, "plan_key": plan_key, "text": changed, "revision": revision,
        })
        assert edited.status_code == 303
        month_form = f"{order_path}/months/{period}?from_career=1"
        source_fields = {"csrf": csrf, "reuse_step": reuse, "text": "Мой отдельный черновик."}
        old = await client.post(month_form, data=source_fields)
        assert old.status_code == 422 and "Мой отдельный черновик." in old.text and next_criterion in old.text
        reuse = _field(old.text.split('id="report-month-career"', 1)[1].split("</details>", 1)[0], "reuse_step")
        source_fields["reuse_step"] = reuse
        other_period = numbers["months"][0]["period"]
        wrong = await client.post(f"{order_path}/months/{other_period}", data=source_fields)
        assert wrong.status_code == 422
        conflicting_date = await client.post(month_form, data={**source_fields, "review_on": f"{period}-18"})
        assert conflicting_date.status_code == 422 and _field(conflicting_date.text, "review_on") == f"{period}-18"
        drafted = (await client.post(month_form, data=source_fields)).raise_for_status().text
        assert _field(drafted, "intention") == f"{step}\n\nПризнак результата · {next_criterion}"
        assert _field(drafted, "review_on") == expected_day and _field(drafted, "text") == "Мой отдельный черновик."
        assert await session.get(ReportMonthNote, (report.id, period)) is None
        saved_month = await client.post(month_form, data={
            "csrf": csrf, "intention": _field(drafted, "intention"), "review_on": expected_day,
        })
        assert saved_month.status_code == 303
        saved = await session.get(ReportMonthNote, (report.id, period))
        assert saved.review_on.isoformat() == expected_day and not saved.text
        assert saved.intention == _field(drafted, "intention") and observed not in saved.intention
        assert (await client.post(month_form, data=source_fields)).status_code == 409
        assert (await client.post(month_form, data={**source_fields, "revision": saved.revision})).status_code == 422
        calendar = (await client.get(order_path + "/months.ics")).raise_for_status().text
        assert calendar.count("BEGIN:VEVENT") == 12
        assert f"DTSTART;VALUE=DATE:{expected_day.replace('-', '')}" in calendar and step not in calendar
        async with httpx.AsyncClient(transport=browser, base_url=origin) as guest:
            assert (await guest.get(practice_path)).status_code == 404
            assert (await guest.get(monthly)).status_code == 404


async def test_web_sample_keeps_draft_and_downloads_the_same_trial_before_checkout(
    session, seeded_bot, browser, monkeypatch,
):
    """Проверяет перенос задачи, приватный PDF пробы и отдельную тестовую оплату."""
    origin = "https://shop.example"
    monkeypatch.setattr(settings, "base_url", origin)
    seeded_bot.terms_url = TERMS_URL
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    finance = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    relations = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    await session.commit()
    path = f"/shop/{seeded_bot.id}/products/{finance.id}"
    download = path + "/trial-worksheet.pdf"
    renderer = AsyncMock(return_value=b"%PDF-1.7\nworksheet")
    monkeypatch.setattr(trial_worksheet_routes, "render_trial_worksheet", renderer)
    async with httpx.AsyncClient(transport=browser, base_url=origin) as client:
        opened = (await client.get(path)).raise_for_status().text
        workbook_link = re.search(r'href="(/report-assets/samples/worksheets/finance_report_work_date_only\.pdf\?v=[a-f0-9]{12})"', opened)
        assert workbook_link and "Открыть рабочий лист · 1 стр." in opened
        public_workbook = (await client.get(workbook_link[1])).raise_for_status()
        assert public_workbook.headers["content-type"] == "application/pdf"
        assert public_workbook.content.startswith(b"%PDF")
        form = {"csrf": _field(opened, "csrf"), "request_key": _field(opened, "request_key"),
                "name": "Анна проба", "birth_date": "07/10/1992", "birth_time": "не знаю", "birth_city": "Бердск",
                "method": "sbp", "cover_theme": "orion", "terms_accepted_url": TERMS_URL}
        selected = (await client.post(path, data={**form, "sample_finance_focus": "work"})).raise_for_status().text
        assert "Задача из примера · Уточнить условия работы" in selected and 'value="work" selected' in selected
        for name in ("name", "birth_date", "birth_time", "birth_city", "request_key"):
            assert _field(selected, name) == form[name]
        assert 'value="orion" selected' in selected and 'value="sbp" required checked' in selected
        assert "checked" in re.search(r'<input[^>]+name="terms_accepted_url"[^>]+>', selected)[0]
        for code in ("", "unknown"):
            invalid = await client.post(path, data={**form, "sample_finance_focus": code})
            assert invalid.status_code == 422 and "Выбери задачу из примеров этой программы" in invalid.text
        trial_form = {**form, "finance_focus": "work", "preview_trial": "1"}
        ambiguous = await client.post(path, data=trial_form)
        assert ambiguous.status_code == 422 and 'value="work" selected' in ambiguous.text
        assert "Уточни дату рождения" in ambiguous.text
        trial_form["birth_date"] = "07.10.1992"
        first = (await client.post(path, data=trial_form)).raise_for_status().text
        first_proof = _field(first, "worksheet_token")
        assert "Одна рабочая договорённость" in first and "Число уточнений" in first
        assert 'id="shop-trial-worksheet-form"' in first and download in first
        other = (await client.post(path, data={**trial_form, "finance_focus": "income"})).raise_for_status().text
        assert "Одна идея и один клиент" in other
        second_proof = _field(other, "worksheet_token")
        assert first_proof != second_proof
        assert await session.scalar(select(func.count()).select_from(Order)) == 0
        assert await session.scalar(select(func.count()).select_from(BirthProfile)) == 0
        assert await session.scalar(select(func.count()).select_from(User)) == 0

        proof = {"csrf": form["csrf"], "worksheet_token": first_proof}
        assert (await client.post(download, data={**proof, "worksheet_token": first_proof + "0"})).status_code == 404
        assert (await client.post(download, data={**proof, "csrf": "invalid"})).status_code == 403
        wrong_product = f"/shop/{seeded_bot.id}/products/{relations.id}/trial-worksheet.pdf"
        assert (await client.post(wrong_product, data=proof)).status_code == 404
        async with httpx.AsyncClient(transport=browser, base_url=origin) as visitor:
            guest = (await visitor.get(path)).raise_for_status().text
            denied = await visitor.post(download, data={**proof, "csrf": _field(guest, "csrf")})
            assert denied.status_code == 404
        assert (await client.get(download)).status_code == 405
        renderer.assert_not_awaited()
        for signed, caption in ((second_proof, "Одна идея и один клиент"), (first_proof, "Одна рабочая договорённость")):
            response = (await client.post(download, data={**proof, "worksheet_token": signed})).raise_for_status()
            assert response.content.startswith(b"%PDF") and response.headers["cache-control"] == "private, no-store"
            assert "astro-ai-trial-worksheet.pdf" in response.headers["content-disposition"]
            snapshot = renderer.await_args.args[0]
            assert snapshot["trial"]["step"]["title"] == caption and snapshot["paired"] is False
            assert "Анна проба" not in str(snapshot)
        assert await session.scalar(select(func.count()).select_from(Order)) == 0
        saved_form = {**trial_form, "save_trial": "1", "trial_save_token": first_proof}
        saved_form.pop("preview_trial")
        wrong = await client.post(path, data={**saved_form, "birth_date": "08.10.1992"})
        assert wrong.status_code == 422 and "Данные изменились" in wrong.text
        assert await session.scalar(select(func.count()).select_from(SavedReportTrial)) == 0
        saved = await client.post(path, data=saved_form)
        assert saved.status_code == 303 and "/trials/" in saved.headers["location"]
        saved_path = saved.headers["location"]
        repeated = await client.post(path, data=saved_form)
        assert repeated.status_code == 303 and repeated.headers["location"] == saved_path
        trial_id = int(saved_path.rsplit("/", 1)[-1])
        saved_trial = await session.get(SavedReportTrial, trial_id)
        assert await session.scalar(select(func.count()).select_from(SavedReportTrial)) == 1
        assert await session.scalar(select(func.count()).select_from(BirthProfile)) == 1
        assert await session.scalar(select(func.count()).select_from(Order)) == 0
        original_profile = saved_trial.profile_id
        read_back = (await client.get(saved_path)).raise_for_status()
        assert "Одна рабочая договорённость" in read_back.text and "Задание личного месяца" in read_back.text
        assert read_back.headers["cache-control"] == "private, no-store"
        private_pdf = (await client.get(saved_path + "/worksheet.pdf")).raise_for_status()
        assert private_pdf.content.startswith(b"%PDF") and "Анна проба" not in str(renderer.await_args.args[0])
        notes = {"csrf": form["csrf"], "revision": _field(read_back.text, "revision"),
                 "text": "Спросила коллегу о критерии", "review_date": "2027-01-17",
                 "review_text": "Коллега назвал первый шаг", "worksheet_values": ["45,50", "0"]}
        invalid = await client.post(saved_path, data={**notes, "worksheet_values": ["45,50", "1,5"]})
        assert invalid.status_code == 422 and "Проверь поле «Число уточнений»" in invalid.text
        assert 'value="1,5"' in invalid.text
        assert (await client.post(saved_path, data=notes)).status_code == 303
        reopened = (await client.get(saved_path)).raise_for_status().text
        assert re.findall(r'name="worksheet_values"[^>]+value="([^"]*)"', reopened) == ["45.50", "0"]
        assert _field(reopened, "text") == notes["text"]
        stale = await client.post(saved_path, data={**notes, "text": "Мой черновик"})
        assert stale.status_code == 409 and "Мой черновик" in stale.text and notes["text"] in stale.text
        catalog = (await client.get(saved_path.rsplit("/trials/", 1)[0])).raise_for_status().text
        history = (await client.get(saved_path.rsplit("/", 1)[0])).raise_for_status().text
        assert "Мои пробы" in catalog and "Итог записан" in history and saved_path in history
        assert notes["text"] not in history
        async with httpx.AsyncClient(transport=browser, base_url=origin) as visitor:
            assert (await visitor.get(saved_path)).status_code == 404
            assert (await visitor.get(saved_path + "/worksheet.pdf")).status_code == 404
            assert (await visitor.get(path, params={"from_trial": trial_id})).status_code == 404
            guest_history = (await visitor.get(saved_path.rsplit("/", 1)[0])).raise_for_status().text
            assert saved_path not in guest_history
        draft = (await client.get(path, params={"from_trial": trial_id})).raise_for_status().text
        assert _field(draft, "from_trial") == str(trial_id)
        assert _field(draft, "name") == form["name"] and "value=\"work\" selected" in draft
        assert _field(draft, "request_key") != form["request_key"]
        order_form = {**form, "birth_date": trial_form["birth_date"], "finance_focus": "work", "from_trial": trial_id,
                      "request_key": _field(draft, "request_key")}
        opened_order = await client.post(path, data=order_form)
        assert opened_order.status_code == 303
        order_path = opened_order.headers["location"]
        assert (await client.post(order_path + "/pay", data={"csrf": form["csrf"]})).status_code == 303
        for _ in range(2):
            assert (await client.post(order_path + "/confirm", data={"csrf": form["csrf"]})).status_code == 303
        assert (await client.get(order_path + "/pdf")).raise_for_status().content.startswith(b"%PDF")
        order = (await session.scalars(select(Order))).one()
        report = await ReportRepository(session).get_by_order(order.id)
        assert order.birth_profile_id == original_profile
        assert order.finance_focus == "work" and report.chart_data["finance_worksheet"]["focus"] == "work"
        assert report.chart_data["practice_plan"][0]["title"] == "Одна рабочая договорённость"
        assert await session.scalar(select(func.count()).select_from(Report)) == 1
        plan_path = order_path + "/practice"
        entry_path = plan_path + "/1/result"
        plan = (await client.get(plan_path)).raise_for_status().text
        common = {"csrf": form["csrf"], "plan_key": _field(plan, "plan_key"), "text": "Заметка в полном отчёте"}
        assert "Из бесплатной пробы" in plan and notes["review_text"] in plan
        assert (await client.post(entry_path, data={**common, "trial_text_revision": "0" * 32})).status_code == 409
        draft_note = (await client.post(entry_path, data={
            **common, "trial_text_revision": _field(plan, "trial_text_revision"),
        })).raise_for_status().text
        assert "Добавлено в черновик" in draft_note
        text = _field(draft_note, "text")
        assert text == common["text"] + "\n\n" + notes["text"]
        assert await session.scalar(select(func.count()).select_from(ReportPracticeProgress)) == 0
        draft_review = (await client.post(entry_path, data={
            **common, "text": text, "trial_review_revision": _field(plan, "trial_review_revision"),
        })).raise_for_status().text
        combined = _field(draft_review, "text")
        assert combined == text + "\n\n" + notes["review_text"]
        assert (await client.post(entry_path, data={**common, "text": combined})).status_code == 303
        measured = (await client.get(plan_path + "?measurements=1")).raise_for_status().text
        assert notes["review_text"] in measured
        first_form = measured.split('id="finance-measurement-1"', 1)[1].split("</form>", 1)[0]
        measurement_path = plan_path + "/1/measurements"
        measurement = {key: _field(first_form, key) for key in ("csrf", "revision", "plan_key")}
        imported_values = {**measurement, "trial_revision": _field(first_form, "trial_revision")}
        assert (await client.post(measurement_path, data={
            **imported_values, "values": ["", ""], "trial_revision": "0" * 32,
        })).status_code == 409
        values = (await client.post(measurement_path, data={
            **imported_values, "values": ["30", ""],
        })).raise_for_status().text
        first_draft = values.split('id="finance-measurement-1"', 1)[1].split("</form>", 1)[0]
        assert re.findall(r'name="values"[^>]+value="([^"]*)"', first_draft) == ["30", "0"]
        assert "Показатели перенесены в черновик" in values
        progress = (await session.scalars(select(ReportPracticeProgress))).one()
        assert progress.week_results[0]["text"] == combined
        assert (await client.post(measurement_path, data={**measurement, "values": ["30", "0"]})).status_code == 303
        assert progress.week_results[0]["text"].startswith(combined + "\n\n")
        assert "Время работы, мин — 30\nЧисло уточнений — 0" in progress.week_results[0]["text"]
        fresh = (await client.get(path, params={"from_trial": trial_id})).raise_for_status().text
        altered = await client.post(path, data={
            **order_form, "request_key": _field(fresh, "request_key"), "birth_date": "08.10.1992",
        })
        assert altered.status_code == 303
        made = await session.scalar(select(Order).order_by(Order.id.desc()))
        assert made.birth_profile_id != original_profile


async def test_paid_finance_continues_saved_exercise_with_fresh_astronomical_dates(
    session, seeded_bot, browser, monkeypatch,
):
    """Проверяет продолжение пробы после смены автоматически рекомендованной задачи."""
    from app.services.ai import report_generator
    from app.services.reports import trial as trial_service

    class SampleDate(datetime):
        """Фиксирует дату исходной пробы."""
        @classmethod
        def now(cls, tz=None):
            """Возвращает воспроизводимое время декабрьской пробы."""
            return datetime(2026, 12, 4, 5, tzinfo=UTC).astimezone(tz)

    class PurchaseDate(datetime):
        """Фиксирует дату выпуска после смены календарного периода."""
        @classmethod
        def now(cls, tz=None):
            """Возвращает время январского выпуска."""
            return datetime(2027, 1, 3, 5, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(trial_service, "datetime", SampleDate)
    monkeypatch.setattr(report_generator, "datetime", PurchaseDate)
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    await session.commit()
    path = f"/shop/{seeded_bot.id}/products/{product.id}"
    async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as client:
        initial = (await client.get(path)).raise_for_status().text
        form = {"csrf": _field(initial, "csrf"), "request_key": _field(initial, "request_key"), "method": "sbp",
                "name": "Анна", "birth_date": "05.01.2000", "birth_time": "06:00", "birth_city": "Новосибирск"}
        preview = (await client.post(path, data={**form, "preview_trial": "1"})).raise_for_status().text
        assert "Расходы за неделю" in preview and "10.12.2026" in preview
        saved = await client.post(path, data={**form, "save_trial": "1", "trial_save_token": _field(preview, "trial_save_token")})
        assert saved.status_code == 303
        trial_path = saved.headers["location"]
        trial_id = int(trial_path.rsplit("/", 1)[-1])
        detail = (await client.get(trial_path)).raise_for_status().text
        assert (await client.post(trial_path, data={
            "csrf": form["csrf"], "revision": _field(detail, "revision"), "text": "Обед дома",
            "worksheet_values": ["350,50", "0"],
        })).status_code == 303
        monkeypatch.setattr(trial_service, "datetime", PurchaseDate)
        checkout = (await client.get(path, params={"from_trial": trial_id})).raise_for_status().text
        assert re.search(r'<option value="continue_trial"\s+selected>', checkout)
        saved_form = {**form, "request_key": _field(checkout, "request_key"), "from_trial": trial_id}
        later_preview = (await client.post(path, data={**saved_form, "preview_trial": "1", "finance_focus": ""})).raise_for_status()
        assert "Запас времени на задачу" in later_preview.text
        continued_form = {**saved_form, "finance_focus": "continue_trial"}
        resumed = (await client.post(path, data={**continued_form, "preview_trial": "1"})).raise_for_status().text
        assert "Расходы за неделю" in resumed and "Открыть сохранённую пробу" in resumed
        assert (await client.post(path, data={**continued_form, "birth_date": "06.01.2000"})).status_code == 422
        assert await session.scalar(select(func.count()).select_from(Order)) == 0
        started = await client.post(path, data=continued_form)
        assert started.status_code == 303
        order_path = started.headers["location"]
        receipt = (await client.get(order_path)).raise_for_status().text
        assert "Задача из сохранённой пробы · Расходы за неделю" in receipt
        assert (await client.post(order_path + "/pay", data={"csrf": form["csrf"]})).status_code == 303
        for _ in range(2):
            assert (await client.post(order_path + "/confirm", data={"csrf": form["csrf"]})).status_code == 303
        order = (await session.scalars(select(Order))).one()
        report = (await session.scalars(select(Report))).one()
        assert order.finance_focus is None and order.finance_trial["trial_id"] == trial_id
        assert order.source_trial_id == trial_id
        chart = report.chart_data
        assert chart["finance_calendar"]["start_date"] == "2027-01-03"
        assert chart["finance_worksheet"]["focus"] == "spending"
        assert chart["practice_plan"][0]["basis"].startswith("Сохранённая проба · Календарь 10.12.2026")
        page = (await client.get(order_path + "/practice?measurements=1")).raise_for_status().text
        calendar_page = page.split('id="finance-dates-details"', 1)[1].split("</details>", 1)[0]
        comparison_href = re.search(r'href="([^"]+)"[^>]*>Сверить угол</a>', calendar_page)
        assert comparison_href
        comparison_url = urlsplit(unescape(comparison_href[1]))
        points = parse_qs(comparison_url.query)
        first_event = chart["finance_calendar"]["events"][0]
        assert points["compare_natal"] == [first_event["natal"]]
        assert points["compare_transit"] == [first_event["transit"]]
        assert points["at"] == ["00:00"]
        first_measurement = page.split('id="finance-measurement-1"', 1)[1].split("</form>", 1)[0]
        filled = await client.post(order_path + "/practice/1/measurements", data={
            "csrf": form["csrf"], "plan_key": _field(first_measurement, "plan_key"), "values": ["", ""],
            "trial_revision": _field(first_measurement, "trial_revision"),
        })
        assert filled.status_code == 200 and "Показатели перенесены" in filled.text
        draft = filled.text.split('id="finance-measurement-1"', 1)[1].split("</form>", 1)[0]
        assert re.findall(r'name="values"[^>]+value="([^"]*)"', draft) == ["350.50", "0"]


async def test_web_trial_calendar_keeps_private_links_and_tracks_rescheduled_dates(
    session, seeded_bot, browser, monkeypatch,
):
    """Проверяет даты, версии календаря и доступ после завершения сверки."""
    origin = "https://shop.example"
    monkeypatch.setattr(settings, "base_url", origin)
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    catalog = f"/shop/{seeded_bot.id}"
    product_path = f"{catalog}/products/{product.id}"
    history = catalog + "/trials"
    batch = history + "/calendar.ics"

    async def create_trial(client, name):
        """Сохраняет показанную пробу обычной формой витрины."""
        page = (await client.get(product_path)).raise_for_status().text
        form = {
            "csrf": _field(page, "csrf"), "request_key": _field(page, "request_key"),
            "name": name, "birth_date": "10.07.1992", "birth_time": "не знаю",
            "birth_city": "Бердск", "finance_focus": "work",
        }
        preview = (await client.post(product_path, data={**form, "preview_trial": "1"})).raise_for_status().text
        saved = await client.post(product_path, data={
            **form, "save_trial": "1", "trial_save_token": _field(preview, "trial_save_token"),
        })
        assert saved.status_code == 303
        return saved.headers["location"]

    async def save_date(client, path, day, *, observation="Первое личное наблюдение", result=""):
        """Подтверждает изменения текущей версии записи."""
        page = (await client.get(path)).raise_for_status().text
        response = await client.post(path, data={
            "csrf": _field(page, "csrf"), "revision": _field(page, "revision"),
            "review_date": day, "text": observation, "review_text": result,
        })
        assert response.status_code == 303

    async with httpx.AsyncClient(transport=browser, base_url=origin) as client:
        first = await create_trial(client, "Анна Секрет")
        other = await create_trial(client, "Вера Секрет")
        single = first + "/review.ics"
        assert (await client.get(batch)).status_code == 404
        assert (await client.get(single)).status_code == 404
        await save_date(client, first, "2028-02-29")
        await save_date(client, other, "2028-03-05")
        detail = (await client.get(first)).raise_for_status()
        assert single in detail.text
        listing = (await client.get(catalog)).raise_for_status().text
        queue = listing.split('id="practice-queue-heading"', 1)[1].split("</section>", 1)[0]
        assert queue.index(first + "#trial-notes") < queue.index(other + "#trial-notes")
        assert "Первое личное наблюдение" not in queue and "29.02.2028" in queue
        assert batch in queue and batch in (await client.get(history)).raise_for_status().text
        assert "Первое личное наблюдение" in (await client.get(first + "#trial-notes")).raise_for_status().text

        event = (await client.get(single)).raise_for_status()
        lines = event.text.replace("\r\n ", "")
        uid = re.search(r"(?m)^UID:[^\r\n]+", lines)[0]
        stamp = re.search(r"(?m)^DTSTAMP:[^\r\n]+", lines)[0]
        assert event.headers["cache-control"] == "private, no-store"
        assert event.headers["content-type"].startswith("text/calendar")
        assert f"URL:{origin}{first}#trial-notes" in lines and "DTSTART;VALUE=DATE:20280229" in lines
        assert "SEQUENCE:1" in lines and "CLASS:PRIVATE" in lines
        assert all(secret not in lines for secret in ("Анна", "Вера", "Бердск", "10.07.1992", "личное наблюдение"))
        exported = (await client.get(batch)).raise_for_status().text.replace("\r\n ", "")
        assert exported.count("BEGIN:VEVENT") == 2 and uid in exported
        assert f"URL:{origin}{other}#trial-notes" in exported

        await save_date(client, first, "2028-02-29", observation="Наблюдение уточнено")
        unchanged = (await client.get(single)).raise_for_status().text
        assert stamp in unchanged and "SEQUENCE:1" in unchanged
        await save_date(client, first, "2028-03-01")
        moved = (await client.get(single)).raise_for_status().text.replace("\r\n ", "")
        assert "SEQUENCE:2" in moved and uid in moved and "DTSTART;VALUE=DATE:20280301" in moved
        async with httpx.AsyncClient(transport=browser, base_url=origin) as visitor:
            await visitor.get(history)
            assert (await visitor.get(first)).status_code == 404
            assert (await visitor.get(single)).status_code == 404
            assert (await visitor.get(batch)).status_code == 404

        await save_date(client, first, "2028-03-01", result="Коллега подтвердил")
        assert (await client.get(single)).status_code == 404
        assert uid not in (await client.get(batch)).raise_for_status().text
        await save_date(client, other, "")
        assert (await client.get(batch)).status_code == 404
        ended = (await client.get(catalog)).raise_for_status().text
        assert "К сверке пробы" not in ended and "Итог записан" in ended
        await save_date(client, first, "2028-03-01")
        reopened = (await client.get(single)).raise_for_status().text.replace("\r\n ", "")
        assert uid in reopened and "SEQUENCE:4" in reopened


async def test_web_saved_pair_resumes_both_birth_profiles(session, seeded_bot, browser):
    """Проверяет сохранение двух анкет и исторического смещения второго участника."""
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    await session.commit()
    path = f"/shop/{seeded_bot.id}/products/{product.id}"
    async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as client:
        page = (await client.get(path)).raise_for_status().text
        form = {
            "csrf": _field(page, "csrf"), "request_key": _field(page, "request_key"),
            "name": "Анна", "birth_date": "10.07.1992", "birth_time": "не знаю", "birth_city": "Бердск",
            "partner_name": "Лена", "partner_birth_date": "27.10.2019", "partner_birth_time": "02:30 UTC+01:00",
            "partner_birth_city": "Берлин",
        }
        preview = (await client.post(path, data={**form, "preview_trial": "1"})).raise_for_status().text
        paired = await client.post(path, data={
            **form, "save_trial": "1", "trial_save_token": _field(preview, "trial_save_token"),
        })
        assert paired.status_code == 303
        trial_id = int(paired.headers["location"].rsplit("/", 1)[-1])
        trial = await session.get(SavedReportTrial, trial_id)
        loaded = (await client.get(path, params={"from_trial": trial_id})).raise_for_status().text
        assert _field(loaded, "partner_name") == "Лена"
        assert _field(loaded, "partner_birth_time") == "02:30 UTC+01:00"
        purchase = await client.post(path, data={
            **form, "request_key": _field(loaded, "request_key"), "from_trial": trial_id, "method": "sbp",
        })
        assert purchase.status_code == 303
        order = (await session.scalars(select(Order))).one()
        partner = await session.get(BirthProfile, order.partner_profile_id)
        assert order.birth_profile_id == trial.profile_id and order.partner_profile_id == trial.partner_id
        assert partner.birth_utc_offset_seconds == 3600


async def test_catalog_compares_selected_programs_and_only_active_products(session, seeded_bot, browser):
    """Проверяет сравнение без анкеты, актуальные цены и оба парных примера."""
    repo = ProductRepository(session)
    finance = await repo.get_by_code(code="finance_report", bot_id=seeded_bot.id)
    relations = await repo.get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    finance.price = Decimal("613")
    await session.commit()
    async with httpx.AsyncClient(transport=browser, base_url="https://shop.test") as client:
        path = f"/shop/{seeded_bot.id}"
        request_day = datetime.now(UTC).date()
        response = await client.get(path, params={"compare_left": finance.id, "compare_right": relations.id})
        assert response.headers["cache-control"] == "private, no-store"
        assert "20 оформлений PDF" in response.text
        gallery = (await client.get("/report-assets/covers/all-covers.jpg?v=20")).raise_for_status()
        assert gallery.headers["content-type"] == "image/jpeg"
        assert (await client.get("/report-assets/covers/neptune.webp")).raise_for_status().headers["content-type"] == "image/webp"
        assert "Новосибирск и дату 05.01.2000" in response.text
        assert "Отдельный справочник помогает боту отвечать в чате" in response.text
        assert "Одна анкета, два периода «Финансов»" in response.text
        assert "22.01.2026" in response.text and "Небо на дату примера" in response.text
        moon_href = re.search(r'href="([^"]+)">Сравнить расстояние до Луны</a>', response.text)
        assert moon_href
        moon_url = urlsplit(unescape(moon_href[1]))
        moon_query = parse_qs(moon_url.query)
        first = date.fromisoformat(moon_query["on"][0])
        assert moon_url.path == f"/miniapp/{seeded_bot.id}" and moon_query["view"] == ["sky"]
        assert first in (request_day, datetime.now(UTC).date())
        assert moon_query["compare_on"] == [(first + timedelta(days=10)).isoformat()]
        assert "Дата рождения 03.05.1997" in response.text and "Дата рождения 14.08.1992" in response.text
        assert f'href="/miniapp/{seeded_bot.id}?view=sky&amp;on=2026-01-22&amp;at=03%3A30"' in response.text
        comparison_href = re.search(r'href="([^"]+)">Проверить угол Венеры в примере</a>', response.text)
        assert comparison_href
        comparison_url = urlsplit(unescape(comparison_href[1]))
        assert comparison_url.path == f"/miniapp/{seeded_bot.id}"
        assert parse_qs(comparison_url.query) == {
            "view": ["sky"], "on": ["2000-01-05"], "at": ["00:00"],
            "compare_on": ["2026-01-22"], "compare_at": ["03:30"],
            "compare_natal": ["Венера"], "compare_transit": ["Венера"],
        }
        details = response.raise_for_status().text.split('id="report-comparison" open>', 1)[1].split("</details>", 1)[0]
        titles = re.findall(r'<th[^>]+scope="col">([^<]+)</th>', details)
        assert titles == [finance.title, relations.title]
        assert "613 ₽" in details
        assert "Период расчёта" in details and "30 дней с даты расчёта" in details
        assert "12 месяцев с месяца выпуска" in details
        assert "/report-assets/samples/relationship_report.pdf" in details
        assert "/report-assets/samples/relationship_pair_report.pdf" in details
        examples = (await client.get("/report-assets/samples/reading.json")).raise_for_status().json()
        assert f"Личный · {examples['relationship_report']['page_count']} стр." in details
        assert f"Для двоих · {examples['relationship_pair_report']['page_count']} стр." in details
        response = await client.get(path, params={"compare_left": relations.id, "compare_right": relations.id})
        details = response.raise_for_status().text.split('id="report-comparison" open>', 1)[1].split("</details>", 1)[0]
        titles = re.findall(r'<th[^>]+scope="col">([^<]+)</th>', details)
        assert titles[0] == relations.title and len(set(titles)) == 2
        relations.is_active = False
        await session.commit()
        response = await client.get(path, params={"compare_left": finance.id, "compare_right": relations.id})
        details = response.raise_for_status().text.split('id="report-comparison" open>', 1)[1].split("</details>", 1)[0]
        assert f'value="{relations.id}"' not in details
        assert "/report-assets/samples/relationship_pair_report.pdf" not in details
    assert await session.scalar(select(func.count()).select_from(Order)) == 0
    assert await session.scalar(select(func.count()).select_from(User)) == 0


async def test_web_aspect_note_validates_order_and_preserves_conflicting_draft(session, seeded_bot, browser, monkeypatch):
    """Сохраняет запись из браузера заказа, в том числе с выключенным JavaScript."""
    monkeypatch.setattr(settings, "base_url", "https://shop.example")
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    await session.commit()
    async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as client:
        order_path, csrf = await _make_order(client, session, seeded_bot.id, "yoo_money")
        archive_path = order_path + "/chart-observations.txt"
        assert (await client.get(archive_path)).status_code == 404
        assert (await client.post(order_path + "/aspect-notes/" + "f" * 16, data={"csrf": csrf})).status_code == 404
        assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        order = await session.scalar(select(Order))
        report = await ReportRepository(session).get_by_order(order.id)
        aspect = chart_review(report.chart_data)[0]["aspects"][0]["key"]
        target = f"{order_path}/aspect-notes/{aspect}"
        form = {"csrf": csrf, "initial": "Сравнил время в двух похожих задачах.",
                "follow_up": "", "review_on": "2028-02-29", "revision": ""}
        assert (await client.post(target, data={**form, "csrf": "wrong"})).status_code == 403
        async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as outsider:
            assert (await outsider.post(target, data=form)).status_code == 403
            assert (await outsider.get(order_path + "?aspect=" + aspect)).status_code == 404
        saved = await client.post(target, data=form)
        assert saved.status_code == 303 and saved.headers["location"] == f"{order_path}?aspect={aspect}#aspect-{aspect}"
        catalog = f"/shop/{seeded_bot.id}"
        session.add_all([
            Order(bot_id=order.bot_id, user_id=order.user_id, product_id=order.product_id,
                  amount=order.amount, web_payment_method=order.web_payment_method)
            for _ in range(31)
        ])
        await session.commit()
        queue_link = f'href="{saved.headers["location"]}"'
        overview = (await client.get(catalog)).raise_for_status().text
        assert queue_link in overview and "К сверке аспекта" in overview
        assert f'href="{order_path}"' not in overview and form["initial"] not in overview
        calendar = catalog + "/aspect-reviews.ics"
        assert f'href="{calendar}"' in overview
        response = (await client.get(calendar, params={"order_id": order.id, "aspect": aspect})).raise_for_status()
        assert response.headers["cache-control"] == "private, no-store"
        assert response.headers["content-type"].startswith("text/calendar")
        unfolded = response.text.replace("\r\n ", "")
        assert f"URL:https://shop.example{saved.headers['location']}" in unfolded
        assert "DTSTART;VALUE=DATE:20280229" in unfolded and form["initial"] not in unfolded
        async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as outsider:
            assert queue_link not in (await outsider.get(catalog)).raise_for_status().text
            assert (await outsider.get(calendar)).status_code == 404
        page = (await client.get(saved.headers["location"])).raise_for_status().text
        assert "Мои записи по аспектам" in page and form["initial"] in page
        assert f'href="{archive_path}"' in page
        archive = (await client.get(archive_path)).raise_for_status()
        assert archive.headers["cache-control"] == "private, no-store"
        assert archive.headers["content-type"].startswith("text/plain")
        assert f"https://shop.example{saved.headers['location']}" in archive.text
        assert form["initial"] in archive.text and "Дата сверки · 29.02.2028" in archive.text
        async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as outsider:
            assert (await outsider.get(archive_path)).status_code == 404
        revision = _field(page, "revision")
        online = await client.post(target, headers={"Accept": "application/json"}, data={
            **form, "revision": revision, "follow_up": "Вторая задача заняла меньше времени.",
        })
        assert online.headers["cache-control"] == "private, no-store"
        current = online.raise_for_status().json()["aspect_note"]
        assert queue_link not in (await client.get(catalog)).raise_for_status().text
        assert (await client.get(calendar)).status_code == 404
        assert current["follow_up"] in (await client.get(archive_path)).raise_for_status().text
        conflict = await client.post(target, data={**form, "initial": "Мой текущий черновик.", "revision": revision})
        assert conflict.status_code == 409
        assert "Мой текущий черновик." in conflict.text and current["follow_up"] in conflict.text
        assert "Сохранить мой вариант" in conflict.text
        assert _field(conflict.text, "revision") == current["revision"]
        invalid = await client.post(target, headers={"Accept": "application/json"}, data={
            **form, "review_on": "2027-02-29", "revision": current["revision"],
        })
        assert invalid.status_code == 422
        order.status = "refunded"
        await session.commit()
        assert (await client.post(target, data={**form, "revision": current["revision"]})).status_code == 404
        assert (await client.get(archive_path)).status_code == 404


async def test_web_solar_preview_does_not_create_customer_or_order(session, seeded_bot, browser):
    """Сравнивает города до выбора кассы и использует тот же год в заказе."""
    product = await ProductRepository(session).get_by_code(code="solar_year_report", bot_id=seeded_bot.id)
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    await session.commit()
    url = f"/shop/{seeded_bot.id}/products/{product.id}"
    async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as client:
        page = (await client.get(url)).raise_for_status().text
        data = {
            "csrf": _field(page, "csrf"), "request_key": _field(page, "request_key"), "preview_solar": "1",
            "name": "Анна", "birth_date": "01.01.2000", "birth_time": "13:00", "birth_city": "Амстердам",
            "solar_city": "Палех, Ивановская область", "solar_year": "2028",
        }
        assert 'name="set_unknown_birth_time"' not in page
        forged = await client.post(url, data={**data, "set_unknown_birth_time": "birth_time"})
        assert forged.status_code == 422 and "нужно указать точное время рождения" in forged.text
        preview = (await client.post(url, data=data)).raise_for_status()
        assert 'id="shop-solar-preview-result"' in preview.text
        assert "Город для отчёта" in preview.text and "Город рождения" in preview.text
        assert "Солнце" in preview.text and "Europe/Moscow" in preview.text and "Europe/Amsterdam" in preview.text
        assert preview.headers["cache-control"] == "private, no-store"
        assert not (await session.scalars(select(User))).all()
        assert not (await session.scalars(select(Order))).all()
        assert not (await session.scalars(select(BirthProfile))).all()
        assert not (await session.scalars(select(Payment))).all()

        purchase = {key: value for key, value in data.items() if key != "preview_solar"}
        trial = (await client.post(url, data={**purchase, "preview_trial": "1"})).raise_for_status()
        assert 'id="shop-report-trial-result"' in trial.text and "Соляр 2028 · Палех" in trial.text
        assert "Как получились расчёты" in trial.text and "Личный год ·" in trial.text
        assert trial.text.count("Задание личного месяца") == 1
        assert "Карта соляра · Солнце" in trial.text and trial.headers["cache-control"] == "private, no-store"
        assert _field(trial.text, "solar_year") == "2028"
        assert _field(trial.text, "request_key") == purchase["request_key"]
        for model in (User, BirthProfile, Order, Payment, Report):
            assert not (await session.scalars(select(model))).all()
        saved = await client.post(url, data={
            **purchase, "save_trial": "1", "trial_save_token": _field(trial.text, "trial_save_token"),
        })
        assert saved.status_code == 303
        saved_path = saved.headers["location"]
        trial_id = int(saved_path.rsplit("/", 1)[-1])
        saved_trial = await session.get(SavedReportTrial, trial_id)
        detail = (await client.get(saved_path)).raise_for_status().text
        assert "Соляр 2028 · Палех" in detail
        resume = (await client.get(url, params={"from_trial": trial_id})).raise_for_status().text
        assert _field(resume, "solar_year") == "2028"
        result = await client.post(url, data={
            **purchase, "request_key": _field(resume, "request_key"), "from_trial": trial_id, "method": "sbp",
        })
        assert result.status_code == 303
        order, = (await session.scalars(select(Order))).all()
        assert order.birth_profile_id == saved_trial.profile_id
        assert order.solar_options["year"] == 2028 and order.solar_options["timezone"] == "Europe/Moscow"


async def test_web_solar_journal_preserves_draft_and_is_private(session, seeded_bot, browser, monkeypatch):
    """Проверяет привязку записей к оплаченному соляру и безопасное редактирование."""
    origin = "https://shop.example"
    monkeypatch.setattr(settings, "base_url", origin)
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    await session.commit()
    async with httpx.AsyncClient(transport=browser, base_url=origin) as client:
        order_path, csrf = await _make_order(client, session, seeded_bot.id, "sbp", product_code="solar_year_report")
        journal = order_path + "/solar-journal"
        note_path = journal + "/2"
        assert (await client.get(journal)).status_code == 404
        assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        for _ in range(2):
            assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        receipt = (await client.get(order_path)).raise_for_status().text
        assert "Годовой дневник" in receipt
        record = (await session.scalars(select(Report))).one()
        solar_at = datetime.fromisoformat(record.chart_data["solar"]["local_time"]).astimezone(UTC)
        query = f"view=sky&amp;on={solar_at:%Y-%m-%d}&amp;at={solar_at:%H}%3A{solar_at:%M}"
        assert f'href="/miniapp/{seeded_bot.id}?{query}&amp;compare=solar"' in receipt
        birth_at = datetime.fromisoformat(record.chart_data["natal"]["birth_utc"])
        birth_query = f"view=sky&amp;on={birth_at:%Y-%m-%d}&amp;at={birth_at:%H}%3A{birth_at:%M}"
        assert f'href="/miniapp/{seeded_bot.id}?{birth_query}&amp;compare=birth"' in receipt
        assert "Долгота Солнца" in receipt and "меньше 1 угловой секунды" in receipt
        period_start = record.chart_data["solar_months"]["periods"][1]["start_date"]
        monkeypatch.setattr("app.api.routes.web_shop_base.collect_practice_queue", partial(
            collect_practice_queue, now=datetime.fromisoformat(period_start + "T12:00:00+00:00"),
        ))
        shop = f"/shop/{seeded_bot.id}"
        period_two_link = f'{journal}?period=2#solar-period-2'
        page = (await client.get(shop)).raise_for_status()
        assert "Ближайшие сверки" in page.text and f'href="{period_two_link}"' in page.text
        assert "К годовой сверке" in page.text
        html = Path(record.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
        assert f'href="{origin}/miniapp/{seeded_bot.id}?{query}">Небо в минуту соляра</a>' in html
        assert f'href="{origin}/miniapp/{seeded_bot.id}?{birth_query}">Небо в минуту рождения</a>' in html
        calendar = (await client.get(order_path + "/solar-calendar.ics?period=month")).raise_for_status().text
        urls = [line.removeprefix("URL:") for line in calendar.replace("\r\n ", "").splitlines() if line.startswith("URL:")]
        assert urls == [f"{origin}{journal}?period={n}#solar-period-{n}" for n in range(1, 13)]
        assert all(f'href="{uri}"' in html for uri in urls)
        assert f'href="{origin}{journal}"' in html
        for quarter in range(1, 5):
            assert f'href="{origin}{journal}?quarter={quarter}#solar-quarter-{quarter}"' in html
        assert (await client.get(journal, params={"quarter": 5})).status_code == 422
        first = (await client.get(journal + "?period=2")).raise_for_status()
        assert first.text.count('name="solar-periods"') == 12
        planner = record.chart_data["solar_months"]
        assert planner["annual_focus"] in first.text
        assert f'<h3 id="solar-step-title-2">{planner["periods"][1]["roadmap_step"]["title"]}</h3>' in first.text
        assert 'id="solar-period-2" name="solar-periods" open' in first.text
        assert 'id="solar-review"' not in first.text
        assert first.text.count("data-solar-quarter=") == 4
        assert first.text.count("Сверка квартала ·") == 4
        for item in record.chart_data["solar_months"]["periods"]:
            if item["quarterly"]:
                number = item["number"]
                target = f'{origin}{journal}?period={number}#solar-period-{number}'
                assert f'href="{target}" class="solar-review-link"' in html
                assert f'data-solar-note-period="{number}"' in first.text
        assert first.headers["cache-control"] == "private, no-store"
        assert "Max-Age=15552000" in first.headers["Set-Cookie"]
        archive = journal + ".txt"
        assert (await client.get(archive)).status_code == 404
        data = {"csrf": csrf, "text": "Проверила <вариант> в течение недели.", "revision": ""}
        assert (await client.post(note_path, data={**data, "csrf": ""})).status_code == 403
        async with httpx.AsyncClient(transport=browser, base_url=origin) as other:
            assert "Ближайшие сверки" not in (await other.get(shop)).text
            assert (await other.get(journal)).status_code == 404
            assert (await other.get(journal, params={"quarter": 1})).status_code == 404
            assert (await other.post(note_path, data=data)).status_code == 403
        saved = await client.post(note_path, data=data)
        assert saved.status_code == 303 and "?period=2#solar-period-2" in saved.headers["location"]
        stored = (await session.scalars(select(SolarJournalNote))).one()
        assert stored.period == 2 and stored.text == data["text"]
        queue = (await client.get(shop)).raise_for_status().text
        assert period_two_link not in queue and f'href="{journal}?period=3#solar-period-3"' in queue
        assert stored.text not in queue and stored.revision not in queue
        latest_note = "Проверила договорённость на деле.\nПолучилось выделить время."
        latest = await client.post(journal + "/5", data={**data, "text": latest_note})
        assert latest.status_code == 303
        download = (await client.get(archive)).raise_for_status()
        assert download.headers["cache-control"] == "private, no-store"
        assert "astro-ai-solar-notes.txt" in download.headers["content-disposition"]
        assert data["text"] in download.text and latest_note in download.text and stored.revision not in download.text
        assert download.text.index("Период 2") < download.text.index("Период 5")
        quarter = (await client.get(journal, params={"quarter": 1})).raise_for_status().text
        assert 'id="solar-quarter-overview" open' in quarter
        first_quarter = quarter.split('id="solar-quarter-1"', 1)[1].split('id="solar-quarter-2"', 1)[0]
        assert 'data-solar-quarter="1" open' in first_quarter
        assert "Наблюдения за 1 из 3" in first_quarter and "Открыть наблюдение за период 2" in first_quarter
        assert "&lt;вариант&gt;" in first_quarter and latest_note not in first_quarter
        assert download.content == (await client.get(archive)).content
        async with httpx.AsyncClient(transport=browser, base_url=origin) as other:
            assert (await other.get(archive)).status_code == 404
        page = (await client.get(journal + "?period=2")).raise_for_status()
        assert "&lt;вариант&gt;" in page.text and "<вариант>" not in page.text
        assert 'id="solar-review"' in page.text and "Что изменилось между этими периодами?" in page.text
        assert latest_note in page.text
        assert stored.revision in page.text
        assert 'id="solar-review-controls"' not in page.text
        assert page.text.count("Задача из отчёта") == 2
        middle_url = journal + "/3"
        assert (await client.post(middle_url, data={**data, "text": "Проверила промежуточный результат."})).status_code == 303
        three = (await client.get(journal)).raise_for_status().text
        assert 'id="solar-review-first"' in three and 'id="solar-review-second"' in three
        assert '<option value="2" selected>' in three and '<option value="5" selected>' in three
        assert 'data-solar-comparison-period="3" hidden' in three
        assert 'data-solar-comparison-period="2">' in three and 'data-solar-comparison-period="5">' in three
        assert three.count("Задача из отчёта") == 3
        middle = await session.get(SolarJournalNote, (record.id, 3))
        assert (await client.post(middle_url, data={**data, "revision": middle.revision, "delete": True})).status_code == 303
        draft = "Свою версию нужно сравнить."
        conflict = await client.post(note_path, data={**data, "text": draft})
        assert conflict.status_code == 409 and draft in conflict.text and "Сохранённый вариант" in conflict.text
        assert (await client.post(note_path, data={**data, "revision": stored.revision, "text": "я" * 601})).status_code == 422
        removed = await client.post(note_path, data={**data, "revision": stored.revision, "delete": True})
        assert removed.status_code == 303
        assert f'href="{period_two_link}"' in (await client.get(shop)).text
        last = (await session.scalars(select(SolarJournalNote))).one()
        assert last.period == 5 and data["text"] not in (await client.get(archive)).text
        removed = await client.post(journal + "/5", data={**data, "revision": last.revision, "delete": True})
        assert removed.status_code == 303 and (await client.get(archive)).status_code == 404
        measurement = journal + "/2/measurement"
        form = {"csrf": csrf, "metric": "Минуты до черновика", "values": ["0", "2", "", ""], "revision": ""}
        assert (await client.post(measurement, data=form)).status_code == 303
        link = journal + "?period=2&measurement=1#solar-measurement-2"
        queue = (await client.get(shop)).raise_for_status()
        assert f'href="{link.replace("&", "&amp;")}"' in queue.text and "Заполнено 2 из 4" in queue.text
        assert form["metric"] not in queue.text
        opened = (await client.get(link)).raise_for_status().text
        assert 'id="solar-measurement-2" open' in opened and "Незавершённые замеры" in opened
        assert form["metric"] in opened
        async with httpx.AsyncClient(transport=browser, base_url=origin) as other:
            assert (await other.get(link)).status_code == 404
            assert "Дополнить замеры" not in (await other.get(shop)).text
        assert len((await session.scalars(select(Report))).all()) == 1
        order = await session.get(Order, record.order_id)
        order.status = "refunded"
        await session.commit()
        assert "Ближайшие сверки" not in (await client.get(shop)).text
        assert (await client.get(link)).status_code == 404


@pytest.mark.parametrize("method", ["sbp", "yoo_money"])
async def test_web_yookassa_simulation_delivers_one_pdf(session, seeded_bot, browser, method, monkeypatch):
    """Проверяет точный способ оплаты, подтверждение и приватную выдачу PDF."""
    monkeypatch.setattr(settings, "base_url", "https://shop.example")
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    await session.commit()
    async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as client:
        sample_url = "/report-assets/samples/finance_report.pdf"
        sample = await client.get(sample_url)
        assert sample.status_code == 200 and sample.content.startswith(b"%PDF")
        product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
        form_page = await client.get(f"/shop/{seeded_bot.id}/products/{product.id}")
        assert f'href="{sample_url}"' in form_page.text
        assert "Период расчёта" in form_page.text and "30 дней с даты расчёта" in form_page.text
        assert "Читать пример" in form_page.text and "Разбор источников дохода" in form_page.text
        assert "Примеры по финансовым задачам" in form_page.text
        for sample in ("finance_report_income", "finance_report_work"):
            assert f'/report-assets/samples/{sample}.pdf' in form_page.text
            assert f'/report-assets/samples/{sample}_date_only.pdf' in form_page.text
        assert "Явный интерес" in form_page.text and "Число уточнений" in form_page.text
        assert re.search(fr'href="{sample_url}\?v=[0-9a-f]{{12}}#page=[1-9][0-9]*"', form_page.text)
        assert "Фрагменты отчёта по вымышленной анкете." in form_page.text
        assert "Финансовый календарь на 30 дней" in form_page.text
        for ephemeris_enabled in (False, True):
            with monkeypatch.context() as patch:
                patch.setattr(settings, "astro_ephemeris_enabled", ephemeris_enabled)
                mode_page = await client.get(f"/shop/{seeded_bot.id}/products/{product.id}")
            assert ("Точное время рождения добавляет календарь транзитов" in mode_page.text) is ephemeris_enabled
        assert (await session.scalars(select(Order))).all() == []
        order_path, csrf = await _make_order(client, session, seeded_bot.id, method, cover_theme="orion", finance_focus="spending")
        assert (await client.get(order_path + "/pdf")).status_code == 404
        assert (await client.get(order_path + "/positions.csv")).status_code == 404
        pending = (await client.get(order_path)).raise_for_status().text
        assert DOWNLOAD_HINT not in pending
        assert 'id="order-checkout-contents"' in pending and "Рассчитаем личный календарь транзитов на 30 дней" in pending
        assert "Сравнить небо тогда и сейчас" not in pending
        assert 'class="chart-time-comparison"' not in pending
        assert "Анкета · Анна" in pending and "Вернуться к анкете" in pending
        assert await session.scalar(select(Payment)) is None
        for _ in range(2):
            assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        payment = await session.scalar(select(Payment))
        assert payment.raw_payload["request_payload"]["payment_method_data"]["type"] == method
        assert payment.raw_payload["request_payload"]["amount"] == {"value": "990.00", "currency": "RUB"}
        assert payment.raw_payload["request_payload"]["confirmation"]["return_url"].endswith(order_path)
        assert len((await session.scalars(select(Payment))).all()) == 1
        assert "Подтвердить тестовую оплату" in (await client.get(order_path)).text
        for _ in range(2):
            assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        order = await session.scalar(select(Order))
        assert len((await session.scalars(select(Order))).all()) == 1 and order.status == "completed"
        receipt = (await client.get(order_path)).raise_for_status()
        assert order.cover_theme == "orion" and "Оформление PDF · Пояс Ориона" in receipt.text
        assert 'id="order-checkout-contents"' not in receipt.text
        assert receipt.headers["cache-control"] == "private, no-store"
        assert 'id="order-chart-review"' in receipt.text and 'class="chart-review-fallback"' in receipt.text
        assert receipt.text.count('class="chart-time-comparison"') == 1
        assert 'class="chart-time-reference"' in receipt.text and "Время анкеты" in receipt.text
        assert "Аспекты из отчёта" in receipt.text and "Источник положений · Astronomy Engine" in receipt.text
        assert f'href="{order_path}/positions.csv"' in receipt.text
        positions = (await client.get(order_path + "/positions.csv")).raise_for_status()
        assert positions.headers["cache-control"] == "private, no-store"
        assert positions.headers["content-type"].startswith("text/csv")
        assert "Карта рождения" in positions.text and "Солнце" in positions.text and "Анна" not in positions.text
        async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as visitor:
            assert (await visitor.get(order_path + "/positions.csv")).status_code == 404
            assert (await visitor.get(order_path)).status_code == 404
        assert order.finance_focus == "spending"
        buyer = await session.get(User, order.user_id)
        assert buyer.telegram_id is None and buyer.web_session_digest
        report = await ReportRepository(session).get_by_order(order.id)
        calculated_at = datetime.fromisoformat(report.chart_data["calculation_reference"]["at"]).astimezone(UTC)
        comparison = re.search(r'href="([^"]+)"[^>]*>Сравнить небо тогда и сейчас</a>', receipt.text)
        assert comparison
        comparison_url = unescape(comparison[1])
        assert urlsplit(comparison_url).path == f"/miniapp/{seeded_bot.id}"
        assert parse_qs(urlsplit(comparison_url).query) == {
            "view": ["sky"], "on": [f"{calculated_at:%Y-%m-%d}"], "at": [f"{calculated_at:%H:%M}"], "compare": ["report"],
        }
        assert (await client.get(comparison_url)).status_code == 200
        assert "Анна" in report.content_text and "Бердск" in report.content_text
        assert len(report.chart_data["numerology"]["months"]) == 3
        assert report.chart_data["finance_focus"]["label"] == "Разобраться с расходами"
        assert report.chart_data["practice_plan"][0]["title"] == "Расходы за неделю"
        output = await client.get(order_path + "/pdf")
        assert output.is_success and output.content.startswith(b"%PDF")
        html = Path(report.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
        assert '<body class="theme-orion">' in html
        for page in (html, (await client.get(order_path)).raise_for_status().text):
            assert "Пояснения и упражнения собраны из материалов Astro AI." in page
            assert "Числа рассчитаны по дате рождения." in page
        assert f'href="https://shop.example{order_path}/practice"' in html
        months_path = order_path + "/months"
        assert f'href="https://shop.example{months_path}">Весь план на 12 месяцев</a>' in html
        numbers = report.chart_data["numerology"]
        last = numbers["following_months"][-1]
        first_period = numbers["months"][0]["period"]
        catalog = (await client.get(f"/shop/{seeded_bot.id}")).raise_for_status().text
        assert f'href="{months_path}?period={first_period}"' in catalog and "К личному месяцу" in catalog
        annual = (await client.get(months_path, params={"period": last["period"]})).raise_for_status().text
        assert "Продолжение личного плана" in annual and last["question"] in annual
        calendar = (await client.get(months_path + ".ics")).raise_for_status()
        assert calendar.text.count("BEGIN:VEVENT") == 12 and "astro-ai-report-months.ics" in calendar.headers["content-disposition"]
        assert "Анна" not in calendar.text
        assert f"URL:https://shop.example{months_path}?period={last['period']}" in calendar.text.replace("\r\n ", "")
        practice = (await client.get(order_path + "/practice")).raise_for_status().text
        assert all(step["title"] in html and step["title"] in practice for step in report.chart_data["practice_plan"])
        for week in range(1, 5):
            assert f'href="https://shop.example{order_path}/practice?write_week={week}#result-{week}"' in html
            assert f'id="week-{week}"' in practice
        logs = (await session.scalars(select(AdminLog).where(AdminLog.action == "payment_webhook_processed"))).all()
        assert [row.payload["duplicate"] for row in logs] == [False, True]

        if method == "sbp":
            profile = await session.get(BirthProfile, order.birth_profile_id)
            practice = recent_day_practices(profile.birth_date, profile.timezone, now=calculated_at)["days"][0]
            daily = DailyPracticeNote(birth_profile_id=profile.id, day=date.fromisoformat(practice["day"]),
                                      text="Сравнила <две> похожие задачи.", practice=practice, revision="a" * 32)
            session.add(daily)
            await session.commit()
            diary = (await client.get(months_path, params={"period": first_period})).raise_for_status()
            assert diary.headers["cache-control"] == "private, no-store"
            assert 'id="report-month-daily"' in diary.text and "Сравнила &lt;две&gt; похожие задачи." in diary.text
            date_draft = first_period + "-10"
            daily_form = {"csrf": csrf, "intention": "Мой незавершённый шаг.", "review_on": date_draft, "text": ""}
            copy_url = f"{months_path}/{first_period}"
            blocked = await client.post(copy_url, data={**daily_form, "reuse_daily": daily.revision, "text": "Мой итог."})
            assert blocked.status_code == 422 and "Мой итог." in blocked.text
            old_revision = daily.revision
            daily.revision = "b" * 32
            await session.commit()
            assert (await client.post(copy_url, data={**daily_form, "reuse_daily": old_revision})).status_code == 422
            preview = (await client.post(copy_url, data={**daily_form, "reuse_daily": daily.revision})).raise_for_status()
            assert "Из дневной практики" in preview.text and "Мой незавершённый шаг." in preview.text
            assert _field(preview.text, "review_on") == date_draft
            assert await session.get(ReportMonthNote, (report.id, first_period)) is None
            report_id, saved_text, snapshot = report.id, report.content_text, report.chart_data
            Path(report.pdf_file_path).unlink()
            await session.commit()
            missing = (await client.get(order_path)).raise_for_status().text
            assert "Собрать PDF" in missing and f'href="{order_path}/pdf"' not in missing
            assert DOWNLOAD_HINT not in missing
            assert f'href="{order_path}/practice' in missing
            assert (await client.get(order_path + "/pdf")).status_code == 404
            report.status = order.status = "pdf_failed"
            report.pdf_file_path = None
            await session.commit()
            pending_pdf = (await client.get(order_path)).raise_for_status().text
            assert f'href="{months_path}">Месяцы отчёта' in pending_pdf and "Собрать PDF" in pending_pdf
            catalog = (await client.get(f"/shop/{seeded_bot.id}")).raise_for_status().text
            assert f'href="{months_path}?period={first_period}"' in catalog
            diary = (await client.get(months_path)).raise_for_status().text
            assert "К итогам четырёх недель" not in diary
            step = "Попробую записывать расходы в конце дня."
            assert (await client.post(f"{months_path}/{first_period}", data={
                "csrf": csrf, "intention": step, "text": "",
            })).status_code == 303
            async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as visitor:
                other_shop = (await visitor.get(f"/shop/{seeded_bot.id}/products/{product.id}")).raise_for_status()
                assert (await visitor.post(order_path + "/confirm", data={"csrf": _field(other_shop.text, "csrf")})).status_code == 404
                assert (await visitor.get(months_path)).status_code == 404
            with monkeypatch.context() as patch:
                patch.setattr(ReportGenerator, "generate", None)
                assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
            output = (await client.get(order_path + "/pdf")).raise_for_status()
            assert output.content.startswith(b"%PDF") and str(report_id) in output.headers["content-disposition"]
            assert report.content_text == saved_text and report.chart_data == snapshot
            assert step in (await client.get(f"{months_path}?period={first_period}")).raise_for_status().text
            assert report.order_id == order.id and order.cover_theme == "orion"
            assert len((await session.scalars(select(Payment))).all()) == 1
            assert len((await session.scalars(select(AdminLog).where(AdminLog.action == "payment_webhook_processed"))).all()) == 2
    async with httpx.AsyncClient(transport=browser, base_url="https://shop.example") as other:
        await other.get(f"/shop/{seeded_bot.id}")
        assert (await other.get(order_path + "/pdf")).status_code == 404
        assert (await other.get(order_path + "/practice")).status_code == 404
        assert (await other.get(order_path + "/months.ics")).status_code == 404


async def test_child_observation_focus_survives_web_checkout_and_payment(session, seeded_bot, browser, monkeypatch):
    """Сохраняет выбранную ситуацию для детского PDF при повторах формы и оплаты."""
    origin = "https://shop.example"
    monkeypatch.setattr(settings, "base_url", origin)
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    product = await ProductRepository(session).get_by_code(code="child_report", bot_id=seeded_bot.id)
    await session.commit()
    path = f"/shop/{seeded_bot.id}/products/{product.id}"
    async with httpx.AsyncClient(transport=browser, base_url=origin) as client:
        page = (await client.get(path)).raise_for_status().text
        assert "Ситуация для наблюдений" in page and "Пауза после нагрузки" in page
        assert "Примеры упражнений по возрасту" in page and page.count('name="sample_child_focus"') == 15
        assert 'id="child-samples"' in page and "Как сравнить четыре эпизода" in page
        rest_pdf = "/report-assets/samples/child_report_rest_date_only.pdf"
        assert rest_pdf in page and (await client.get(rest_pdf)).raise_for_status().content.startswith(b"%PDF")
        assert "/report-assets/samples/worksheets/child_report_rest_date_only.pdf" in page
        assert "До 3 лет" in page and "От 12 до 17 лет" in page
        csrf = _field(page, "csrf")
        form = {
            "csrf": csrf, "request_key": _field(page, "request_key"), "method": "sbp",
            "name": "Анна", "birth_date": f"01.01.{date.today().year - 14}",
            "birth_time": "не знаю", "birth_city": "Бердск",
        }
        selected = (await client.post(path, data={**form, "sample_child_focus": "rest"})).raise_for_status().text
        assert 'value="rest" selected' in selected and "Ситуация из примера · Пауза после нагрузки" in selected
        assert all(_field(selected, key) == form[key] for key in ("name", "birth_date", "birth_city", "request_key"))
        wrong = await client.post(path, data={**form, "sample_finance_focus": "work"})
        assert wrong.status_code == 422
        form["child_focus"] = "rest"
        trial = (await client.post(path, data={**form, "preview_trial": "1"})).raise_for_status().text
        assert "Возраст для упражнения · от 12 до 17 лет" in trial and _field(trial, "worksheet_token")
        assert "Договоритесь об удобном времени для разговора" in trial
        assert await session.scalar(select(func.count()).select_from(Order)) == 0
        saved = await client.post(path, data={
            **form, "save_trial": "1", "trial_save_token": _field(trial, "trial_save_token"),
        })
        assert saved.status_code == 303
        detail = (await client.get(saved.headers["location"])).raise_for_status().text
        assert detail.count('name="worksheet_values"') == 5
        assert (await client.post(saved.headers["location"], data={
            "csrf": csrf, "revision": _field(detail, "revision"), "text": "Заметка взрослого",
            "worksheet_values": ["Устал после уроков", "Попросил побыть один", "", "", ""],
        })).status_code == 303
        form["from_trial"] = int(saved.headers["location"].rsplit("/", 1)[-1])
        result = await client.post(path, data=form)
        assert result.status_code == 303, result.text
        order_path = result.headers["location"]
        duplicate = await client.post(path, data={**form, "child_focus": "transition"})
        assert duplicate.status_code == 303 and duplicate.headers["location"] == order_path
        assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        for _ in range(2):
            assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        order = (await session.scalars(select(Order))).one()
        assert order.child_focus == "rest" and order.amount == product.price
        report = await ReportRepository(session).get_by_order(order.id)
        assert report.chart_data["child_observations"]["focus_label"] == "Пауза после нагрузки"
        practice_path = order_path + "/practice"
        practice = (await client.get(practice_path)).raise_for_status().text
        assert "Пауза после нагрузки" in practice
        assert 'id="child-comparison-example"' in practice
        assert "Как сравнить четыре эпизода" in practice and "Другая обстановка" in practice
        assert report.chart_data["child_observations"]["comparison_example"]["next_step"] in practice
        assert "Шаблон сверки поддержки" in practice and f"{practice_path}?write_week=4#result-4" in practice
        sheet = child_observation_exercise(child_observation_practice(report.chart_data["child_observations"]))
        first_week = practice.split('id="result-1"', 1)[1].split("</form>", 1)[0]
        entry_path = practice_path + "/1/result"
        existing = render_exercise_note(sheet, "Моя запись", ["Пауза после кружка", "", "", "", ""])
        transfer = {
            "csrf": csrf, "plan_key": _field(practice, "plan_key"),
            "trial_fields_revision": _field(first_week, "trial_fields_revision"),
        }
        broken = existing + "\n\n" + sheet.marker + "\nМой незавершённый блок"
        rejected = await client.post(entry_path, data={**transfer, "text": broken})
        assert rejected.status_code == 422 and "Мой незавершённый блок" in rejected.text
        imported = (await client.post(entry_path, data={**transfer, "text": existing})).raise_for_status().text
        draft = _field(imported.split('id="result-1"', 1)[1].split("</form>", 1)[0], "text")
        assert draft.startswith("Моя запись\n\n")
        assert exercise_answers(sheet, draft)[1] == ["Пауза после кружка", "Попросил побыть один", "", "", ""]
        assert await session.get(ReportPracticeProgress, report.id) is None
        assert (await client.post(entry_path, data={
            "csrf": csrf, "plan_key": _field(practice, "plan_key"), "text": draft,
        })).status_code == 303
        calendar_path = order_path + "/practice-calendar.ics?period=support"
        assert (await client.get(calendar_path)).status_code == 404
        step = "Пауза по выбору ребёнка"
        note = f"В обычных эпизодах —\n\nС новым условием —\n\nЧто стоит повторить — {step}\n\nДата сверки — 15.12.2026"
        saved = await client.post(practice_path + "/4/result", data={
            "csrf": csrf, "plan_key": _field(practice, "plan_key"), "text": note,
        })
        assert saved.status_code == 303
        page = (await client.get(practice_path)).raise_for_status().text
        assert 'id="child-support-review" open' in page and calendar_path in page
        calendar = (await client.get(calendar_path)).raise_for_status()
        assert "DTSTART;VALUE=DATE:20261215" in calendar.text and step not in calendar.text and "Анна" not in calendar.text
        assert f"URL:{origin}{practice_path}#child-support-review" in calendar.text.replace("\r\n ", "")
        support_link = f"{practice_path}?support=1#child-support-outcome"
        catalog = (await client.get(f"/shop/{seeded_bot.id}")).raise_for_status().text
        assert support_link in catalog
        outcome_path = practice_path + "/support-outcome"
        assert outcome_path in page
        outcome = {"csrf": csrf, "checkin_key": _field(page, "checkin_key"), "revision": "",
                   "observed": "Сам попросил минуту тишины.", "decision": "Сохраним выбор паузы."}
        assert (await client.post(outcome_path, data={**outcome, "csrf": "invalid"})).status_code == 403
        finished = await client.post(outcome_path, data=outcome)
        assert finished.status_code == 303 and finished.headers["location"] == support_link
        result_page = (await client.get(finished.headers["location"])).raise_for_status().text
        assert outcome["observed"] in result_page and outcome["decision"] in result_page
        month_link = re.search(r'href="([^"]+)"[^>]*>Продолжить в плане месяца</a>', result_page)[1].replace("&amp;", "&")
        month = (await client.get(month_link)).raise_for_status()
        assert month.headers["cache-control"] == "private, no-store"
        child_source = month.text.split('id="report-month-support" open>', 1)[1].split("</details>", 1)[0]
        assert outcome["observed"] in child_source and outcome["decision"] in child_source
        carry_token = re.search(r'name="reuse_step" value="(s[0-9a-f]{32})"', child_source)[1]
        period = re.search(r"[?&]period=([0-9]{4}-[0-9]{2})", month_link)[1]
        month_path = order_path + f"/months/{period}?from_support=1"
        carry = {"csrf": csrf, "reuse_step": carry_token, "text": "Мой черновик наблюдения.", "intention": ""}
        draft = (await client.post(month_path, data=carry)).raise_for_status().text
        assert "Шаг подставлен в черновик" in draft and carry["text"] in draft
        assert re.search(r'name="intention"[^>]*>\s*' + re.escape(outcome["decision"]), draft)
        assert await session.get(ReportMonthNote, (report.id, period)) is None
        assert (await client.post(month_path, data={**carry, "intention": "Свой готовый шаг"})).status_code == 422
        catalog = (await client.get(f"/shop/{seeded_bot.id}")).raise_for_status().text
        assert support_link not in catalog
        changed = await client.post(outcome_path, data={**outcome, "observed": "Черновик поправки."})
        assert changed.status_code == 409 and "Черновик поправки." in changed.text
        assert outcome["observed"] in changed.text
        progress = await session.get(ReportPracticeProgress, report.id)
        await session.refresh(progress)
        week = next(entry for entry in progress.week_results if entry["week"] == 4)
        moved = await client.post(practice_path + "/4/result", data={
            "csrf": csrf, "plan_key": week["plan_key"], "revision": week["revision"],
            "text": note.replace("15.12.2026", "22.12.2026"),
        })
        assert moved.status_code == 303
        assert (await client.post(month_path, data=carry)).status_code == 422
        before_repeat = (await client.get(support_link)).raise_for_status().text
        assert 'id="child-support-comparison"' in before_repeat and "Прошлая сверка того же шага" in before_repeat
        assert 'datetime="2026-12-15"' in before_repeat and outcome["observed"] in before_repeat
        second = {**outcome, "checkin_key": _field(before_repeat, "checkin_key"),
                  "observed": "Назвал удобное время."}
        assert (await client.post(outcome_path, data=second)).status_code == 303
        comparison = (await client.get(support_link)).raise_for_status().text.split('id="child-support-comparison"', 1)[1]
        within = comparison.split("</section>", 1)[0]
        assert within.index(outcome["observed"]) < within.index(second["observed"])
        assert "Две сверки одного способа" in within and 'datetime="2026-12-22"' in within
        async with httpx.AsyncClient(transport=browser, base_url=origin) as visitor:
            assert (await visitor.get(calendar_path)).status_code == 404
            assert (await visitor.get(month_link)).status_code == 404
            assert (await visitor.post(outcome_path, data=outcome)).status_code in {403, 404}
        assert (await client.get(order_path + "/pdf")).content.startswith(b"%PDF")


async def test_shop_catalog_orders_started_practices_and_excludes_unavailable_orders(session, seeded_bot, browser):
    """Проверяет порядок сверок, переход к неделе и привязку к покупателю и последней оплате."""
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    await session.commit()
    shop = f"/shop/{seeded_bot.id}"
    async with httpx.AsyncClient(transport=browser, base_url="http://local") as buyer:
        order_paths = {}
        for label in ("late", "early", "undated", "complete", "unstarted", "unpaid"):
            order_path, csrf = await _make_order(buyer, session, seeded_bot.id, "sbp")
            order_paths[label] = order_path
            if label == "unpaid":
                continue
            assert (await buyer.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
            assert (await buyer.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
            if label == "unstarted":
                continue
            plan = order_path + "/practice"
            key = _field((await buyer.get(plan)).raise_for_status().text, "plan_key")
            form = {"csrf": csrf, "plan_key": key}
            if label in {"early", "late"}:
                day = "2028-02-29" if label == "early" else "2028-04-01"
                assert (await buyer.post(plan, data={**form, "day": day})).status_code == 303
            else:
                for week in (range(1, 5) if label == "complete" else (1,)):
                    assert (await buyer.post(f"{plan}/{week}", data={**form, "completed": "true"})).status_code == 303

        async def queue_html():
            """Выделяет только список ближайших сверок на витрине."""
            page = (await buyer.get(shop)).raise_for_status()
            assert page.headers["cache-control"] == "private, no-store"
            match = re.search(r'<section class="panel practice-queue".*?</section>', page.text, re.S)
            assert match
            return match[0]

        queue = await queue_html()
        links = [order_paths[label] + f"/practice#week-{week}" for label, week in (
            ("early", 1), ("late", 1), ("undated", 2),
        )]
        positions = [queue.index(f'href="{link}"') for link in links]
        assert positions == sorted(positions) and queue.count("К упражнению</a>") == 3
        assert 'datetime="2028-03-06"' in queue and "Дата не выбрана" in queue
        for label in ("complete", "unstarted"):
            assert order_paths[label] + "/practice#week-" not in queue
            assert order_paths[label] + "/practice?finance_day=" in queue
        assert order_paths["unpaid"] + "/practice" not in queue
        early_page = (await buyer.get(order_paths["early"] + "/practice")).raise_for_status()
        scoped_link = order_paths["early"] + "/reviews"
        assert f'href="{scoped_link}"' in early_page.text
        scoped = (await buyer.get(scoped_link)).raise_for_status()
        assert scoped.headers["cache-control"] == "private, no-store"
        assert "Сверки этого отчёта" in scoped.text and f'href="{links[0]}"' in scoped.text
        assert links[1] not in scoped.text and links[2] not in scoped.text
        async with httpx.AsyncClient(transport=browser, base_url="http://local") as other:
            assert "Ближайшие сверки" not in (await other.get(shop)).text
            assert (await other.get(order_paths["early"] + "/practice")).status_code == 404
            assert (await other.get(scoped_link)).status_code == 404

        order_id = int(order_paths["early"].rsplit("/", 1)[-1])
        paid = await session.scalar(select(Payment).where(Payment.order_id == order_id))
        session.add(Payment(
            bot_id=seeded_bot.id, order_id=order_id, provider=paid.provider, provider_payment_id="new-pending",
            status="pending", created_at=paid.created_at + timedelta(seconds=1),
        ))
        await session.commit()
        assert order_paths["early"] + "/practice" not in await queue_html()
        assert (await buyer.get(order_paths["early"] + "/practice")).status_code == 404
        page = (await buyer.get(scoped_link)).raise_for_status().text
        assert "Сейчас открытых сверок по этому отчёту нет." in page and links[0] not in page


@pytest.mark.parametrize("legacy", [False, True], ids=["saved-plan", "additional-practice"])
async def test_web_practice_is_private_and_updates_paid_report_progress(session, seeded_bot, browser, legacy, monkeypatch):
    """Проходит оплату, сохранение недели, смену версии и закрытие доступа после возврата."""
    origin = "https://shop.example"
    monkeypatch.setattr(settings, "base_url", origin)
    monkeypatch.setattr("app.services.reports.finance_calendar.utc_now", lambda: datetime(2026, 12, 3, tzinfo=UTC))
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    await session.commit()
    async with httpx.AsyncClient(transport=browser, base_url=origin) as client:
        order_path, csrf = await _make_order(client, session, seeded_bot.id, "sbp")
        practice_url = order_path + "/practice"
        calendar_url = order_path + "/practice-calendar.ics"
        finance_url = calendar_url + "?period=finance"
        results_url = order_path + "/practice-results.txt"
        assert (await client.get(practice_url)).status_code == 404
        assert (await client.get(practice_url, params={"write_week": 1})).status_code == 404
        assert (await client.get(calendar_url)).status_code == 404
        assert (await client.get(finance_url)).status_code == 404
        assert (await client.get(results_url)).status_code == 404
        assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        for _ in range(2):
            assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        order = await session.scalar(select(Order))
        report = await ReportRepository(session).get_by_order(order.id)
        original = (await client.get(order_path + "/pdf")).raise_for_status().content
        if legacy:
            report.chart_data = {key: value for key, value in report.chart_data.items() if key != "practice_plan"}
            prior = report.chart_data["finance_calendar"]
            report.chart_data["finance_calendar"] = {**prior, "events": [
                {key: value for key, value in event.items() if key != "measure"} for event in prior["events"]
            ]}
            await session.commit()
        receipt = (await client.get(order_path)).raise_for_status()
        assert ("Открыть практику" if legacy else "Открыть план") in receipt.text
        open_plan = (await client.get(practice_url)).raise_for_status()
        assert open_plan.headers["cache-control"] == "private, no-store"
        assert "Итоги практики" not in open_plan.text and (await client.get(results_url)).status_code == 404
        focused = (await client.get(practice_url, params={"write_week": 2})).raise_for_status()
        assert 'id="result-2" class="practice-result" open>' in focused.text
        assert 'id="result-1" class="practice-result">' in focused.text
        assert (await client.get(practice_url, params={"write_week": 5})).status_code == 422
        assert ("Дополнительная практика для этого отчёта" in open_plan.text) == legacy
        assert "Скачать 4 даты сверки" not in open_plan.text
        assert f'href="{finance_url}"' in open_plan.text
        assert f'href="{practice_url}?finance_current=1#finance-current"' in open_plan.text
        refreshed = (await client.get(practice_url, params={"finance_current": 1})).raise_for_status()
        assert refreshed.headers["cache-control"] == "private, no-store"
        new_period = refreshed.text.split('id="finance-current"', 1)[1].split("</section>", 1)[0]
        assert "Даты PDF и прошлые замеры сохранены." in new_period
        assert "Открыть свои замеры" in new_period and "Записать наблюдение" not in new_period
        next_dates = calendar_url + "?period=finance-current&day=2026-12-03"
        assert f'href="{next_dates.replace("&", "&amp;")}"' in new_period
        new_file = (await client.get(next_dates)).raise_for_status()
        assert new_file.headers["cache-control"] == "private, no-store"
        assert "astro-ai-finance-next-30-days.ics" in new_file.headers["content-disposition"]
        assert all(value not in new_file.text for value in ("Анна", "Бердск", "Долготы"))
        past_query = {"period": "finance-current", "day": "2026-11-03"}
        past_file = (await client.get(calendar_url, params=past_query)).raise_for_status()
        past_link = next(
            line.removeprefix("URL:") for line in past_file.text.replace("\r\n ", "").splitlines()
            if line.startswith("URL:") and "finance_from=" in line
        )
        selected_id = past_link.split("#", 1)[1]
        past_page = (await client.get(past_link)).raise_for_status()
        assert "Финансовые даты периода" in past_page.text and "03.11.2026" in past_page.text
        assert f'id="{selected_id}" tabindex="-1"' in past_page.text
        selected_day = selected_id.removeprefix("finance-current-")
        note_url = f"{practice_url}/finance-current/{selected_day}"
        note_form = {"csrf": csrf, "start_on": "2026-11-03", "revision": "", "text": "Учла <новый> расход."}
        assert (await client.post(note_url, data={**note_form, "csrf": "invalid"})).status_code == 403
        assert (await client.post(note_url, data=note_form)).status_code == 303
        saved_page = (await client.get(past_link)).raise_for_status().text
        card_html = saved_page.split(f'id="{selected_id}"', 1)[1].split("</li>", 1)[0]
        assert "Учла &lt;новый&gt; расход." in card_html
        assert "Записанные итоги" in saved_page
        assert f'href="{results_url}" download>Скачать итоги (.txt)</a>' in saved_page
        archive = (await client.get(results_url)).raise_for_status()
        assert "Итоги финансового календаря" in archive.text and "Учла <новый> расход." in archive.text
        assert "Выполнено 0 из 4 недель." not in archive.text
        conflict_note = await client.post(note_url, data={**note_form, "text": "Другой вывод."})
        assert conflict_note.status_code == 409 and "Учла &lt;новый&gt; расход." in conflict_note.text
        assert "Другой вывод." in conflict_note.text and "Сохранить мой вариант" in conflict_note.text
        assert (await client.get(calendar_url, params=past_query)).content == past_file.content
        for start, day, result_note in (
            ("2027-01-01", "2027-01-10", "Цена уже включает доставку."),
            ("2027-02-03", "2027-02-25", "Использовала тот же список покупок."),
        ):
            response = await client.post(f"{practice_url}/finance-current/{day}", data={
                "start_on": start, "text": result_note, "csrf": csrf, "revision": "",
            })
            assert response.status_code == 303
        january = (await client.get(practice_url, params={
            "finance_current": 1, "finance_from": "2027-01-01", "finance_day": "2027-01-10",
        })).raise_for_status().text
        past_note = january.split('data-finance-previous-day="2027-01-10">', 1)[1].split("</details>", 1)[0]
        assert "Прошлый итог" in past_note and "Учла &lt;новый&gt; расход." in past_note
        assert "Цена уже включает доставку." not in past_note and "Что повторишь из прошлой попытки?" in past_note
        compare_query = {
            "finance_current": 1, "finance_compare": "Расходы",
            "finance_first": selected_day, "finance_second": "2027-01-10",
        }
        compared_page = (await client.get(practice_url, params=compare_query)).raise_for_status().text
        finance_comparison = compared_page.split('id="finance-note-compare"', 1)[1].split("</section>", 1)[0]
        assert "Учла &lt;новый&gt; расход." in finance_comparison and "Цена уже включает доставку." in finance_comparison
        assert "Использовала тот же список покупок." not in finance_comparison
        assert finance_comparison.index(f'data-finance-compare-date="{selected_day}"') < finance_comparison.index(
            'data-finance-compare-date="2027-01-10"',
        )
        date_revision = _field(card_html, "revision")
        assert (await client.post(note_url, data={**note_form, "revision": date_revision, "text": ""})).status_code == 303
        absent = (await client.get(practice_url, params=compare_query)).raise_for_status().text
        assert "Для сравнения нужны два сохранённых итога" in absent
        assert "Учла &lt;новый&gt; расход." not in (await client.get(past_link)).text
        assert "Учла <новый> расход." not in (await client.get(results_url)).raise_for_status().text
        missing_event = (await client.get(practice_url, params={
            "finance_current": 1, "finance_from": "2026-11-03", "finance_day": "2027-03-01",
        })).raise_for_status()
        assert "Упражнение с этой датой недоступно." in missing_event.text
        finance_file = (await client.get(finance_url)).raise_for_status()
        assert finance_file.headers["cache-control"] == "private, no-store"
        published = report.chart_data["finance_calendar"]["events"]
        assert published
        assert open_plan.text.count("Записать наблюдение</button>") == len(published)
        assert 'id="finance-dates-details"' in open_plan.text and "v=practice-comparison" in open_plan.text
        assert [line for line in finance_file.text.splitlines() if line.startswith("DTSTART")] == [
            "DTSTART;VALUE=DATE:" + event["local_date"].replace("-", "") for event in published
        ]
        unfolded = finance_file.text.replace("\r\n ", "").replace(r"\,", ",")
        assert all(event["question"] in unfolded for event in published)
        source_html = Path(report.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
        for week in (1, 2, 3, 4):
            assert f'href="{origin}{practice_url}?write_week={week}#result-{week}"' in source_html
        assert 'href="#report-practice-week-1"' in source_html and "К записи первой недели" in source_html
        for event in published:
            day = event["local_date"]
            href = f"{practice_url}?finance_day={day}#finance-date-{day}"
            assert f"URL:https://shop.example{href}" in unfolded
            assert f'href="https://shop.example{href}"' in source_html
            target = (await client.get(practice_url, params={"finance_day": day})).raise_for_status().text
            assert 'id="finance-dates-details" open' in target and f'id="finance-date-{day}"' in target
            assert "Долготы ·" in target and "Долготы ·" in source_html
        fake_date = (await client.get(practice_url, params={"finance_day": "2100-01-01"})).raise_for_status().text
        assert 'id="finance-dates-details" open' not in fake_date
        assert ("Запишите" in unfolded or "Подсчитайте" in unfolded or "Сравните" in unfolded) != legacy
        assert (await client.get(calendar_url)).status_code == 404
        key = _field(open_plan.text, "plan_key")
        assert await session.get(ReportPracticeProgress, report.id) is None

        async with httpx.AsyncClient(transport=browser, base_url=origin) as other:
            foreign = (await other.get(f"/shop/{seeded_bot.id}/products/{order.product_id}")).raise_for_status()
            foreign_form = {"csrf": _field(foreign.text, "csrf"), "plan_key": key, "completed": "true"}
            assert (await other.get(practice_url)).status_code == 404
            assert (await other.get(practice_url, params={"write_week": 2})).status_code == 404
            assert (await other.get(calendar_url)).status_code == 404
            assert (await other.get(finance_url)).status_code == 404
            assert (await other.get(next_dates)).status_code == 404
            assert (await other.get(past_link)).status_code == 404
            assert (await other.get(practice_url, params=compare_query)).status_code == 404
            assert (await other.post(note_url, data={**note_form, "csrf": foreign_form["csrf"]})).status_code == 404
            assert (await other.get(practice_url, params={"finance_current": 1})).status_code == 404
            assert (await other.get(results_url)).status_code == 404
            assert (await other.post(practice_url + "/1", data=foreign_form)).status_code == 404
            assert (await other.post(practice_url + "/1/result", data={**foreign_form, "text": "Чужая запись"})).status_code == 404

        form = {"csrf": csrf, "plan_key": key}
        entry_url = practice_url + "/1/result"
        draft = {**form, "text": "Проверка <b>заняла 5 минут</b>"}
        assert (await client.post(entry_url, data={**draft, "csrf": "invalid"})).status_code == 403
        saved = await client.post(entry_url, data=draft)
        assert saved.status_code == 303 and saved.headers["location"] == practice_url + "#result-1"
        tracked = await session.get(ReportPracticeProgress, report.id)
        assert tracked.first_activity_at is not None and tracked.week_return_at is None
        content = (await client.get(practice_url)).raise_for_status().text
        assert "Проверка &lt;b&gt;заняла 5 минут&lt;/b&gt;" in content
        previous = content.split('id="previous-result-2">', 1)[1].split("</details>", 1)[0]
        assert "Предыдущая запись · неделя 1" in previous and "пригодится сейчас" in previous
        assert "Проверка &lt;b&gt;заняла 5 минут&lt;/b&gt;" in previous
        assert "Итоги практики" in content and f'href="{results_url}"' in content
        assert "Сравнить недели" not in content
        assert "Запланировать повтор" in content
        repeat = (await client.get(calendar_url, params={
            "period": "repeat", "day": "2028-03-20", "week": 1, "plan_key": key,
        })).raise_for_status()
        assert repeat.text.count("BEGIN:VEVENT") == 1
        assert f"URL:{origin}{practice_url}#week-1" in repeat.text.replace("\r\n ", "")
        assert "DTSTART;VALUE=DATE:20280320" in repeat.text and draft["text"] not in repeat.text
        repeat_form = {**form, "action": "schedule", "week": 1, "day": "2028-03-20"}
        repeat_route = practice_url + "/repeat"
        assert (await client.post(repeat_route, data={**repeat_form, "csrf": "invalid"})).status_code == 403
        scheduled = await client.post(repeat_route, data=repeat_form)
        assert scheduled.status_code == 303 and scheduled.headers["location"].endswith("?repeat=1#practice-repeat")
        panel = (await client.get(scheduled.headers["location"])).raise_for_status().text
        assert "Первый результат" in panel and "Сохранить результат повтора" in panel
        tracked_repeat = tracked.repeat_reviews[0]
        fixed_url = f"{practice_url}?repeat_id={tracked_repeat['repeat_id']}#practice-repeat"
        scheduled_calendar = (await client.get(calendar_url, params={
            "period": "repeat", "day": tracked_repeat["day"], "week": 1, "plan_key": key,
        })).raise_for_status().text.replace("\r\n ", "")
        assert f"URL:{origin}{fixed_url}" in scheduled_calendar and "SEQUENCE:0" in scheduled_calendar
        uid = next(line for line in scheduled_calendar.splitlines() if line.startswith("UID:"))
        linked = (await client.get(fixed_url)).raise_for_status().text
        assert 'id="practice-repeat-result"' in linked and "Первый результат" in linked
        async with httpx.AsyncClient(transport=browser, base_url=origin) as other:
            assert (await other.get(fixed_url)).status_code == 404
        moved = await client.post(repeat_route, data={
            **repeat_form, "day": "2028-03-21", "revision": tracked_repeat["revision"],
            "repeat_link_id": tracked_repeat["repeat_id"],
        })
        assert moved.status_code == 303 and moved.headers["location"] == fixed_url
        moved_calendar = (await client.get(calendar_url, params={
            "period": "repeat", "day": "2028-03-21", "week": 1, "plan_key": key,
        })).raise_for_status().text.replace("\r\n ", "")
        assert uid in moved_calendar and "SEQUENCE:1" in moved_calendar
        assert "DTSTART;VALUE=DATE:20280321" in moved_calendar and f"URL:{origin}{fixed_url}" in moved_calendar
        assert "21.03.2028" in (await client.get(fixed_url)).raise_for_status().text
        revision = tracked.week_results[0]["revision"]
        edited = "Правка. Проверка заняла 5 минут, вечерняя запись."
        assert (await client.post(entry_url, data={**draft, "revision": revision, "text": edited})).status_code == 303
        tracked_repeat = tracked.repeat_reviews[0]
        result = "Проверил второй раз, стало понятнее."
        outcome = await client.post(repeat_route, data={
            **form, "action": "finish", "revision": tracked_repeat["revision"], "result": result,
            "repeat_link_id": tracked_repeat["repeat_id"],
        })
        assert outcome.status_code == 303 and outcome.headers["location"] == fixed_url
        history = (await client.get(fixed_url)).raise_for_status().text
        assert "История повторов" in history and result in history
        assert 'id="practice-repeat-result"' not in history
        comparison = history.split("<summary>История повторов</summary>", 1)[1].split("</details>", 1)[0]
        assert "Проверка &lt;b&gt;заняла 5 минут&lt;/b&gt;" in comparison and "вечерняя запись" not in comparison
        text_file = (await client.get(results_url)).raise_for_status()
        assert text_file.headers["content-type"] == "text/plain; charset=utf-8"
        assert text_file.headers["cache-control"] == "private, no-store"
        assert "Выполнено 0 из 4 недель." in text_file.text and draft["text"] in text_file.text
        assert result in text_file.text
        unavailable = (await client.get(practice_url, params={"repeat_id": "a" * 32})).raise_for_status().text
        assert "Сверка по этой ссылке недоступна" in unavailable and 'id="practice-repeat-result"' not in unavailable
        revision = tracked.week_results[0]["revision"]
        conflict = await client.post(entry_url, data={**draft, "text": "Другая запись"})
        assert conflict.status_code == 409 and "Сохранённый вариант" in conflict.text
        assert "Другая запись" in conflict.text and "заняла 5 минут" in conflict.text
        assert (await client.post(entry_url, data={**draft, "revision": revision, "text": "Получилось"})).status_code == 303
        second_note = "Сравнил объём работы в одинаковых условиях."
        assert (await client.post(f"{practice_url}/3/result", data={**form, "text": second_note})).status_code == 303
        compared = (await client.get(practice_url)).raise_for_status().text
        assert 'data-compare-number="1"' in compared and 'data-compare-number="3"' in compared
        assert "Как менялись твои цифры" in compared and second_note in compared
        previous = compared.split('id="previous-result-4">', 1)[1].split("</details>", 1)[0]
        assert "Предыдущая запись · неделя 3" in previous and second_note in previous
        assert (await client.post(practice_url, data={**form, "csrf": "invalid", "day": "2028-02-29"})).status_code == 403
        assert (await client.post(practice_url, data={**form, "day": "9999-12-05"})).status_code == 422
        scheduled = await client.post(practice_url, data={**form, "day": "2028-02-29"})
        assert scheduled.status_code == 303 and scheduled.headers["location"] == practice_url + "#schedule"
        assert (await client.post(practice_url + "/1", data={**form, "completed": "true"})).status_code == 303
        assert (await client.post(practice_url + "/1", data={**form, "completed": "true"})).status_code == 303
        assert "1 из 4 выполнено" in (await client.get(practice_url)).text
        resume = (await client.get(order_path)).text
        assert "Продолжить план" in resume and practice_url + "#week-2" in resume
        assert "13.03.2028" in resume
        progress = await session.get(ReportPracticeProgress, report.id)
        assert progress.completed_mask == 1 and (progress.extra_steps is not None) == legacy
        assert {item["week"]: item["text"] for item in progress.week_results} == {1: "Получилось", 3: second_note}
        assert (await client.get(order_path + "/pdf")).content == original
        assert (await client.get(finance_url)).content == finance_file.content
        assert (await client.get(next_dates)).content == new_file.content

        stale = await client.post(practice_url + "/2", data={**form, "plan_key": "0" * 64, "completed": "true"})
        assert stale.status_code == 409 and "План обновился" in stale.text
        assert (await client.post(practice_url + "/1", data={**form, "completed": "false"})).status_code == 303
        assert "0 из 4 выполнено" in (await client.get(practice_url)).text
        assert 'href="' + calendar_url + '"' in (await client.get(practice_url)).text
        calendar = (await client.get(calendar_url)).raise_for_status()
        assert calendar.text.count("BEGIN:VEVENT") == 4 and calendar.headers["cache-control"] == "private, no-store"
        assert all(value not in calendar.text for value in ("Анна", "Получилось", "Бердск"))
        single = (await client.get(calendar_url, params={"week": 2})).raise_for_status()
        assert single.text.count("BEGIN:VEVENT") == 1 and "DTSTART;VALUE=DATE:20280313" in single.text
        assert f"URL:{origin}{practice_url}#week-2" in single.text.replace("\r\n ", "")
        for week in (1, 2, 3):
            assert (await client.post(f"{practice_url}/{week}", data={**form, "completed": "true"})).status_code == 303
        finished = await client.post(practice_url + "/4", data={**form, "completed": "true"})
        assert finished.status_code == 303 and finished.headers["location"] == practice_url + "#practice-results"
        assert 'id="practice-results" open' in (await client.get(practice_url)).raise_for_status().text
        completed_export = (await client.get(results_url)).raise_for_status().text
        assert "Выполнено 4 из 4 недель." in completed_export and "Получилось" in completed_export
        assert "Цена уже включает доставку." in completed_export and "Использовала тот же список покупок." in completed_export
        assert all(value not in completed_export for value in ("Анна", "Бердск", key, revision))

        payment = await session.scalar(select(Payment).where(Payment.order_id == order.id))
        await PaymentProcessingService(session).process_event(PaymentWebhookEvent(
            provider=payment.provider, provider_payment_id=payment.provider_payment_id, status="refunded", raw_payload={},
            bot_id=order.bot_id, order_id=order.id, amount=order.amount, currency=order.currency,
            test_mode=True, payment_method="sbp", signature_verified=True,
        ), send_to_telegram=False)
        await session.commit()
        assert (await client.get(practice_url)).status_code == 404
        assert (await client.get(calendar_url)).status_code == 404
        assert (await client.get(finance_url)).status_code == 404
        assert (await client.get(next_dates)).status_code == 404
        assert (await client.get(past_link)).status_code == 404
        assert (await client.get(practice_url, params=compare_query)).status_code == 404
        assert (await client.post(note_url, data=note_form)).status_code == 404
        assert (await client.get(practice_url, params={"finance_current": 1})).status_code == 404
        assert (await client.get(results_url)).status_code == 404
        assert (await client.post(practice_url + "/1", data={**form, "completed": "true"})).status_code == 404
        assert (await client.post(entry_url, data=draft)).status_code == 404


async def test_web_relationship_uses_stable_signs_after_resolving_partner_city(session, seeded_bot, browser, monkeypatch):
    """Сохраняет две анкеты, уточняет второй город и проверяет PDF без времени рождения."""
    origin = "https://shop.example"
    monkeypatch.setattr(settings, "base_url", origin)
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    await session.commit()
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    path = f"/shop/{seeded_bot.id}/products/{product.id}"
    async with httpx.AsyncClient(transport=browser, base_url=origin) as client:
        page = (await client.get(path)).raise_for_status().text
        assert "Добавить вторую анкету" in page
        csrf = _field(page, "csrf")
        form = {
            "csrf": csrf, "request_key": _field(page, "request_key"), "method": "sbp",
            "name": "Анна", "birth_date": "10 июля 1992", "birth_time": "08:45", "birth_city": "Бердск",
            "partner_name": "Михаил", "partner_birth_date": "20 ноября 1988",
            "partner_birth_time": "не знаю", "partner_birth_city": "Киров",
        }
        interval = await client.post(path, data={**form, "partner_birth_time": "8–9 утра", "preview_trial": "1"})
        assert interval.status_code == 422 and "интервал времени" in interval.text
        assert re.search(r'name="partner_birth_time"[^>]*aria-invalid="true"', interval.text)
        pasted = {**form, "partner_birth_date": "Город: Киров\nД. р.: 20 ноября 1988\nВремя рождения: днём",
                  "partner_birth_time": "", "partner_birth_city": ""}
        approximate = await client.post(path, data={**pasted, "preview_trial": "1"})
        assert approximate.status_code == 422 and "период суток" in approximate.text
        assert _field(approximate.text, "partner_birth_date") == "20 ноября 1988"
        assert _field(approximate.text, "partner_birth_time") == "днём"
        assert _field(approximate.text, "partner_birth_city") == "Киров"
        conflict = await client.post(path, data={**pasted, "partner_birth_city": "Москва", "preview_trial": "1"})
        assert conflict.status_code == 422 and "указаны разные города" in conflict.text
        assert re.search(r'name="partner_birth_city"[^>]*aria-invalid="true"', conflict.text)
        duplicate = {**pasted, "partner_birth_date": pasted["partner_birth_date"] + "\nГород рождения: Москва"}
        duplicate_result = await client.post(path, data={**duplicate, "preview_trial": "1"})
        assert duplicate_result.status_code == 422
        assert re.search(r'<textarea[^>]+name="partner_birth_date"[^>]*aria-invalid="true"', duplicate_result.text)
        assert _field(duplicate_result.text, "partner_birth_date") == duplicate["partner_birth_date"]
        selected_unknown = (await client.post(path, data={
            **pasted, "partner_birth_utc_offset_seconds": "10800",
            "set_unknown_birth_time": "partner_birth_time",
        })).raise_for_status().text
        assert _field(selected_unknown, "birth_time") == "08:45"
        assert _field(selected_unknown, "partner_birth_time") == "не знаю"
        assert _field(selected_unknown, "partner_birth_city") == "Киров"
        assert 'name="partner_birth_utc_offset_seconds"' not in selected_unknown
        assert _field(selected_unknown, "request_key") == form["request_key"]
        for model in (User, BirthProfile, Order, Payment, Report):
            assert not (await session.scalars(select(model))).all()
        slash_form = {**form, "partner_birth_date": "09/08/1988", "partner_geonames_id": "548408"}
        slash_date = await client.post(path, data=slash_form)
        assert slash_date.status_code == 422 and "день и месяц" in slash_date.text
        assert all(f'value="partner_birth_date:{value}"' in slash_date.text for value in ("09.08.1988", "08.09.1988"))
        selected = (await client.post(path, data={**slash_form, "apply_birth_choice": "partner_birth_date:08.09.1988"})).raise_for_status()
        assert _field(selected.text, "partner_birth_date") == "08.09.1988"
        assert _field(selected.text, "birth_date") == form["birth_date"]
        assert not (await session.scalars(select(Order))).all()
        combined = await client.post(path, data={
            **slash_form, "partner_birth_date": "Рождение: 09/08/1988 · 08 45", "partner_birth_time": "",
        })
        assert combined.status_code == 422 and "день и месяц" in combined.text
        assert _field(combined.text, "partner_birth_date") == "09/08/1988"
        assert _field(combined.text, "partner_birth_time") == "08 45"
        assert _field(combined.text, "birth_time") == form["birth_time"]
        trial_data = {key: value for key, value in form.items() if key != "method"}
        ambiguous = await client.post(path, data={**trial_data, "preview_trial": "1"})
        assert ambiguous.status_code == 409 and 'name="partner_geonames_id"' in ambiguous.text
        trial = (await client.post(path, data={**trial_data, "preview_trial": "1", "partner_geonames_id": "548408"})).raise_for_status()
        assert "Личные месяцы для двоих" in trial.text and "устойчивые в течение местных суток" in trial.text
        assert "Десять минут для разговора" in trial.text and "Взгляд партнёра" in trial.text
        assert _field(trial.text, "partner_geonames_id") == "548408"
        for model in (User, BirthProfile, Order, Payment, Report):
            assert not (await session.scalars(select(model))).all()
        wrong_partner_date = await client.post(path, data={**form, "partner_birth_date": "20.11.05"})
        assert wrong_partner_date.status_code == 422 and "1905 или 2005" in wrong_partner_date.text
        ambiguous_form = {**form, "partner_birth_date": "20.11.05", "partner_geonames_id": "548408"}
        assert 'value="partner_birth_date:20.11.2005"' in wrong_partner_date.text
        assert (await client.post(path, data={
            **ambiguous_form, "apply_birth_choice": "partner_birth_date:20.11.2006",
        })).status_code == 422
        updated = (await client.post(path, data={
            **ambiguous_form, "apply_birth_choice": "partner_birth_date:20.11.2005",
        })).raise_for_status().text
        assert _field(updated, "birth_date") == form["birth_date"]
        assert _field(updated, "partner_birth_date") == "20.11.2005"
        assert _field(updated, "partner_geonames_id") == "548408"
        assert "Выбрано · 20.11.2005" in updated
        for model in (User, BirthProfile, Order, Payment, Report):
            assert not (await session.scalars(select(model))).all()
        assert re.search(r'name="partner_birth_date"[^>]*aria-invalid="true"', wrong_partner_date.text)
        assert not (await session.scalars(select(BirthProfile))).all()
        retry = await client.post(path, data=form)
        assert retry.status_code == 409 and 'name="partner_geonames_id"' in retry.text
        assert not (await session.scalars(select(BirthProfile))).all()
        order_response = await client.post(path, data={
            **form, "birth_date": "1992-07-10T08:45, Бердск", "birth_time": "", "birth_city": "",
            "partner_geonames_id": "548408",
        })
        assert order_response.status_code == 303, order_response.text
        order_path = order_response.headers["location"]
        pending = (await client.get(order_path)).raise_for_status().text
        assert "Сравнение с анкетой · Михаил" in pending
        assert "Сопоставление знаков из двух анкет" in pending and "нужно точное время рождения обоих" in pending
        assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        for _ in range(2):
            assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        order = await session.scalar(select(Order))
        assert order.partner_profile_id != order.birth_profile_id and order.status == "completed"
        report = await ReportRepository(session).get_by_order(order.id)
        comparison = report.chart_data["comparison"]
        receipt = (await client.get(order_path)).raise_for_status()
        assert 'id="order-calculation"' in receipt.text
        assert "<dt>Первая анкета</dt><dd>По дате и местному времени рождения." in receipt.text
        assert "<dt>Вторая анкета</dt><dd>По местной дате рождения." in receipt.text
        assert receipt.text.count('class="chart-time-comparison"') == 1
        assert comparison["partial"] and comparison["signs"] and not comparison["aspects"]
        assert report.chart_data["practice_plan"][0]["title"] == "Два взгляда"
        exercise = report.chart_data["practice_plan"][1]
        assert comparison["questions"][0] in exercise["action"]
        assert exercise["action"] in trial.text
        assert comparison["practices"] and all("°" not in item["basis"] for item in comparison["practices"])
        assert comparison["practices"][0]["result"] == exercise["result"]
        sun = next(row for row in comparison["signs"] if row["body"] == "Солнце")
        assert (sun["first"], sun["second"]) == ("Рак", "Скорпион")
        assert sun["first"] in exercise["basis"] and sun["second"] in exercise["basis"]
        numbers = report.chart_data["pair_numerology"]
        assert len(numbers["months"]) == 3
        month = numbers["months"][1]
        months_path = order_path + "/months"
        selected_month = f"{months_path}?period={month['period']}"
        archive_path = months_path + ".txt"
        pdf_html = Path(report.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
        assert f'href="{origin}{selected_month}"' in pdf_html
        assert months_path in receipt.text
        journal = (await client.get(selected_month)).raise_for_status()
        assert journal.headers["cache-control"] == "private, no-store"
        assert archive_path not in journal.text
        assert (await client.get(archive_path)).status_code == 404
        assert all(month[key]["question"] in journal.text for key in ("first", "second"))
        assert "/report-assets/pair-card-copy.js" in journal.text
        for index, actor in enumerate(("first", "second"), 1):
            assert f"Участник {index} · Личный год" in journal.text and month[actor]["year_formula"] in journal.text
            assert f"Участник {index} · Личный месяц" in journal.text and month[actor]["formula"] in journal.text
        first_period = numbers["months"][0]["period"]
        birthday_page = f"{months_path}?period={first_period}"
        assert f'href="{origin}{birthday_page}#report-month-birthday"' in pdf_html
        assert f'href="{origin}{birthday_page}&amp;quarter_review=1#report-month-blocks"' in pdf_html
        quarter_page = (await client.get(birthday_page + "&quarter_review=1")).raise_for_status()
        assert quarter_page.headers["cache-control"] == "private, no-store"
        assert "Согласовать время по дороге домой" in quarter_page.text and 'id="report-month-blocks" open' in quarter_page.text
        assert archive_path not in quarter_page.text
        birthday = (await client.get(birthday_page)).raise_for_status().text
        assert all(numbers[side]["birthday"]["practice"] in birthday for side in ("first", "second"))
        assert 'id="report-month-birthday"' not in journal.text
        proposed = {"csrf": csrf, "reuse_step": "birthday", "text": "Оба получили время на свой шаг."}
        pending_trial = (await client.post(f"{months_path}/{first_period}", data=proposed)).raise_for_status().text
        assert "Шаг подставлен в черновик" in pending_trial and proposed["text"] in pending_trial
        assert re.search(r'name="intention"[^>]*>На этой неделе выберем одно общее дело', pending_trial)
        assert proposed["text"] not in (await client.get(birthday_page)).text
        assert (await client.post(f"{months_path}/{month['period']}", data=proposed)).status_code == 422
        catalog = (await client.get(f"/shop/{seeded_bot.id}")).raise_for_status().text
        assert f'href="{months_path}?period={first_period}"' in catalog and "К сверке месяца" in catalog
        assert 'name="period"' in journal.text and "12 месяцев с начала парного отчёта" in journal.text
        assert "Обзор года · 0 из 12 с записями" in journal.text
        assert f'{months_path}?period={first_period}#report-month-detail' in journal.text
        assert journal.text.count('class="report-month-tile"') == 12
        last = numbers["following_months"][-1]["period"]
        annual_path = f"{months_path}/{last}"
        annual_link = f"{months_path}?period={last}&year_review=1#report-year-review"
        assert f'href="{origin}{annual_link.replace("&", "&amp;")}"' in pdf_html
        yearly = {"csrf": csrf, "annual": "1", "next_step": "Заранее предупредить о следующем переносе."}
        annual_created = await client.post(annual_path, data=yearly)
        assert annual_created.status_code == 303 and annual_created.headers["location"] == annual_link
        yearly_html = (await client.get(annual_link)).raise_for_status()
        assert yearly_html.headers["cache-control"] == "private, no-store"
        assert 'id="report-year-review" open' in yearly_html.text and yearly["next_step"] in yearly_html.text
        assert (await client.get(archive_path)).raise_for_status().text.count(yearly["next_step"]) == 1
        assert (await client.post(f"{months_path}/{first_period}", data=yearly)).status_code == 422
        conflict = await client.post(annual_path, data={**yearly, "summary": "Черновик из второго окна"})
        assert conflict.status_code == 409 and "Черновик из второго окна" in conflict.text and yearly["next_step"] in conflict.text
        following = (await client.get(months_path, params={"period": last})).raise_for_status()
        assert "Продолжение парного плана" in following.text and "Число месяца" in following.text
        calendar = (await client.get(months_path + ".ics")).raise_for_status()
        assert calendar.headers["cache-control"] == "private, no-store"
        assert calendar.text.count("BEGIN:VEVENT") == 12 and "Выбрали" not in calendar.text
        unfolded = calendar.text.replace("\r\n ", "")
        assert f"URL:{origin}{months_path}?period={last}" in unfolded
        async with httpx.AsyncClient(transport=browser, base_url=origin) as guest:
            assert (await guest.get(months_path + ".ics")).status_code == 404
        assert (await client.get(months_path + "?period=1900-01")).status_code == 404
        entry_path = f"{months_path}/{month['period']}"
        note = "Выбрали один совместный шаг."
        intention = "Поговорим без телефонов в субботу."
        review_day = f"{month['period']}-14"
        assert (await client.post(entry_path, data={
            "csrf": csrf, "text": "", "intention": intention, "review_on": review_day,
        })).status_code == 303
        planned = (await client.get(selected_month)).raise_for_status().text
        assert intention in planned and "Наш шаг на месяц" in planned and "Шаг намечен" in planned
        assert "Обзор года · 0 из 12 с записями" in planned
        entry_form = planned.split('id="report-month-entry"', 1)[1].split("</form>", 1)[0]
        revision = _field(entry_form, "revision")
        assert (await client.post(entry_path, data={"csrf": csrf, "text": note, "revision": revision})).status_code == 303
        invited = (await client.get(selected_month)).raise_for_status().text
        invitation = invited.split('id="report-month-invitation"', 1)[1].split("</details>", 1)[0]
        assert date.fromisoformat(review_day).strftime("%d.%m.%Y") in invitation
        assert all(month[key]["question"] in invitation for key in ("first", "second"))
        assert all(secret not in invitation for secret in (intention, note, order_path))
        first_note = "Первый месяц записан."
        last_note = "Последняя сверка записана."
        for key, answer in ((first_period, first_note), (last, last_note)):
            assert (await client.post(f"{months_path}/{key}", data={"csrf": csrf, "text": answer})).status_code == 303
        annual = (await client.get(annual_link)).raise_for_status().text.split('id="report-year-review"', 1)[1]
        initial_sources, history_html = annual.split('id="report-year-history"', 1)
        assert first_note in initial_sources and last_note in initial_sources and note not in initial_sources
        history_groups = re.findall(r'data-year-history-period="([^"]+)"[^>]*>(.*?)</details>', history_html, re.S)
        group_starts = [key for key, _ in history_groups]
        assert group_starts == [first_period, numbers["following_months"][-3]["period"]]
        assert all(value in history_groups[0][1] for value in (first_note, note, f"?period={month['period']}#report-month-note"))
        assert intention not in history_groups[0][1]
        assert last_note in history_groups[-1][1]
        edited = (await client.get(months_path, params={"period": month["period"], "compare_first": last,
                                                       "compare_second": month["period"]})).raise_for_status().text
        assert 'id="report-month-review" data-entry-comparison open' in edited
        assert f'data-compare-number="{first_period}" hidden' in edited
        assert f'data-compare-number="{last}"' in edited and last_note in edited
        assert "Обзор года · 3 из 12 с записями" in edited
        assert edited.count(">Есть запись</span>") == 3
        blocks = re.findall(r'<details[^>]+data-review-block="[^"]+"[^>]*>(.*?)</details>', edited, re.S)
        assert len(blocks) == 4
        assert "2 из 3 итогов" in blocks[0] and all(value in blocks[0] for value in (first_note, note, intention))
        assert last_note not in blocks[0] and last_note in blocks[-1] and "1 из 3 итогов" in blocks[-1]
        fourth = numbers["following_months"][0]["period"]
        assert f'{months_path}?period={fourth}#report-month-intention' in blocks[0]
        assert "Какое действие помогло обоим?" in blocks[0]
        quarter_route = f"{months_path}/{first_period}"
        fourth_route = f"{months_path}/{fourth}"
        quarter = {"csrf": csrf, "quarter": "1", "summary": "Обоим помог короткий разговор.",
                   "next_step": "В следующий месяц сверим, сколько раз договорились заранее."}
        assert (await client.post(quarter_route, data=quarter)).status_code == 303
        annual = (await client.get(annual_link)).raise_for_status().text.split('id="report-year-review"', 1)[1]
        after_quarter, history_html = annual.split('id="report-year-history"', 1)
        assert quarter["summary"] in after_quarter and first_note not in after_quarter
        assert yearly["next_step"] in after_quarter
        first_group = history_html.split('data-year-history-period="', 1)[1].split("</details>", 1)[0]
        assert all(value in first_group for value in (first_note, note, quarter["summary"], quarter["next_step"]))
        with monkeypatch.context() as year_end:
            day = report_month_end(last)
            year_end.setattr("app.api.routes.web_shop_base.collect_practice_queue", partial(
                collect_practice_queue, now=datetime.fromisoformat(day.isoformat() + "T12:00:00+00:00"),
            ))
            catalog_path = f"/shop/{seeded_bot.id}"
            assert "К итогу года" not in (await client.get(catalog_path)).raise_for_status().text
            cleared_year = await client.post(annual_path, data={
                **yearly, "next_step": "", "revision": _field(after_quarter, "revision"),
            })
            assert cleared_year.status_code == 303 and cleared_year.headers["location"] == annual_link
            catalog = (await client.get(catalog_path)).raise_for_status().text
            assert f'href="{annual_link.replace("&", "&amp;")}"' in catalog
            assert quarter["summary"] not in catalog
            async with httpx.AsyncClient(transport=browser, base_url=origin) as guest:
                assert "К итогу года" not in (await guest.get(catalog_path)).raise_for_status().text
                assert (await guest.get(annual_link)).status_code == 404
            assert (await client.post(annual_path, data=yearly)).status_code == 303
            assert "К итогу года" not in (await client.get(catalog_path)).raise_for_status().text
        check_path = annual_path + "/followup"
        page = (await client.get(annual_link)).raise_for_status().text
        form = page.split('aria-label="Сверка следующего шага">', 1)[1].split("</form>", 1)[0]
        schedule = {"csrf": csrf, "source_revision": _field(form, "source_revision"), "review_on": "2028-02-24"}
        assert (await client.post(check_path, data={**schedule, "csrf": "invalid"})).status_code == 403
        check_link = f"{months_path}?period={last}&year_review=1#report-year-followup"
        created = await client.post(check_path, data=schedule)
        assert created.status_code == 303 and created.headers["location"] == check_link
        catalog = (await client.get(f"/shop/{seeded_bot.id}")).raise_for_status().text
        assert f'href="{check_link.replace("&", "&amp;")}"' in catalog and yearly["next_step"] not in catalog
        scoped_link = order_path + "/reviews"
        scoped = (await client.get(scoped_link)).raise_for_status().text
        assert f'href="{check_link.replace("&", "&amp;")}"' in scoped and yearly["next_step"] not in scoped
        assert (await client.post(check_path, data=schedule)).status_code == 409
        saved_page = (await client.get(check_link)).raise_for_status().text
        event_path = months_path + ".ics?year_followup=1"
        assert f'href="{event_path}"' in saved_page
        event = (await client.get(event_path)).raise_for_status()
        unfolded = event.text.replace("\r\n ", "")
        assert event.headers["cache-control"] == "private, no-store"
        assert "DTSTART;VALUE=DATE:20280224" in unfolded and unfolded.count("BEGIN:VEVENT") == 1
        assert f"URL:{origin}{check_link}" in unfolded and yearly["next_step"] not in unfolded
        async with httpx.AsyncClient(transport=browser, base_url=origin) as guest:
            assert (await guest.get(event_path)).status_code == 404
        form = saved_page.split('aria-label="Сверка следующего шага">', 1)[1].split("</form>", 1)[0]
        result = "Договорились о переносе заранее."
        assert (await client.post(check_path, data={
            **schedule, "revision": _field(form, "revision"), "result": result,
        })).status_code == 303
        catalog = (await client.get(f"/shop/{seeded_bot.id}")).raise_for_status().text
        assert "К сверке шага после итогов года" not in catalog
        scoped = (await client.get(scoped_link)).raise_for_status().text
        assert "К сверке шага после итогов года" not in scoped and result not in scoped
        assert result in (await client.get(check_link)).raise_for_status().text
        assert (await client.get(event_path)).status_code == 404
        fourth_page = (await client.get(months_path, params={"period": fourth})).raise_for_status().text
        source = fourth_page.split('id="report-month-previous-quarter">', 1)[1].split("</details>", 1)[0]
        assert quarter["next_step"] in source
        quarter_token = re.search(r'name="reuse_step" value="(q[0-9a-f]{32})"', source)[1]
        copy_quarter = {"csrf": csrf, "reuse_step": quarter_token, "text": "Оставляем черновик итога."}
        fourth_draft = (await client.post(fourth_route, data=copy_quarter)).raise_for_status().text
        assert "Шаг подставлен в черновик" in fourth_draft and copy_quarter["text"] in fourth_draft
        assert re.search(r'name="intention"[^>]*>\s*' + re.escape(quarter["next_step"]), fourth_draft)
        assert await session.get(ReportMonthNote, (report.id, fourth)) is None
        dirty_step = "Сохраняем собственный черновик шага."
        dirty_quarter = await client.post(fourth_route, data={**copy_quarter, "intention": dirty_step})
        assert dirty_quarter.status_code == 422 and dirty_step in dirty_quarter.text
        assert (await client.post(quarter_route, data=copy_quarter)).status_code == 409
        assert (await client.post(f"{months_path}/{numbers['months'][2]['period']}", data=copy_quarter)).status_code == 422
        assert (await client.post(quarter_route, data={
            **quarter, "revision": quarter_token[1:], "next_step": "Сверим новую договорённость.",
        })).status_code == 303
        assert (await client.post(fourth_route, data=copy_quarter)).status_code == 422
        prior = edited.split('id="report-month-recent">', 1)[1].split("</details>", 1)[0]
        assert "Предыдущая запись" in prior and first_note in prior and last_note not in prior
        assert "Как заметите, что он помогает вам обоим?" in prior
        shortcut = re.search(r'data-month-review-shortcut href="([^"]+)"', prior)
        assert shortcut
        shortcut_page = (await client.get(unescape(shortcut[1]))).raise_for_status().text
        assert 'id="report-month-review" data-entry-comparison open' in shortcut_page
        assert f'data-compare-number="{last}" hidden' in shortcut_page
        assert f'data-compare-number="{first_period}" hidden' not in shortcut_page
        catalog = (await client.get(f"/shop/{seeded_bot.id}")).raise_for_status().text
        assert f'href="{months_path}?period={numbers["months"][2]["period"]}"' in catalog
        stale = await client.post(entry_path, data={"csrf": csrf, "text": "Новый черновик"})
        assert stale.status_code == 409 and note in stale.text and "Новый черновик" in stale.text
        assert f'href="{archive_path}" download' in edited
        archive = (await client.get(archive_path)).raise_for_status()
        assert archive.headers["cache-control"] == "private, no-store"
        assert intention in archive.text
        assert archive.text.index(first_note) < archive.text.index(note) < archive.text.index(last_note)
        assert all(month[key]["question"] in archive.text for key in ("first", "second"))
        for index, actor in enumerate(("first", "second"), 1):
            assert f"Участник {index} · Личный год · {month[actor]['year_formula']}" in archive.text
            assert f"Участник {index} · Личный месяц · {month[actor]['formula']}" in archive.text
        assert "Новый черновик" not in archive.text
        next_period = numbers["months"][2]["period"]
        next_page = (await client.get(months_path, params={"period": next_period})).raise_for_status().text
        source_html = next_page.split('id="report-month-recent">', 1)[1].split("</details>", 1)[0]
        assert intention in source_html and note in source_html and "Взять шаг за основу" in source_html
        source_revision = re.search(r'name="reuse_step" value="([0-9a-f]{32})"', source_html)[1]
        next_path = f"{months_path}/{next_period}"
        submit = {"csrf": csrf, "reuse_step": source_revision, "text": "Ещё редактируем этот итог."}
        draft_page = (await client.post(next_path, data=submit)).raise_for_status()
        assert draft_page.headers["cache-control"] == "private, no-store"
        assert "Шаг подставлен в черновик" in draft_page.text
        assert re.search(r'name="intention"[^>]*>\s*' + re.escape(intention), draft_page.text)
        assert submit["text"] in draft_page.text
        assert submit["text"] not in (await client.get(archive_path)).text
        dirty = await client.post(next_path, data={**submit, "intention": "Свой незавершённый шаг."})
        assert dirty.status_code == 422 and "Свой незавершённый шаг." in dirty.text
        assert (await client.post(next_path, data={**submit, "reuse_step": "0" * 32})).status_code == 422
        assert (await client.post(next_path, data={"csrf": csrf, "intention": intention})).status_code == 303
        assert (await client.post(next_path, data=submit)).status_code == 409
        assert (await client.post(entry_path, data={"csrf": "invalid", "text": note})).status_code == 403
        async with httpx.AsyncClient(transport=browser, base_url=origin) as guest:
            assert (await guest.get(selected_month)).status_code == 404
            assert (await guest.get(archive_path)).status_code == 404
            assert (await guest.post(next_path, data=submit)).status_code in {403, 404}
            assert (await guest.get(birthday_page)).status_code == 404
        assert note in (await client.get(selected_month)).text
        assert not (await session.scalars(select(MonthNote))).all()
        assert report.chart_data["practice_plan"][2]["title"] == "Одна проба для двоих"
        conversation = report.chart_data["pair_conversation"]
        assert conversation["question"] == comparison["practices"][0]["question"]
        assert conversation["basis"] == comparison["practices"][0]["basis"] and "°" not in conversation["basis"]
        practice_url = order_path + "/practice"
        plan_page = (await client.get(practice_url)).raise_for_status()
        assert "Десять минут для разговора" in plan_page.text
        assert "Сверка договорённости" in plan_page.text and "Сохранить сверку" in plan_page.text
        linked_checkin = (await client.get(practice_url, params={"pair": 1})).raise_for_status()
        assert 'id="pair-checkin">Наблюдения после пробы' in linked_checkin.text
        assert 'id="pair-cards"' in plan_page.text and "/report-assets/pair-card-copy.js" in plan_page.text
        assert all(practice["review_question"] in plan_page.text for practice in comparison["practices"])
        assert "/report-assets/shop-practice.js" in plan_page.text
        assert (await client.get("/report-assets/shop-practice.js")).status_code == 200
        day = date.today() + timedelta(days=7)
        lines = conversation["note_template"].splitlines()
        talk_note = "\n".join([*lines[:3], f"{lines[3]} Выбрали время для разговора.", f"{lines[4]} {day:%d.%m.%Y}"])
        plan_key = _field(plan_page.text, "plan_key")
        assert (await client.post(practice_url + "/2/result", data={
            "csrf": csrf, "plan_key": plan_key, "text": talk_note,
        })).status_code == 303
        shop_url = f"/shop/{seeded_bot.id}"
        assert f'{practice_url}?pair=1#pair-checkin' in (await client.get(shop_url)).raise_for_status().text
        pair_page = (await client.get(practice_url, params={"pair": 1})).raise_for_status().text
        assert 'id="relationship-practice" class="panel practice-overview" open' in pair_page
        assert "Выбрали время для разговора." in pair_page and "Напомнить в Telegram" not in pair_page
        date_form = pair_page.split('id="pair-checkin-date-form"', 1)[1].split("</form>", 1)[0]
        date_path = practice_url + "/pair-checkin-date"
        changed_day = day + timedelta(days=2)
        change = {"csrf": csrf, "plan_key": plan_key, "revision": _field(date_form, "revision"), "day": changed_day.isoformat()}
        assert (await client.post(date_path, data={**change, "csrf": "invalid"})).status_code == 403
        partial_answer = {"csrf": csrf, "plan_key": plan_key, "agreement_answers": ["", "Подошло время встречи.", "", "", ""]}
        assert (await client.post(practice_url + "/4/result", data=partial_answer)).status_code == 303
        moved = await client.post(date_path, data=change)
        assert moved.status_code == 303 and moved.headers["location"].endswith("?pair=1&saved=pair-date#pair-checkin")
        updated_pair_page = (await client.get(moved.headers["location"])).raise_for_status().text
        assert "Дата сверки сохранена." in updated_pair_page and partial_answer["agreement_answers"][1] in updated_pair_page
        assert changed_day.isoformat() in updated_pair_page and "Выбрали время для разговора." in updated_pair_page
        calendar = (await client.get(practice_url + "-calendar.ics?period=pair")).raise_for_status().text
        assert f"URL:{origin}{practice_url}?pair=1#pair-checkin" in calendar.replace("\r\n ", "")
        assert (await client.post(date_path, data={**change, "day": day.isoformat()})).status_code == 409
        partial_form = updated_pair_page.split('id="pair-agreement-form"', 1)[1].split("</form>", 1)[0]
        assert (await client.post(practice_url + "/4/result", data={
            "csrf": csrf, "plan_key": plan_key,
            "revision": _field(partial_form, "revision"),
            "text": "Отношения · Сверка договорённости\n\nОбщий шаг —\n\nКаждый взгляд — Нам обоим подошло.\n\nСледующая проба —\n\nДата сверки —",
        })).status_code == 303
        assert f'{practice_url}?pair=1#pair-checkin' not in (await client.get(shop_url)).text
        old_agreement = (await client.get(practice_url, params={"pair": 1})).raise_for_status().text
        assert "Ранее записали вместе" in old_agreement and "Нам обоим подошло." in old_agreement
        assert 'id="pair-checkin-date-form"' not in old_agreement
        form = old_agreement.split('id="pair-agreement-form"', 1)[1].split("</form>", 1)[0]
        agreed = {"csrf": csrf, "plan_key": plan_key, "revision": _field(form, "revision"),
                  "agreement_answers": ["Написать заранее", "Стало проще планировать.", "В дороге неудобно.",
                                        "Писать до выезда", "15.12.2026"]}
        assert (await client.post(practice_url + "/4/result", data=agreed)).status_code == 303
        stale = await client.post(practice_url + "/4/result", data={**agreed, "agreement_answers": [
            agreed["agreement_answers"][0], "Незавершённый черновик", *agreed["agreement_answers"][2:],
        ]})
        assert stale.status_code == 409 and "Незавершённый черновик" in stale.text
        assert "Стало проще планировать." in stale.text
        updated = (await client.get(practice_url, params={"pair": 1})).raise_for_status().text
        assert all(value in updated for value in (*agreed["agreement_answers"], "Нам обоим подошло."))
        month_link = re.search(r'href="([^"]+&from_pair=1#report-month-pair)"', updated)[1]
        month_period = re.search(r'period=(\d{4}-\d{2})', month_link)[1]
        month_endpoint = f"{order_path}/months/{month_period}"
        landing = (await client.get(month_link)).raise_for_status().text
        pair_card = landing.split('id="report-month-pair" open>', 1)[1].split("</details>", 1)[0]
        assert agreed["agreement_answers"][3] in pair_card and agreed["agreement_answers"][2] not in pair_card
        copy = {"csrf": csrf, "reuse_step": re.search(r'name="reuse_step" value="(p[0-9a-f]{32})"', pair_card)[1]}
        draft = (await client.post(month_endpoint, data=copy)).raise_for_status().text
        assert re.search(r'name="intention"[^>]*>\s*Писать до выезда', draft)
        assert await session.get(ReportMonthNote, (report.id, month_period)) is None
        current_form = updated.split('id="pair-agreement-form"', 1)[1].split("</form>", 1)[0]
        edit = {"csrf": csrf, "plan_key": plan_key, "revision": _field(current_form, "revision"),
                "agreement_answers": [*agreed["agreement_answers"][:3], "Созвониться заранее", agreed["agreement_answers"][4]]}
        assert (await client.post(practice_url + "/4/result", data=edit)).status_code == 303
        assert (await client.post(month_endpoint, data=copy)).status_code == 422
        assert (await client.post(month_endpoint, data={"csrf": csrf, "intention": "Своя проба на месяц"})).status_code == 303
        after = (await client.get(month_link)).raise_for_status().text
        assert 'name="reuse_step" value="p' not in after and "Своя проба на месяц" in after
        async with httpx.AsyncClient(transport=browser, base_url=origin) as guest:
            assert (await guest.get(practice_url)).status_code == 404
            assert (await guest.get(month_link)).status_code == 404
        assert (await client.get(order_path + "/pdf")).content.startswith(b"%PDF")


@pytest.mark.parametrize("testnet", [True, False], ids=["testnet", "mainnet"])
async def test_web_crypto_requires_authenticated_confirmation(session, seeded_bot, browser, monkeypatch, testnet):
    """Проверяет обе сети, форму покупки и повторную выдачу после квитанции."""
    monkeypatch.setattr(settings, "crypto_pay_testnet_calls", testnet)
    monkeypatch.setattr(settings, "allow_live_payment_calls", not testnet)
    if not testnet:
        seeded_bot.terms_url = TERMS_URL
    provider = "crypto_pay_testnet" if testnet else "crypto_pay"
    hostname = "testnet-pay.crypt.bot" if testnet else "pay.crypt.bot"
    asset = "JET" if testnet else "USDT"
    api_key = "crypto-pay-fixture"
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider=provider, is_active=False,
        settings_encrypted=encrypt_json({
            "web_checkout_enabled": True, "secret_key": api_key, "test_mode": testnet,
        }),
    ))
    await session.commit()
    receipt = {}
    api_calls = []
    client_class = httpx.AsyncClient

    def crypto_gateway(request):
        """Имитирует только ответ ожидаемого сервера Crypto Pay."""
        assert request.url.host == hostname and request.headers["Crypto-Pay-API-Token"] == api_key
        api_calls.append(request.url.path)
        payload = json.loads(request.content)
        if request.url.path.endswith("/createInvoice"):
            receipt.update(payload)
            link = "https://t.me/CryptoTestnetBot?start=fixture" if testnet else "https://t.me/CryptoBot?start=fixture"
            result = {"invoice_id": 713, "bot_invoice_url": link, **receipt}
        else:
            assert request.url.path.endswith("/getInvoices") and payload == {"invoice_ids": "713"}
            result = {"items": [{
                "invoice_id": 713, "status": receipt.get("status", "active"), "currency_type": "fiat",
                "paid_asset": asset, "payload": receipt["payload"],
                "amount": receipt.get("overridden_amount", receipt["amount"]), "fiat": receipt["fiat"],
            }]}
        return httpx.Response(200, json={"ok": True, "result": result})

    monkeypatch.setattr(
        "app.services.payments.cryptopay.httpx.AsyncClient",
        lambda **kwargs: client_class(transport=httpx.MockTransport(crypto_gateway), **kwargs),
    )
    async with client_class(transport=browser, base_url="http://local") as client:
        order_path, csrf = await _make_order(client, session, seeded_bot.id, provider)
        assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        payment = await session.scalar(select(Payment))
        order = await session.get(Order, payment.order_id)
        assert order.web_payment_test is testnet and asset in receipt["accepted_assets"].split(",")
        assert receipt["fiat"] == "RUB" and Decimal(receipt["amount"]) == order.amount
        assert json.loads(receipt["payload"]) == {"bot": order.bot_id, "order": order.id}
        assert api_calls == ["/api/createInvoice"]
        assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 409
        assert (await client.get(order_path + "/pdf")).status_code == 404
        receipt["status"] = "paid"
        signal = {"update_type": "invoice_paid", "payload": {"invoice_id": 713}}
        raw = json.dumps(signal, indent=2).encode()
        auth = {"content-type": "application/json",
                "crypto-pay-api-signature": hmac.digest(hashlib.sha256(api_key.encode()).digest(), raw, "sha256").hex()}
        webhook_path = f"/webhooks/payments/{provider}/{seeded_bot.id}"
        calls_before = len(api_calls)
        rejected = await client.post(webhook_path, json=signal)
        assert rejected.status_code == 403 and len(api_calls) == calls_before
        assert (await client.get(order_path + "/pdf")).status_code == 404
        receipt["overridden_amount"] = "1"
        assert (await client.post(webhook_path, headers=auth, content=raw)).status_code == 400
        assert (await client.get(order_path + "/pdf")).status_code == 404
        del receipt["overridden_amount"]
        if not testnet:
            assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        first = await client.post(webhook_path, headers=auth, content=raw)
        again = await client.post(webhook_path, headers=auth, content=raw)
        assert first.is_success and again.is_success
        assert first.json()["duplicate"] is (not testnet) and again.json()["duplicate"] is True
        assert first.json()["report_id"] == again.json()["report_id"]
        downloaded = await client.get(order_path + "/pdf")
        assert downloaded.is_success and downloaded.content.startswith(b"%PDF")
        assert not (await session.scalars(select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated"))).all()


async def test_anonymizing_web_customer_revokes_access_and_late_receipts_do_not_restore_pdf(
    session, seeded_bot, browser,
):
    """Проверяет отзыв браузерного доступа, удаление файлов и повторную квитанцию после анонимизации."""
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    await session.commit()
    async with httpx.AsyncClient(transport=browser, base_url="http://local") as client:
        order_path, csrf = await _make_order(client, session, seeded_bot.id, "yoo_money")
        assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        assert (await client.get(order_path + "/pdf")).status_code == 200

        original = await session.scalar(select(Order))
        original_user_id = original.user_id
        report = await ReportRepository(session).get_by_order(original.id)
        pdf = Path(report.pdf_file_path)
        html = pdf.with_suffix(".html")
        assert pdf.is_file() and html.is_file()
        original.solar_options = {"city": "Личные данные анкеты"}
        # Ещё один файл мог остаться после ошибки Chromium до сохранения пути к PDF.
        failed_path, _ = await _make_order(client, session, seeded_bot.id, "yoo_money")
        failed_order_id = int(failed_path.rsplit("/", 1)[-1])
        failed = Report(
            bot_id=seeded_bot.id, user_id=original_user_id, order_id=failed_order_id,
            product_code="finance_report", status="pdf_failed", title="Второй отчёт",
        )
        session.add(failed)
        await session.flush()
        orphan_html = settings.reports_storage_path / f"report_{failed.id}_finance_report.html"
        orphan_html.write_text("Личные данные анкеты", encoding="utf-8")
        session.add(MonthNote(
            birth_profile_id=original.birth_profile_id, period="2026-01", text="Личная запись", revision="1" * 32,
        ))
        session.add(PersonalYearReflection(
            birth_profile_id=original.birth_profile_id, year=2026, summary="Личный итог года",
            next_step="Следующий личный шаг", revision="a" * 32, practice={},
        ))
        session.add(DailyPracticeNote(
            birth_profile_id=original.birth_profile_id, day=date(2026, 1, 10),
            text="Личное наблюдение за день", revision="2" * 32, practice={"question": "Что получилось?"},
        ))
        trial = SavedReportTrial(
            user_id=original_user_id, profile_id=original.birth_profile_id, product_id=original.product_id,
            fingerprint="c" * 64, snapshot={"title": "Финансы"}, text="Личная заметка о пробе", revision="3" * 32,
        )
        session.add(trial)
        session.add(ReportPracticeProgress(
            report_id=report.id, plan_key="f" * 64, completed_mask=1,
            week_results=[{"plan_key": "f" * 64, "week": 1, "title": "Практика",
                           "text": "Личный результат", "revision": "a" * 32}],
        ))
        session.add(SolarJournalNote(report_id=report.id, period=1, text="Запись соляра", revision="b" * 32))
        session.add(SolarGoalMeasurement(report_id=report.id, period=1, metric="Время", baseline_first=0, revision="7" * 32))
        session.add(ReportMonthNote(report_id=report.id, period="2026-01", text="Запись по отчёту", revision="d" * 32))
        session.add(ReportQuarterNote(report_id=report.id, start_period="2026-01", summary="Личный вывод",
                                      next_step="Следующий шаг", revision="e" * 32))
        finance_note_key = (report.id, date(2026, 1, 8), "Расходы")
        session.add(ReportFinanceNote(
            report_id=report.id, day=finance_note_key[1], topic=finance_note_key[2],
            start_on=date(2026, 1, 1), text="Итог в финансовом календаре", revision="c" * 32,
        ))
        bookmark_key = (report.id, "e" * 24)
        session.add(ReportReadingBookmark(report_id=report.id, chapter_key=bookmark_key[1]))
        session.add(ReportReadingPosition(report_id=report.id, chapter_key=bookmark_key[1]))
        session.add(ReportReadingActivity(report_id=report.id, first_opened_at=datetime.now()))
        session.add(ReportFirstStepFeedback(report_id=report.id, answer="example"))
        house_note_key = (report.id, "f" * 24)
        session.add(ReportHouseNote(
            report_id=report.id, house_key=house_note_key[1],
            initial="Личное наблюдение", follow_up="Результат сверки", revision="c" * 32,
        ))
        aspect_note_key = (report.id, "f" * 16)
        session.add(ReportAspectNote(
            report_id=report.id, aspect_key=aspect_note_key[1],
            initial="Запись о практике", follow_up="Сверка по аспекту", revision="e" * 32,
        ))
        aspect_reminder_key = (*aspect_note_key, date(2026, 12, 9))
        session.add(ReportAspectReminder(report_id=report.id, aspect_key=aspect_note_key[1],
                                         review_on=aspect_reminder_key[2], timezone="Asia/Novosibirsk"))
        house_reminder_key = (*house_note_key, date(2026, 12, 9))
        session.add(ReportHouseReminder(report_id=report.id, house_key=house_note_key[1],
                                        review_on=house_reminder_key[2], timezone="Asia/Novosibirsk"))
        session.add(SolarReminder(
            report_id=report.id, timezone="Asia/Novosibirsk", starts_on=date(2026, 12, 1),
            ends_on=date(2027, 12, 1), attempted_mask=1,
        ))
        await session.flush()
        trial_id = trial.id
        reminder_key = (report.id, 1, date(2026, 12, 8))
        session.add(PracticeReminderDelivery(report_id=reminder_key[0], week=reminder_key[1], review_on=reminder_key[2]))
        await session.commit()

        login = await client.get("/admin/login")
        credentials = {"username": "admin", "password": "password", "csrf_token": _field(login.text, "csrf_token")}
        assert (await client.post("/admin/login", data=credentials)).status_code == 303
        panel = await client.get("/admin/users")
        admin_form = {"csrf_token": _field(panel.text, "csrf_token")}
        for _ in range(2):
            anonymized = await client.post(f"/admin/users/{original_user_id}/anonymize", data=admin_form)
            assert anonymized.status_code == 303
        assert not any(path.exists() for path in (pdf, html, orphan_html))
        assert (await client.get(order_path)).status_code == 404
        assert (await client.get(order_path + "/pdf")).status_code == 404
        assert (await client.get(order_path + "/practice")).status_code == 404
        assert (await client.post(f"/admin/orders/{original.id}/regenerate", data=admin_form)).status_code == 409

        buyer = await session.get(User, original_user_id)
        assert buyer.is_anonymized and buyer.web_session_digest is None
        assert await session.get(MonthNote, (original.birth_profile_id, "2026-01")) is None
        assert await session.get(PersonalYearReflection, (original.birth_profile_id, 2026)) is None
        assert await session.get(DailyPracticeNote, (original.birth_profile_id, date(2026, 1, 10))) is None
        assert await session.get(SavedReportTrial, trial_id) is None
        assert await session.get(ReportPracticeProgress, report.id) is None
        assert await session.get(SolarJournalNote, (report.id, 1)) is None
        assert await session.get(SolarGoalMeasurement, (report.id, 1)) is None
        assert await session.get(ReportMonthNote, (report.id, "2026-01")) is None
        assert await session.get(ReportQuarterNote, (report.id, "2026-01")) is None
        assert await session.get(ReportFinanceNote, finance_note_key) is None
        assert await session.get(ReportReadingBookmark, bookmark_key) is None
        assert await session.get(ReportReadingPosition, report.id) is None
        assert await session.get(ReportReadingActivity, report.id) is None
        assert await session.get(ReportFirstStepFeedback, report.id) is None
        assert await session.get(ReportHouseNote, house_note_key) is None
        assert await session.get(ReportAspectNote, aspect_note_key) is None
        assert await session.get(ReportAspectReminder, aspect_reminder_key) is None
        assert await session.get(ReportHouseReminder, house_reminder_key) is None
        assert await session.get(SolarReminder, report.id) is None
        assert await session.get(PracticeReminderDelivery, reminder_key) is None
        assert original.solar_options is None and original.web_request_key is None
        assert report.status == failed.status == "anonymized"
        assert report.pdf_file_path is None and report.content_text is None and report.chart_data is None
        payment = await session.scalar(select(Payment).where(Payment.order_id == original.id))
        result = await PaymentProcessingService(session).process_event(PaymentWebhookEvent(
            provider=payment.provider, provider_payment_id=payment.provider_payment_id, status="succeeded",
            bot_id=original.bot_id, order_id=original.id, amount=original.amount, currency=original.currency,
            test_mode=True, payment_method="yoo_money", raw_payload={"personal": "Личные данные анкеты"},
            signature_verified=True,
        ))
        await session.commit()
        assert result.duplicate and result.report is None
        assert payment.raw_payload == {"anonymized": True}
        assert report.status == "anonymized" and not pdf.exists()

        new_path, _ = await _make_order(client, session, seeded_bot.id, "yoo_money")
        new_order = await session.get(Order, int(new_path.rsplit("/", 1)[-1]))
        assert new_order.user_id != original_user_id
        assert (await client.get(order_path)).status_code == 404


async def test_legacy_anonymized_buyer_cannot_reuse_previous_identity(session, seeded_bot):
    """Отзывает старый идентификатор покупателя, сохраняя возможность начать новую покупку."""
    token = "synthetic-browser-cookie"
    archived = await web_customer(session, seeded_bot.id, token, create=True)
    archived.telegram_id = -archived.id
    archived.first_name = "Удалён"
    await session.commit()
    assert await web_customer(session, seeded_bot.id, token) is None
    replacement = await web_customer(session, seeded_bot.id, token, create=True)
    assert replacement.id != archived.id and archived.web_session_digest is None
    assert await web_customer(session, seeded_bot.id, token) is replacement


@pytest.mark.parametrize(
    ("test_mode", "method", "sandbox_only"),
    [(True, "yoo_money", True), (True, "yoo_money", False), (False, "sbp", False),
     (False, "bank_card", False), (False, "yoo_money", False)],
)
async def test_web_yookassa_verifies_the_return_with_provider(
    session, seeded_bot, browser, monkeypatch, test_mode, method, sandbox_only,
):
    """Доставляет PDF после авторизованной сверки счёта, даже если уведомление ещё не пришло."""
    monkeypatch.setattr(settings, "app_env", "test" if sandbox_only else "staging")
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "allow_live_payment_calls", not sandbox_only)
    monkeypatch.setattr(settings, "yookassa_test_shop_calls", sandbox_only)
    if not test_mode:
        seeded_bot.terms_url = TERMS_URL
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({
            "web_checkout_enabled": True, "test_mode": test_mode, "shop_id": "shop", "secret_key": "fixture-secret",
            "web_payment_methods": ["sbp", "bank_card", "yoo_money"],
        }),
    ))
    await session.commit()
    actual = {"id": "23d93cac-000f-5000-8000-126628f15141", "status": "pending", "test": test_mode}
    redirect_url = f"https://yoomoney.ru/checkout/payments/{method}?fixture=1"
    gateway_calls = []
    shop = {"account_id": "shop", "test": False if sandbox_only else test_mode, "status": "enabled", "payment_methods": [method]}

    def gateway(request):
        """Возвращает фикстуру объекта ЮKassa через MockTransport."""
        assert request.headers["authorization"] == "Basic c2hvcDpmaXh0dXJlLXNlY3JldA=="
        target = request.url.path.rsplit("/", 1)[-1]
        gateway_calls.append((request.method, target))
        if target == "me":
            return httpx.Response(200, json=shop)
        if request.method == "POST":
            payload = json.loads(request.content)
            actual.update(
                amount=payload["amount"], metadata=payload["metadata"], payment_method=payload["payment_method_data"],
                confirmation={"confirmation_url": redirect_url},
            )
        return httpx.Response(200, json=actual)

    http_client = httpx.AsyncClient

    def fake_gateway_client(**kwargs):
        """Использует транспорт фикстуры только вместо удалённого клиента ЮKassa."""
        return http_client(transport=httpx.MockTransport(gateway), **kwargs)

    monkeypatch.setattr("app.services.payments.yookassa_provider.httpx.AsyncClient", fake_gateway_client)
    async with http_client(transport=browser, base_url="http://local") as client:
        product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
        page = await client.get(f"/shop/{seeded_bot.id}/products/{product.id}")
        assert ('name="method" value="sbp"' in page.text) is not test_mode
        assert 'name="method" value="yoo_money"' in page.text
        assert 'name="method" value="bank_card"' in page.text
        order_path, csrf = await _make_order(client, session, seeded_bot.id, method)
        if sandbox_only:
            assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 502
            assert gateway_calls == [("GET", "me")]
            assert (await session.scalars(select(Payment))).all() == []
            shop["test"] = True
            gateway_calls.clear()
        assert (await client.post(order_path + "/pay", data={"csrf": csrf})).status_code == 303
        assert redirect_url in (await client.get(order_path)).text
        assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        assert (await client.get(order_path + "/pdf")).status_code == 404
        actual.update(status="succeeded", paid=True, test=not test_mode)
        assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 409
        assert (await client.get(order_path + "/pdf")).status_code == 404
        actual["test"] = test_mode
        for _ in range(2):
            assert (await client.post(order_path + "/confirm", data={"csrf": csrf})).status_code == 303
        assert (await client.get(order_path + "/pdf")).status_code == 200
        order = await session.scalar(select(Order))
        assert order.status == "completed"
        assert (await ReportRepository(session).get_by_order(order.id)) is not None
        assert len((await session.scalars(select(Payment))).all()) == 1
    verification = ([("GET", "me")] if test_mode else []) + [("GET", actual["id"])]
    assert gateway_calls == [("GET", "me"), ("POST", "payments")] + verification * 4


async def test_web_shop_requires_a_choice_before_creating_ambiguous_order(session, seeded_bot, browser):
    """Сохраняет выбранное историческое смещение до выставления счёта."""
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    path = f"/shop/{seeded_bot.id}/products/{product.id}"
    async with httpx.AsyncClient(transport=browser, base_url="http://local") as client:
        page = (await client.get(path)).raise_for_status().text
        form = {"csrf": _field(page, "csrf"), "request_key": _field(page, "request_key"), "method": "sbp",
                "name": "Анна", "birth_date": "2024-10-27T02:30", "birth_time": "", "birth_city": "Амстердам"}
        repeated = await client.post(path, data=form)
        assert repeated.status_code == 409
        assert "UTC+02:00 · до перевода" in repeated.text and "UTC+01:00 · после перевода" in repeated.text
        assert _field(repeated.text, "birth_date") == "2024-10-27" and _field(repeated.text, "birth_time") == "02:30"
        assert (await session.scalars(select(Order))).all() == []
        mismatched = await client.post(path, data={**form, "birth_date": "2024-10-27T02:30+03:00"})
        assert mismatched.status_code == 409 and "смещение не подходит" in mismatched.text
        assert _field(mismatched.text, "birth_time") == "02:30"
        assert _field(mismatched.text, "birth_city") == "Амстердам"
        assert (await session.scalars(select(Order))).all() == []
        chosen = await client.post(path, data={
            **form, "birth_date": _field(mismatched.text, "birth_date"), "birth_time": _field(mismatched.text, "birth_time"),
            "birth_utc_offset_seconds": "7200",
        })
        assert chosen.status_code == 303, chosen.text
        order_url = chosen.headers["location"]
        assert (await client.post(order_url + "/pay", data={"csrf": form["csrf"]})).status_code == 303
        assert (await client.post(order_url + "/confirm", data={"csrf": form["csrf"]})).status_code == 303
        report = await ReportRepository(session).get_by_order(int(order_url.split("/")[-1]))
        assert "27.10.2024 в 00:30" in report.content_text
        assert (await client.get(order_url + "/pdf")).is_success


@pytest.mark.parametrize("cancel", [True, False])
async def test_card_payment_notification_replay_and_refund(session, seeded_bot, browser, monkeypatch, cancel):
    """Проверяет карточный счёт, отмену, повторы и закрытие PDF после полного возврата."""
    monkeypatch.setattr(settings, "app_env", "staging")
    monkeypatch.setattr(settings, "allow_live_payment_calls", True)
    seeded_bot.terms_url = TERMS_URL
    bot_id = seeded_bot.id
    session.add(BotPaymentSetting(
        bot_id=bot_id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({
            "web_checkout_enabled": True, "test_mode": False, "shop_id": "shop",
            "secret_key": "fixture-only", "web_payment_methods": ["bank_card"],
        }),
    ))
    await session.commit()
    payment_id = "23d93cac-000f-5000-8000-126628f15141"
    refund_id = "23d93cac-000f-5000-8000-126628f15142"
    methods = []
    invoices = []
    invoice = {"test": False, "status": "pending", "id": payment_id}
    refund = {"id": refund_id, "status": "succeeded", "payment_id": payment_id}
    original = httpx.AsyncClient

    def gateway(request):
        """Подменяет API магазина и возвращает только состояние платёжного провайдера."""
        if request.url.path == "/v3/me":
            return httpx.Response(200, json={
                "account_id": "shop", "status": "enabled", "test": False, "payment_methods": methods,
            })
        if request.method == "POST":
            body = json.loads(request.content)
            assert body["capture"] is True and body["payment_method_data"] == {"type": "bank_card"}
            assert body["confirmation"]["type"] == "redirect"
            invoices.append(request.headers["Idempotence-Key"])
            invoice.update(
                amount=body["amount"], metadata=body["metadata"],
                payment_method={"type": "bank_card", "card": {"holder": "PRIVATE_CARD_DATA"}},
                confirmation={"confirmation_url": "https://yoomoney.ru/checkout/example"},
            )
        if request.url.path == f"/v3/refunds/{refund_id}":
            return httpx.Response(200, json=refund)
        assert request.url.path in {"/v3/payments", f"/v3/payments/{payment_id}"}
        return httpx.Response(200, json=invoice)

    def create_client(**kwargs):
        """Не допускает обращения к реальному магазину."""
        return original(transport=httpx.MockTransport(gateway), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", create_client)
    async with original(transport=browser, base_url="http://local") as client:
        path, csrf = await _make_order(client, session, bot_id, "bank_card")
        assert (await client.post(path + "/pay", data={"csrf": csrf})).status_code == 502
        assert not invoices
        methods.append("bank_card")
        for _ in range(2):
            assert (await client.post(path + "/pay", data={"csrf": csrf})).status_code == 303
        assert len(invoices) == 1
        callback = f"/webhooks/payments/yookassa/{bot_id}"
        signal = {"event": "payment.succeeded", "object": {"id": payment_id, "status": "succeeded", "card": "PRIVATE_CARD_DATA"}}
        assert (await client.post(callback, json=signal)).json()["payment_status"] == "pending"
        assert (await client.get(path + "/pdf")).status_code == 404
        if cancel:
            invoice["status"] = "canceled"
            signal["event"] = "payment.canceled"
            assert (await client.post(callback, json=signal)).json()["order_status"] == "cancelled"
            cancelled = (await client.get(path)).raise_for_status().text
            assert "Платёж отменён." in cancelled and DOWNLOAD_HINT not in cancelled
            assert (await session.scalars(select(Report))).all() == []
            return
        invoice.update(status="succeeded", paid=False)
        assert (await client.post(callback, json=signal)).status_code == 403
        invoice.update(paid=True)
        for duplicate in (False, True):
            result = (await client.post(callback, json=signal)).raise_for_status().json()
            assert result["duplicate"] is duplicate and result["order_status"] == "completed"
        assert (await client.get(path + "/pdf")).content.startswith(b"%PDF")
        ready = (await client.get(path)).raise_for_status().text
        assert f'href="{path}/pdf"' in ready and ready.count(DOWNLOAD_HINT) == 1
        payment = (await session.scalars(select(Payment))).one()
        assert "PRIVATE_CARD_DATA" not in json.dumps(payment.raw_payload)
        reversal = {"event": "refund.succeeded", "object": {"id": refund_id}}
        refund["amount"] = {"value": "1.00", "currency": "RUB"}
        assert (await client.post(callback, json=reversal)).status_code == 403
        assert (await client.get(path + "/pdf")).status_code == 200
        refund["amount"] = invoice["amount"]
        for notice in (reversal, reversal, signal):
            assert (await client.post(callback, json=notice)).json()["order_status"] == "refunded"
        assert (await client.get(path + "/pdf")).status_code == 404
        assert (await session.scalars(select(Report))).one().status == "refunded"
        refunded = (await client.get(path)).raise_for_status().text
        assert "Возврат подтверждён. Доступ к отчёту закрыт." in refunded
        assert DOWNLOAD_HINT not in refunded and f'href="{path}/pdf"' not in refunded
