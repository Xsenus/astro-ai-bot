"""Проверяет персональные пробы и отдельное оформление заказа в Telegram."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from itertools import count
from pathlib import Path
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import httpx
from aiogram import Bot
from aiogram.methods import AnswerCallbackQuery, SendDocument, SendInvoice, SendMessage, SendPhoto
from aiogram.types import Update
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.handlers.report_trials import TrialChoice
from app.bot.keyboards.products import TrialCheckoutChoice
from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.admin_log import AdminLog
from app.models.birth_profile import BirthProfile
from app.models.bot import BotPaymentSetting
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.report import AIGeneration, Report
from app.models.report_practice import ReportPracticeProgress
from app.models.saved_report_trial import SavedReportTrial
from app.models.user import User
from app.services.admin.secrets import encrypt_json
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.bot_manager import BotManager
from app.services.bots.token_crypto import TokenCrypto
from app.services.reports.samples import report_sample_worksheet_file
from app.services.reports.saved_trials import normalized_trial_note
from app.services.telegram.dry_run import DryRunTelegramSession
from tests.test_miniapp_checkout import TOKEN, signed_init_data


async def test_trials_are_private_and_use_the_paid_program_without_creating_an_order(
    session, seeded_bot, monkeypatch, tmp_path,
):
    """Проводит владельца через все программы, пробу для двоих и тестовую оплату."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    seeded_bot.telegram_username = "fixture_resume_bot"
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    foreign = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Чужая анкета"))
    primary = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Анна, первая", "14.08.1992", "08:45", "Новосибирск",
    ))
    second = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Игорь, вторая", "10.07.1990", None, "Новосибирск",
    ))
    await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Лёва, ребёнок", f"02.02.{date.today().year - 8}", None, "Новосибирск",
    ))
    other = await flow.create_birth_profile(seeded_bot.id, foreign.id, BirthProfileInput(
        "Чужая анкета", "12.01.1987", "08:05", "Томск",
    ))
    finance_product = Product(
        bot_id=seeded_bot.id, code="finance_report", title="Финансы", description="Финансы",
        price=Decimal("599"), currency="RUB", is_active=True, sort_order=20,
    )
    session.add(finance_product)
    await session.commit()

    transport = DryRunTelegramSession()
    mocked = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", mocked)
    bot = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def feed(value, *, callback=False, actor=12345, group=False):
        """Передаёт тестовое обновление диспетчеру и возвращает вызовы Telegram."""
        start = mocked.await_count
        number = next(serial)
        user = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {"message_id": number, "date": int(datetime.now(UTC).timestamp()), "from": user,
                   "chat": {"id": -12 if group else actor, "type": "group" if group else "private"},
                   "text": "Кнопка" if callback else value}
        data = {"update_id": number}
        if callback:
            data["callback_query"] = {"id": str(number), "from": user, "message": message,
                                      "chat_instance": "trials", "data": value}
        else:
            data["message"] = message
        await dispatcher.feed_update(bot, Update.model_validate(data, context={"bot": bot}))
        return [call.args[1] for call in mocked.await_args_list[start:]]

    def button(message, starts_with):
        """Находит кнопку по началу её подписи."""
        return next(item.callback_data for row in message.reply_markup.inline_keyboard
                    for item in row if item.text.startswith(starts_with))

    async def press(message, label):
        """Нажимает кнопку из полученного сообщения."""
        return (await feed(button(message, label), callback=True))[-1]

    try:
        help_question = "Почему не получается сохранить время рождения?"
        advice = (await feed(help_question))[-1]
        assert "местное время" in advice.text and "08:45" in advice.text and "/profile" in advice.text
        assert "Шаг 1" in (await feed("/profile"))[-1].text
        assert "Шаг 2" in (await feed("Анна"))[-1].text
        hint = (await feed("В каком формате указать дату рождения?"))[-1]
        assert "10 июля 1992" in hint.text
        assert "Шаг 3" in (await feed("10 июля 1992"))[-1].text
        hint = (await feed(help_question))[-1]
        assert "без четверти девять утра" in hint.text
        assert "Шаг 4" in (await feed("без четверти девять утра"))[-1].text
        await feed("/cancel")
        reports = (await feed("/reports"))[-1]
        assert "Тестовая оплата без списания" in reports.text
        timed = (await feed("report_sample:finance_report", callback=True))[-1]
        partial = await press(timed, "Пример без точного времени")
        assert partial.document.filename == "astro-primer-finance_report_date_only.pdf"
        assert "Время рождения неизвестно" in partial.caption
        sheet = await press(partial, "Рабочий лист")
        assert sheet.document.filename == "astro-list-finance_report_date_only.pdf"
        assert Path(sheet.document.path) == report_sample_worksheet_file("finance_report_date_only")
        assert Path(sheet.document.path).read_bytes().startswith(b"%PDF")
        examples = (await feed("/samples"))[-1]
        finance_examples = await press(examples, "💰")
        assert len(finance_examples.reply_markup.inline_keyboard) == 7
        for task, code in (("Проверить идею дохода", "finance_report_income"),
                           ("Уточнить условия работы", "finance_report_work")):
            demo = await press(finance_examples, task + " · точное время")
            assert demo.document.filename == f"astro-primer-{code}.pdf"
            with Path(demo.document.path).open("rb") as pdf:
                assert pdf.read(4) == b"%PDF"
            assert task in demo.caption
            untimed = await press(demo, "Пример без точного времени")
            assert untimed.document.filename == f"astro-primer-{code}_date_only.pdf" and task in untimed.caption
            assert button(untimed, "Тот же пример с точным временем") == f"report_sample:{code}"
        methodology = await press(reports, "ⓘ Как строится отчёт")
        assert "Astronomy Engine" in methodology.text and "внешний ИИ выключен" in methodology.text
        assert "База проекта хранит анкеты" in methodology.text and "/sky" in methodology.text
        assert "Отдельный справочник" in methodology.text and "Новый период можно рассчитать" in methodology.text
        assert "Одна анкета, два периода «Финансов»" in methodology.text
        assert len(methodology.text.encode("utf-16-le")) // 2 <= 4096
        assert "Новосибирск и дату 05.01.2000" in methodology.text
        assert "22.01.2026" in methodology.text and "сумму и число операций" in methodology.text
        assert "Два примера отчёта «Финансы»" in methodology.text and "Первый аспект с подходящей темой" in methodology.text
        assert len(methodology.text) <= 4096
        assert len(methodology.reply_markup.inline_keyboard) == 1
        sky = await press(methodology, "🌙 Небо сегодня")
        assert "Небо сегодня" in sky.text and "Astronomy Engine" in sky.text and "UTC" in sky.text
        assert "Положения на момент расчёта" in sky.text
        assert sky.reply_markup is None
        for query in (
            "Откуда берутся данные для отчёта?", "Как собирается финансовый отчёт?",
            "Используете ИИ для подготовки отчётов?", "У вас есть БД, по которой вы прогнозируете?",
            "В отчёте актуальная информация?", "ИИ генерирует отчёт?",
        ):
            assert (await feed(query))[-1].text == methodology.text
        combined = (await feed("У нас сейчас много шаблонов? Есть какая-то БД, по которой мы прогнозируем?"))[-1]
        assert combined.text == methodology.text
        assert "Все 20 оформлений" in combined.text
        assert button(combined, "Посмотреть обложки") == "cover_gallery"
        with monkeypatch.context() as report_method_settings:
            report_method_settings.setattr(settings, "miniapp_public_url", "https://miniapp.example")
            shared_method = (await feed("Как рассчитывается натальная карта?", group=True))[-1]
            sky_link = shared_method.reply_markup.inline_keyboard[1][0]
            assert sky_link.text == "Сравнить расстояние до Луны"
            moon_url = urlsplit(sky_link.url)
            moon_query = parse_qs(moon_url.query)
            first = date.fromisoformat(moon_query["on"][0])
            assert moon_url.netloc == "miniapp.example" and moon_url.path == f"/miniapp/{seeded_bot.id}"
            assert moon_query["view"] == ["sky"]
            assert moon_query["compare_on"] == [(first + timedelta(days=10)).isoformat()]
            assert len(shared_method.reply_markup.inline_keyboard) == 3
            example_link = shared_method.reply_markup.inline_keyboard[2][0]
            assert example_link.url == f"https://miniapp.example/miniapp/{seeded_bot.id}?view=sky&on=2026-01-22&at=03%3A30"
            assert shared_method.chat_id == -12 and "Astronomy Engine" in shared_method.text
            private_method = await press(reports, "ⓘ Как строится отчёт")
            calendar = private_method.reply_markup.inline_keyboard[2][0]
            assert calendar.web_app.url == f"https://miniapp.example/miniapp/{seeded_bot.id}?view=personal-calendar"
            timing = private_method.reply_markup.inline_keyboard[3][0]
            assert timing.web_app.url == f"https://miniapp.example/miniapp/{seeded_bot.id}?view=birth-time"
            report_method_settings.setattr(settings, "astro_ephemeris_enabled", False)
            demo = (await feed("Откуда вы берёте данные?"))[-1]
            assert "демонстрационный режим" in demo.text and "Astronomy Engine" not in demo.text
            assert "05.01.2000" not in demo.text
            assert "22.01.2026" not in demo.text
            assert "Два примера отчёта «Финансы»" not in demo.text
            assert len(demo.reply_markup.inline_keyboard) == 2
        privacy = (await feed("ИИ использует мои данные?"))[-1]
        assert not privacy.text.startswith("Как строится отчёт")
        comparison = await press(reports, "Сравнить отчёты")
        assert "Финансы · 599 RUB" in comparison.text and "Соляр" in comparison.text
        assert len(comparison.reply_markup.inline_keyboard) == 6
        only_two = (await feed("Чем VIP отличается от соляра?"))[-1]
        assert len(only_two.reply_markup.inline_keyboard) == 2
        assert "Планер" in only_two.text or "планер" in only_two.text
        assert "до следующего" in only_two.text and "30 дней с даты расчёта" in only_two.text
        finance_info = (await feed("Что входит в финансовый отчёт?"))[-1]
        assert "599 RUB" in finance_info.text and "Рабочий лист для двух замеров" in finance_info.text
        assert "При неизвестном времени" in finance_info.text and "12 месяцев" in finance_info.text
        assert "Период расчёта" in finance_info.text and "30 дней с даты расчёта" in finance_info.text
        assert (await feed("На какой период финансовый отчёт?"))[-1].text == finance_info.text
        assert (await press(comparison, "💰 Финансы")).text == finance_info.text
        finance_options = await press(finance_info, "Примеры по финансовым задачам")
        assert isinstance(await press(finance_options, "Разобраться с расходами · точное время"), SendDocument)
        info_trial = TrialChoice.unpack(button(finance_info, "Попробовать бесплатно"))
        assert info_trial.product_id == finance_product.id
        covers = (await feed("Какие обложки можно выбрать?"))[-1]
        assert "20 оформлений" in covers.text and button(covers, "Посмотреть обложки") == "cover_gallery"
        cover_gallery = await press(covers, "Посмотреть обложки")
        assert isinstance(cover_gallery, SendPhoto)
        assert sum(map(len, cover_gallery.reply_markup.inline_keyboard)) == 20
        styled_menu = await press(cover_gallery, "Кассопея")
        assert "Оформление PDF · Кассопея" in styled_menu.text
        assert (await feed("У вас много шаблонов PDF?"))[-1].text == covers.text
        assert "/my_reports" in (await feed("Где мой PDF?"))[-1].text
        shared_info = (await feed("Сколько стоит финансовый отчёт?", group=True))[-1]
        assert "599 RUB" in shared_info.text and "/try" in shared_info.text
        assert all(not item.callback_data.startswith(("product:", "trial:"))
                   for row in shared_info.reply_markup.inline_keyboard for item in row)
        menu = await press(reports, "✨ Попробовать")
        assert (await feed("/try"))[-1].text == menu.text
        samples = (await feed("/samples"))[-1]
        assert (await press(samples, "✨ Попробовать")).text == menu.text
        assert len(menu.reply_markup.inline_keyboard) == 5

        finance_profiles = await press(menu, "💰 Финансы")
        assert (await press(finance_info, "Попробовать бесплатно")).text == finance_profiles.text
        assert finance_profiles.protect_content
        finance = await press(finance_profiles, "Анна, первая")
        assert finance.protect_content and finance.parse_mode is None
        assert "бесплатная проба" in finance.text and "Что записать" in finance.text and "Личный месяц" in finance.text
        assert "Как получились расчёты" in finance.text and "Личный год" in finance.text
        assert finance.text.count("Задание личного месяца") == 1
        date_only_finance = await press(finance_profiles, "Игорь")
        assert "устойчивые" in date_only_finance.text
        assert all(field in date_only_finance.text for field in ("Первый замер", "Обычные расходы, ₽", "Число покупок"))
        assert isinstance(await press(finance, "Открыть пример PDF"), SendDocument)
        old_read = f"trial:read:{finance_product.id}:{primary.id}:0:0"
        assert (await feed(old_read, callback=True))[-1].text == finance.text

        work_sample = await press(finance_examples, "Уточнить условия работы · по дате и городу")
        work_profiles = await press(work_sample, "Попробовать на своей анкете")
        assert work_profiles.protect_content and "Задача · Уточнить условия работы" in work_profiles.text
        assert button(work_profiles, "➕ Добавить анкету")
        work_selection = button(work_profiles, "Игорь")
        assert TrialChoice.unpack(work_selection).focus == "work"
        with monkeypatch.context() as miniapp_settings:
            miniapp_settings.setattr(settings, "miniapp_public_url", "https://miniapp.example")
            work_trial = await press(work_profiles, "Игорь")
            assert work_trial.protect_content and "Одна рабочая договорённость" in work_trial.text
            assert "Число уточнений" in work_trial.text and "устойчивые" in work_trial.text
            assert button(work_trial, "Открыть пример PDF") == "report_sample:finance_report_work_date_only"
            work_link = next(item.web_app.url for row in work_trial.reply_markup.inline_keyboard for item in row if item.web_app)
            assert parse_qs(urlsplit(work_link).query) == {
                "view": ["report-trial"], "product": [str(finance_product.id)],
                "profile": [str(second.id)], "finance_focus": ["work"],
            }
        work_checkout = TrialCheckoutChoice.unpack(button(work_trial, "К настройкам заказа"))
        assert work_checkout.focus == "work" and work_checkout.profile_id == second.id
        for actor, group in ((67890, False), (12345, True)):
            for callback in (work_selection, work_checkout.pack()):
                denied, = await feed(callback, callback=True, actor=actor, group=group)
                assert isinstance(denied, AnswerCallbackQuery) and denied.show_alert

        income_sample = await press(finance_examples, "Проверить идею дохода · по дате и городу")
        income_callback = button(income_sample, "Попробовать на своей анкете")
        focused_buyer = 77012422
        prompt = await feed(income_callback, callback=True, actor=focused_buyer)
        assert "Задача · Проверить идею дохода" in prompt[-2].text and "Шаг 1 из 4" in prompt[-1].text
        for answer in ("Марина", "14 августа 1992", "не знаю"):
            await feed(answer, actor=focused_buyer)
        replied = await feed("Новосибирск", actor=focused_buyer)
        assert replied[0].text == "Анкета сохранена."
        income_trial = replied[-1]
        assert "Одна идея и один клиент" in income_trial.text and income_trial.protect_content
        assert button(income_trial, "Открыть пример PDF") == "report_sample:finance_report_income_date_only"
        assert TrialCheckoutChoice.unpack(button(income_trial, "К настройкам заказа")).focus == "income"
        linked_focus = (await feed(f"/start try_{finance_product.id}_income", actor=focused_buyer))[-1]
        assert linked_focus.protect_content and "Проверить идею дохода" in linked_focus.text
        assert "Марина" in linked_focus.reply_markup.inline_keyboard[0][0].text
        invalid_focus = (await feed(f"/start try_{finance_product.id}_unknown", actor=focused_buyer))[-1]
        assert "проба недоступна" in invalid_focus.text

        relationship_profiles = await press(menu, "💞 Отношения")
        personal = await press(relationship_profiles, "Анна, первая")
        assert "Меркурий" in personal.text
        assert "Одна ясная просьба" in personal.text and "Факт ·" in personal.text
        partners = await press(personal, "Попробовать для двоих")
        assert all(not row[0].text.startswith("Анна") for row in partners.reply_markup.inline_keyboard)
        paired = await press(partners, "Игорь")
        assert paired.protect_content and "Две карты" in paired.text and "Личные месяцы для двоих" in paired.text
        assert all(field in paired.text for field in ("Десять минут для разговора", "Мой взгляд", "Взгляд партнёра", "Общий шаг"))
        assert "Задание личного месяца · Вопросы для двоих" in paired.text
        assert "Первая анкета · Личный год" in paired.text and "Вторая анкета · Личный год" in paired.text
        assert button(paired, "Открыть пример PDF") == "report_sample:relationship_pair_report"
        pair_checkout = TrialCheckoutChoice.unpack(button(paired, "К настройкам заказа"))
        assert (pair_checkout.profile_id, pair_checkout.partner_id) == (primary.id, second.id)
        invalid_trial = TrialChoice(action="read", product_id=pair_checkout.product_id, profile_id=primary.id,
                                    finance_focus="work")
        denied, = await feed(invalid_trial.pack(), callback=True)
        assert isinstance(denied, AnswerCallbackQuery) and denied.show_alert
        invalid_checkout = pair_checkout.model_copy(update={"focus": "work"})
        denied, = await feed(invalid_checkout.pack(), callback=True)
        assert isinstance(denied, AnswerCallbackQuery) and denied.show_alert
        with monkeypatch.context() as miniapp_settings:
            miniapp_settings.setattr(settings, "miniapp_public_url", "https://miniapp.example")
            linked = await press(partners, "Игорь")
            link = next(item.web_app.url for row in linked.reply_markup.inline_keyboard for item in row if item.web_app)
            destination = urlsplit(link)
            assert destination.netloc == "miniapp.example" and destination.path == f"/miniapp/{seeded_bot.id}"
            assert parse_qs(destination.query) == {
                "view": ["report-trial"], "product": [str(pair_checkout.product_id)],
                "profile": [str(primary.id)], "partner": [str(second.id)],
            }
            saved = (await feed("/my_trials"))[-1]
            assert saved.reply_markup.inline_keyboard[0][0].web_app.url.endswith("?view=trials")
            shared = (await feed("/my_trials", group=True))[-1]
            assert shared.reply_markup is None
        for actor, group in ((67890, False), (12345, True)):
            denied, = await feed(pair_checkout.pack(), callback=True, actor=actor, group=group)
            assert isinstance(denied, AnswerCallbackQuery) and denied.show_alert
        invalid = pair_checkout.model_copy(update={"partner_id": other.id})
        denied, = await feed(invalid.pack(), callback=True)
        assert isinstance(denied, AnswerCallbackQuery) and denied.show_alert

        child_profiles = await press(menu, "🌱 Детский")
        assert len(child_profiles.reply_markup.inline_keyboard) == 2
        child = await press(child_profiles, "Лёва")
        assert all(field in child.text for field in (
            "Одна ситуация", "Лист наблюдений", "Как обычно · 1", "С изменением · 1", "Решение на следующую неделю",
        ))
        child_menu = await press(examples, "🌱 Детский")
        child_pdf = await press(child_menu, "Пауза после нагрузки · по дате и городу")
        assert child_pdf.document.filename == "astro-primer-child_report_rest_date_only.pdf"
        assert "Ситуация · Пауза после нагрузки" in child_pdf.caption
        child_sheet = await press(child_pdf, "Рабочий лист · 1 стр.")
        assert child_sheet.document.filename == "astro-list-child_report_rest_date_only.pdf"
        assert "Ситуация · Пауза после нагрузки" in child_sheet.caption
        child_pdf_trial = await press(child_pdf, "Попробовать на своей анкете")
        assert "Ситуация · Пауза после нагрузки" in child_pdf_trial.text
        child_ages = await press(child_pdf, "Примеры упражнений по возрасту")
        assert len(child_ages.reply_markup.inline_keyboard) == 4
        teen = await press(child_ages, "От 12 до 17 лет")
        child_example = await press(teen, "Пауза после нагрузки")
        assert "после обычного учебного" in child_example.text and "Предложите короткую паузу" not in child_example.text
        choice = button(child_example, "Попробовать эту ситуацию")
        assert TrialChoice.unpack(choice).focus == "rest"
        denied, = await feed(choice, callback=True, group=True)
        assert isinstance(denied, AnswerCallbackQuery) and denied.show_alert
        selected_child = (await feed(choice, callback=True))[-1]
        assert selected_child.protect_content and "Ситуация · Пауза после нагрузки" in selected_child.text
        assert "Анна, первая" not in str(selected_child.reply_markup)
        with monkeypatch.context() as miniapp_settings:
            miniapp_settings.setattr(settings, "miniapp_public_url", "https://miniapp.example")
            child_trial = await press(selected_child, "Лёва")
            assert "Возраст для упражнения · от 6 до 11 лет" in child_trial.text
            assert "после школы или кружка" in child_trial.text and "Предложите короткую паузу" in child_trial.text
            link = next(item.web_app.url for row in child_trial.reply_markup.inline_keyboard for item in row if item.web_app)
            assert parse_qs(urlsplit(link).query)["child_focus"] == ["rest"]
        child_checkout = TrialCheckoutChoice.unpack(button(child_trial, "К настройкам заказа"))
        assert child_checkout.focus == "rest"
        assert "Пауза после нагрузки" in (await feed(f"/start try_{child_checkout.product_id}_rest"))[-1].text
        with monkeypatch.context() as calendar_guard:
            def extra_yearly_calendar(*_args, **_kwargs):
                """Обнаруживает запуск полного календаря при открытии пробы."""
                raise AssertionError("Полный годовой календарь не нужен для пробной карточки")

            calendar_guard.setattr("app.services.astro.ephemeris.solar_cycle_calendar", extra_yearly_calendar)
            for label in ("☀️ Соляр", "🌌 VIP"):
                solar_profiles = await press(menu, label)
                assert len(solar_profiles.reply_markup.inline_keyboard) == 2
                solar = await press(solar_profiles, "Анна, первая")
                assert "Ближайший соляр · Новосибирск" in solar.text and "Карта соляра · Солнце" in solar.text
                if label == "☀️ Соляр":
                    assert all(field in solar.text for field in ("Приоритет на квартал", "Первый шаг", "Дата сверки"))

        own = button(finance_profiles, "Анна, первая")
        pair_choice = TrialChoice.unpack(button(partners, "Игорь"))
        assert TrialChoice.unpack(own).profile_id == pair_choice.profile_id == primary.id
        assert pair_choice.partner_id == second.id
        pair_choice.partner_id = other.id
        for data, actor, group in ((own, 67890, False), (own, 12345, True), (pair_choice.pack(), 12345, False)):
            denied, = await feed(data, callback=True, actor=actor, group=group)
            assert isinstance(denied, AnswerCallbackQuery) and denied.show_alert
        for model in (Order, Payment, Report, AIGeneration):
            assert await session.scalar(select(func.count()).select_from(model)) == 0

        mock = await session.scalar(select(BotPaymentSetting).where(
            BotPaymentSetting.bot_id == seeded_bot.id, BotPaymentSetting.provider == "mock",
        ))
        mock.is_active = False
        seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
        stars = BotPaymentSetting(
            bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
            settings_encrypted=encrypt_json({"test_mode": False, "prices_xtr": {"finance_report": 101}}),
        )
        session.add(stars)
        await session.commit()
        with monkeypatch.context() as paid_checkout:
            paid_checkout.setattr(settings, "allow_live_payment_calls", True)
            paid_checkout.setattr(settings, "allow_live_telegram_calls", True)
            paid_checkout.setattr(settings, "bot_test_mode", False)
            blocked = (await feed("/reports"))[-1]
            assert "пока недоступна" in blocked.text
            assert "Финансы" in blocked.text and "Отношения" in blocked.text
            assert not any(item.callback_data.startswith("product:") for row in blocked.reply_markup.inline_keyboard
                           for item in row)
            assert "Примеры PDF" in " ".join(item.text for row in blocked.reply_markup.inline_keyboard for item in row)
            disabled_trial = await press(finance_profiles, "Анна, первая")
            assert "бесплатная проба" in disabled_trial.text
            assert not any(item.callback_data.startswith("product:") for row in disabled_trial.reply_markup.inline_keyboard
                           for item in row)
            link_code = TrialChoice.unpack(own).product_id
            from_browser = f"/start try_{link_code}"
            assert "личном чате" in (await feed(from_browser, group=True))[-1].text
            from_link = (await feed(from_browser))[-1]
            assert from_link.protect_content and "Финансы · бесплатная проба" in from_link.text
            assert button(from_link, "Анна, первая") == own and "Чужая анкета" not in str(from_link.reply_markup)
            new_buyer = 77123450
            assert "проба недоступна" in (await feed("/start try_2147483648", actor=new_buyer))[-1].text
            prompt = await feed(from_browser, actor=new_buyer)
            assert "Финансы · бесплатная проба" in prompt[0].text and "Шаг 1 из 4" in prompt[-1].text
            for answer in ("Марина", "14 августа 1992", "8:45 утра"):
                await feed(answer, actor=new_buyer)
            selected_trial = await feed("Новосибирск", actor=new_buyer)
            assert selected_trial[0].text == "Анкета сохранена."
            result = selected_trial[-1]
            assert "Финансы · бесплатная проба" in result.text and "Анкета · Марина" in result.text
            assert result.protect_content and button(result, "Открыть пример PDF") == "report_sample:finance_report"
            assert not any(item.callback_data.startswith(("product:", "trial_order:"))
                           for row in result.reply_markup.inline_keyboard for item in row if item.callback_data)
            assert await session.scalar(select(func.count()).select_from(BirthProfile).join(
                User, BirthProfile.user_id == User.id,
            ).where(User.telegram_id == new_buyer)) == 1
            for model in (Order, Payment, Report, AIGeneration):
                assert await session.scalar(select(func.count()).select_from(model)) == 0
            stale = await press(finance, "К настройкам заказа")
            assert "пока недоступна" in stale.text
            assert await session.scalar(select(func.count()).select_from(Order)) == 0
            seeded_bot.terms_url = "https://shop.example/terms/v1"
            await session.commit()
            available = (await feed("/reports"))[-1]
            payable = [item.text for row in available.reply_markup.inline_keyboard for item in row
                       if item.callback_data.startswith("product:")]
            assert payable == ["💰 Финансы · 101 ⭐"]
            stars_info = (await feed("Сколько стоит финансовый отчёт?"))[-1]
            assert "101 ⭐" in stars_info.text and button(stars_info, "Перейти к оформлению") == f"product:{finance_product.id}"
            assert (await press(comparison, "💰 Финансы")).text == stars_info.text
            assert "Прочитай условия покупки" in (await press(available, "💰 Финансы")).text
            terms = await press(work_trial, "К настройкам заказа")
            assert "Прочитай условия покупки" in terms.text
            seeded_bot.terms_url = "https://shop.example/terms/v2"
            await session.commit()
            updated_terms = await press(terms, "Принимаю условия")
            checkout = await press(updated_terms, "Принимаю условия")
            assert "Игорь, вторая" in checkout.text and "Задача из пробы · Уточнить условия работы" in checkout.text
            same_task = await press(checkout, "Выбрать другую анкету")
            assert "Задача · Уточнить условия работы" in same_task.text
            preferred = await press(checkout, "Продолжить")
            assert preferred.reply_markup.inline_keyboard[0][0].text == "Продолжить · Уточнить условия работы"
            assert button(preferred, "Проверить идею дохода")
            assert await session.scalar(select(func.count()).select_from(Order)) == 0
        await session.delete(stars)
        mock.is_active = True
        seeded_bot.terms_url = None
        await session.commit()

        checkout = await press(finance, "К настройкам заказа")
        assert "Анна, первая" in checkout.text and "Игорь, вторая" not in checkout.text
        assert await session.scalar(select(func.count()).select_from(Order)) == 0
        focus = await press(checkout, "Продолжить")
        pending = await press(focus, "Стандартный план")
        payment = button(pending, "✅ Оплатить тестово")
        order_id = await session.scalar(select(Order.id))
        resume = f"/start order-{order_id}"
        status = (await feed("/paysupport"))[-1]
        assert status.reply_markup.inline_keyboard[0][0].url == f"https://t.me/fixture_resume_bot?start=order-{order_id}"
        assert "личном чате" in (await feed(resume, group=True))[-1].text
        assert "недоступен" in (await feed(resume, actor=67890))[-1].text
        with monkeypatch.context() as checkout_disabled:
            checkout_disabled.setattr(settings, "app_env", "production")
            checkout_disabled.setattr(settings, "allow_mock_provider_in_production", False)
            assert "недоступен" in (await feed(resume))[-1].text
            assert "касса сейчас недоступна" in (await feed(payment, callback=True))[-1].text
        stored_order = await session.get(Order, order_id)
        stored_order.status = "cancelled"
        await session.commit()
        assert "недоступен" in (await feed(resume))[-1].text
        assert "счёт закрыт" in (await feed(payment, callback=True))[-1].text
        stored_order.status = "awaiting_payment"
        stored_order.web_payment_method = "sbp"
        await session.commit()
        assert "недоступен" in (await feed(resume))[-1].text
        stored_order.web_payment_method = None
        await session.commit()
        for _ in range(2):
            reopened = (await feed(resume))[-1]
            assert "Тестовая оплата без списания" in reopened.text
            assert button(reopened, "✅ Оплатить тестово") == payment
        assert await session.scalar(select(func.count()).select_from(Order)) == 1
        assert await session.scalar(select(func.count()).select_from(Payment)) == 1
        assert await session.scalar(select(func.count()).select_from(Report)) == 0
        first = await feed(payment, callback=True)
        second_confirmation = await feed(payment, callback=True)
        assert any(isinstance(method, SendMessage) and "PDF уже в чате" in method.text for method in first)
        assert any(isinstance(method, SendMessage) and "уже подтверждён" in method.text for method in second_confirmation)
        assert "недоступен" in (await feed(resume))[-1].text
        report = await session.scalar(select(Report))
        assert report.status == "ready"
        assert report.telegram_pdf_attempt_count == 1 and report.telegram_pdf_delivery == "simulated"
        assert Path(report.pdf_file_path).read_bytes().startswith(b"%PDF-")
        delivery = (await session.scalars(select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated"))).one()
        assert delivery.payload["type"] == "document" and delivery.payload["file_path"] == report.pdf_file_path
        assert report.chart_data["practice_plan"][0]["action"] in finance.text

        confirmation = await press(paired, "К настройкам заказа")
        assert confirmation.protect_content and "Анна, первая" in confirmation.text and "Игорь, вторая" in confirmation.text
        assert await session.scalar(select(func.count()).select_from(Order)) == 1
        pending_pair = await press(confirmation, "Продолжить")
        pair_order = await session.scalar(select(Order).where(Order.partner_profile_id == second.id))
        assert pair_order is not None and pair_order.birth_profile_id == primary.id
        pair_payment = button(pending_pair, "✅ Оплатить тестово")
        await feed(pair_payment, callback=True)
        await feed(pair_payment, callback=True)
        pair_report = await session.scalar(select(Report).where(Report.order_id == pair_order.id))
        assert pair_report.status == "ready" and pair_report.telegram_pdf_attempt_count == 1

        work_confirmation = await press(work_trial, "К настройкам заказа")
        assert work_confirmation.protect_content and "Задача из пробы · Уточнить условия работы" in work_confirmation.text
        work_focus = await press(work_confirmation, "Продолжить")
        assert await session.scalar(select(func.count()).select_from(Order)) == 2
        preferred = work_focus.reply_markup.inline_keyboard[0][0]
        assert preferred.text == "Продолжить · Уточнить условия работы"
        work_pending = (await feed(preferred.callback_data, callback=True))[-1]
        work_payment = button(work_pending, "✅ Оплатить тестово")
        for _ in range(2):
            await feed(work_payment, callback=True)
        work_order = await session.scalar(select(Order).where(Order.finance_focus == "work"))
        assert work_order is not None and work_order.birth_profile_id == second.id
        work_report = await session.scalar(select(Report).where(Report.order_id == work_order.id))
        assert work_report.status == "ready" and work_report.telegram_pdf_attempt_count == 1
        assert work_report.chart_data["finance_worksheet"]["focus"] == "work"
        assert work_report.chart_data["practice_plan"][0]["action"] in work_trial.text
        assert Path(work_report.pdf_file_path).read_bytes().startswith(b"%PDF-")

        child_order_options = await press(child_trial, "К настройкам заказа")
        assert "Ситуация из пробы · Пауза после нагрузки" in child_order_options.text
        child_options = await press(child_order_options, "Продолжить")
        assert child_options.reply_markup.inline_keyboard[0][0].text == "Продолжить · Пауза после нагрузки"
        child_pending = await press(child_options, "Продолжить · Пауза после нагрузки")
        child_payment = button(child_pending, "✅ Оплатить тестово")
        for _ in range(2):
            await feed(child_payment, callback=True)
        child_order = await session.scalar(select(Order).where(Order.child_focus == "rest"))
        child_report = await session.scalar(select(Report).where(Report.order_id == child_order.id))
        assert child_report.status == "ready" and child_report.telegram_pdf_attempt_count == 1
        assert child_report.chart_data["child_observations"]["age_band"] == "от 6 до 11 лет"
        assert child_report.chart_data["child_observations"]["focus_label"] == "Пауза после нагрузки"

        fresh = await press(finance_profiles, "Игорь")
        save = button(fresh, "Сохранить пробу")
        assert (await feed(save, callback=True, actor=67890))[-1].show_alert
        assert (await feed(save, callback=True, group=True))[-1].show_alert
        assert await session.scalar(select(func.count()).select_from(SavedReportTrial)) == 0
        saved_card = (await feed(save, callback=True))[-1]
        source = (await session.scalars(select(SavedReportTrial))).one()
        workshop = source.snapshot["trial"]
        assert workshop["step"]["title"] in fresh.text and workshop["step"]["action"] in saved_card.text
        assert saved_card.protect_content and source.profile_id == second.id
        assert await session.scalar(select(func.count()).select_from(Order)) == 4
        marker, first_metric, second_metric = workshop["worksheet"]["note_template"].splitlines()
        assert workshop["worksheet"]["measurement_focus"] == "spending"
        start_measure = button(saved_card, "Записать замеры")
        assert (await feed(start_measure, callback=True, actor=67890))[-1].show_alert
        first_question = await press(saved_card, "Записать замеры")
        assert first_question.protect_content and "Обычные расходы" in first_question.text
        assert "Проверь поле" in (await feed("-1"))[-1].text
        second_question = (await feed("2 350,50"))[-1]
        assert "Число покупок" in second_question.text
        assert "Введи целое число" in (await feed("3,5"))[-1].text
        draft = (await feed("5"))[-1]
        assert "2350,50" in draft.text and " · 5" in draft.text
        await session.refresh(source)
        assert source.text == ""
        saved_card = await press(draft, "Сохранить замеры")
        assert "2350,50" in saved_card.text and " · 5" in saved_card.text

        app = create_app()

        async def trial_session():
            """Использует одну тестовую сессию для чата и запросов Mini App."""
            yield session

        app.dependency_overrides[get_session] = trial_session
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://miniapp.example") as client:
            await session.refresh(source)
            path = f"/miniapp/{seeded_bot.id}/saved-trials/{source.id}"
            auth = {"X-Telegram-Init-Data": signed_init_data()}
            first_saved = (await client.get(path, headers=auth)).raise_for_status().json()
            assert first_saved["text"] == f"{marker}\n{first_metric} 2350.50\n{second_metric} 5"
            edit = await press(saved_card, "Изменить замеры")
            await press(edit, "Изменить · Обычные расходы")
            draft = (await feed("0"))[-1]
            prefix = "Наблюдение из Mini App."
            outside_note = f"{prefix}\n\n{marker}\n{first_metric} 777.25\n{second_metric} 3"
            updated = await client.put(path, headers=auth, json={"text": outside_note, "revision": first_saved["revision"]})
            assert updated.raise_for_status().json()["text"] == outside_note
            conflicts = await feed(button(draft, "Сохранить замеры"), callback=True)
            assert conflicts[0].show_alert and "изменился в другом окне" in conflicts[0].text
            comparison = conflicts[-1]
            assert " · 0" in comparison.text and "Сохранено сейчас · 777,25" in comparison.text
            assert "Число покупок · 3" in comparison.text
            saved_card = await press(comparison, "Сохранить мои изменения")
            await session.refresh(source)
            final = (await client.get(path, headers=auth)).raise_for_status().json()
            measurement_note = normalized_trial_note(workshop, f"{prefix}\n\n{marker}\n{first_metric} 0\n{second_metric} 3")
            assert final["text"] == measurement_note
            edit = await press(saved_card, "Изменить замеры")
            field = await press(edit, "Изменить · Число покупок")
            discarded = await press(field, "Очистить поле")
            assert "Число покупок · пока пусто" in discarded.text
            saved_card = await press(discarded, "Вернуться к пробе")
            assert "Число покупок · 3" in saved_card.text
        await feed(save, callback=True)
        assert (await session.scalars(select(SavedReportTrial).execution_options(populate_existing=True))).one().text == measurement_note
        journal = (await feed("/my_trials"))[-1]
        read = button(journal, "Финансы ·")
        assert (await feed(read, callback=True, actor=67890))[-1].show_alert
        opened = await press(journal, "Финансы ·")
        saved_checkout = button(opened, "К настройкам заказа")
        assert saved_checkout == f"trial_fin_buy:{source.id}"
        assert (await feed(saved_checkout, callback=True, actor=67890))[-1].show_alert
        confirmation = await press(opened, "К настройкам заказа")
        assert workshop["step"]["title"] in confirmation.text
        focus = await press(confirmation, "Продолжить")
        paid = await press(focus, "Продолжить сохранённое упражнение")
        assert workshop["step"]["title"] in paid.text
        saved_order = (await session.scalars(select(Order).where(Order.source_trial_id == source.id))).one()
        assert saved_order.finance_trial["step"] == workshop["step"] and saved_order.birth_profile_id == second.id
        pay = button(paid, "✅ Оплатить тестово")
        await feed(pay, callback=True)
        repeated = await feed(pay, callback=True)
        assert any(isinstance(item, SendMessage) and "уже подтверждён" in item.text for item in repeated)
        saved_report = (await session.scalars(select(Report).where(Report.order_id == saved_order.id))).one()
        assert saved_report.telegram_pdf_attempt_count == 1 and saved_report.status == "ready"
        assert saved_report.chart_data["practice_plan"][0]["action"] == workshop["step"]["action"]
        measure = (await feed(f"rexercise:{saved_report.id}:fin1", callback=True))[-1]
        transfer = await press(measure, "Перенести замер из пробы")
        assert " · 0" in transfer.text and " · 3" in transfer.text
        await press(transfer, "Сохранить ответы")
        progress = await session.get(ReportPracticeProgress, saved_report.id)
        assert f"{first_metric} 0" in progress.week_results[0]["text"]

        with monkeypatch.context() as stars_checkout:
            stars_checkout.setattr(settings, "allow_live_telegram_calls", True)
            stars_checkout.setattr(settings, "bot_test_mode", False)
            stars_checkout.setattr(settings, "telegram_api_test_environment", True)
            seeded_bot.terms_url = "https://shop.example/terms/finance"
            session.add(BotPaymentSetting(
                bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
                settings_encrypted=encrypt_json({"test_mode": True, "prices_xtr": {"finance_report": 101}}),
            ))
            await session.commit()
            terms = (await feed(saved_checkout, callback=True))[-1]
            confirmed = await press(terms, "Принимаю условия")
            focus = await press(confirmed, "Продолжить")
            invoice = await press(focus, "Продолжить сохранённое упражнение")
            assert isinstance(invoice, SendInvoice) and invoice.currency == "XTR"
            stars_order = (await session.scalars(select(Order).where(Order.currency == "XTR"))).one()
            assert stars_order.source_trial_id == source.id and stars_order.finance_trial == saved_order.finance_trial
            assert stars_order.terms_accepted_url == seeded_bot.terms_url
        await session.delete(source)
        await session.commit()
        assert (await feed(saved_checkout, callback=True))[-1].show_alert
    finally:
        await bot.session.close()
