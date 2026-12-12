"""Проверяет общую очередь купленных отчётов в личном Telegram."""

from datetime import UTC, date, datetime, timedelta
from functools import partial
from itertools import count
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

from aiogram import Bot
from aiogram.types import Update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.keyboards.main import BTN_REVIEWS
from app.config import settings
from app.models.report import Report
from app.models.report_aspect_note import ReportAspectNote
from app.models.report_practice import ReportPracticeProgress
from app.models.saved_report_trial import SavedReportTrial
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.astro.numerology import pair_numerology_snapshot
from app.services.astro.ephemeris import natal_ephemeris, report_chart_data
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.bot_manager import BotManager
from app.services.reports.chart_figure import chart_review
from app.services.reports.finance_worksheet import finance_trial_worksheet
from app.services.reports.interactive_practice import interactive_practice
from app.services.reports.month_journal import save_report_month_note
from app.services.reports.practice_exercises import finance_measurement_exercises, render_exercise_note
from app.services.reports.practice_plan import practice_plan
from app.services.reports.practice_queue import collect_practice_queue
from app.services.reports.solar_review import solar_month_planner
from app.services.telegram.dry_run import DryRunTelegramSession
from app.bot.handlers import weekly_overview
from tests.test_miniapp_checkout import TOKEN

NOW = datetime(2026, 12, 1, 18, tzinfo=UTC)
ZONE = "Asia/Novosibirsk"


async def test_personal_week_uses_local_dates_and_links_to_the_selected_profile(session, seeded_bot, monkeypatch):
    """Проверяет обзор, точные концы диапазона, переходы и изоляцию владельца."""
    class FixedDateTime(datetime):
        """Фиксирует момент после полуночи по времени анкеты."""

        @classmethod
        def now(cls, tz=None):
            """Возвращает контрольный момент в нужном часовом поясе."""
            return NOW.astimezone(tz)

    monkeypatch.setattr(weekly_overview, "datetime", FixedDateTime)
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example")
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    second = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой"))
    primary = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput("Анна", "14.08.1992", "08:45", "Новосибирск"))
    partner = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput("Олег", "10.07.1992", None, "Новосибирск"))
    foreign = await flow.create_birth_profile(seeded_bot.id, second.id, BirthProfileInput("Другая анкета", "01.05.1995", None, "Томск"))
    trials = [
        SavedReportTrial(
            user_id=profile.user_id, profile_id=profile.id, partner_id=shared.id if shared else None, fingerprint=title,
            snapshot={"title": title, "trial": {"step": {"title": "Следующий шаг"}}},
            text="Скрытая заметка", revision="a" * 32, review_on=date(2026, 12, day),
        )
        for profile, shared, title, day in (
            (primary, None, "Прошлая", 1), (primary, partner, "Общая", 8), (primary, None, "Вне недели", 9),
            (partner, None, "Только для Олега", 4), (foreign, None, "Чужая проба", 2),
        )
    ]
    session.add_all(trials)
    await session.commit()
    transport = DryRunTelegramSession()
    methods = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", methods)
    bot = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def feed(command, *, callback=False, actor=12345, group=False):
        """Передаёт команду или нажатие в диспетчер с тестовым транспортом."""
        number = next(serial)
        user = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {"message_id": number, "date": int(NOW.timestamp()), "from": user,
                   "chat": {"id": -12 if group else actor, "type": "group" if group else "private"},
                   "text": "Кнопка" if callback else command}
        if callback:
            data = {"callback_query": {"id": str(number), "from": user, "message": message,
                                       "chat_instance": "personal-week", "data": command}}
        else:
            message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(command)}]
            data = {"message": message}
        await dispatcher.feed_update(bot, Update.model_validate({"update_id": number, **data}, context={"bot": bot}))
        return methods.await_args.args[1]

    try:
        pick = await feed("/my_week")
        assert pick.protect_content and "Выбери анкету" in pick.text
        choices = {button.text.split(" · ")[0]: button.callback_data
                   for row in pick.reply_markup.inline_keyboard for button in row}
        week = await feed(choices["Анна"], callback=True)
        assert week.protect_content and "02.12–08.12.2026" in week.text
        assert "Ближайший аспект" in week.text and "Новосибирск" in week.text
        assert "Небо и твоя карта сейчас · 02.12, 01:00" in week.text
        assert "Венера · трин 120° к натальной точке «Луна». Отклонение от точного угла · 0,45°." in week.text
        assert "Сверка на этой неделе" in week.text and "Общая" in week.text
        assert "Сверка ждёт результата" in week.text and "Прошлая" in week.text
        assert not any(title in week.text for title in ("Только для Олега", "Чужая проба", "Вне недели", "Скрытая заметка"))
        urls = {button.text: button.web_app.url
                for row in week.reply_markup.inline_keyboard for button in row if button.web_app}
        daily_button = next(button for row in week.reply_markup.inline_keyboard for button in row if button.text == "К дневной записи")
        assert daily_button.callback_data == f"pday:{primary.id}:2026-12-02:0:0"
        assert parse_qs(urlsplit(urls["К аспекту в календаре"]).query)["transit_from"] == ["2026-12-02"]
        assert parse_qs(urlsplit(urls["Небо на минуту расчёта"]).query) == {
            "view": ["sky"], "on": ["2026-12-01"], "at": ["18:00"],
        }
        assert parse_qs(urlsplit(urls["К наблюдению в дневнике"]).query) == {
            "view": ["personal-calendar"], "profile": [str(primary.id)], "observe": ["2026-12-01T18:00Z"],
        }
        assert "Что попробовать сегодня" in week.text
        trial_buttons = [button for row in week.reply_markup.inline_keyboard for button in row
                         if button.text.endswith("К сверке пробы")]
        assert [item.text for item in trial_buttons] == ["08.12 · К сверке пробы", "01.12 · К сверке пробы"]
        trial_links = [button.web_app.url for button in trial_buttons]
        assert [parse_qs(urlsplit(link).query)["trial"] for link in trial_links] == [[str(trials[1].id)], [str(trials[0].id)]]
        date_only = await feed(choices["Олег"], callback=True)
        assert "Практика сегодня" in date_only.text and "Только для Олега" in date_only.text
        assert "временем рождения" in date_only.text and "Ближайший аспект" not in date_only.text
        assert "Небо и твоя карта сейчас" not in date_only.text
        assert not any(button.text == "К наблюдению в дневнике"
                       for row in date_only.reply_markup.inline_keyboard for button in row)
        assert "Анкета недоступна" in (await feed(choices["Анна"], callback=True, actor=67890)).text
        assert (await feed(choices["Анна"], callback=True, group=True)).show_alert
        assert "личном чате" in (await feed("/my_week", group=True)).text
        assert "заполни анкету" in (await feed("/my_week", actor=99999)).text
    finally:
        await bot.session.close()


async def test_native_queue_reopens_exact_review_and_refreshes_paid_progress(session, seeded_bot, monkeypatch):
    """Собирает все виды сверок, перелистывает и проверяет обновление после записи и возврата."""
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    monkeypatch.setattr("app.services.reports.practice_queue.collect_practice_queue", partial(collect_practice_queue, now=NOW))
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    other = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой покупатель"))
    partner = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput("Олег", "10.07.1992", "08:45", "Новосибирск"))

    async def report_for(code, title, *, snapshot=None, starts=None, started=False, paired=False, status="completed", user=owner):
        """Добавляет готовый отчёт с нужным видом и состоянием прогресса."""
        product = await ProductRepository(session).get_by_code(bot_id=seeded_bot.id, code=code)
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=user.id, product_id=product.id, amount=product.price,
            status=status, partner_profile_id=partner.id if paired else None,
        )
        report = Report(bot_id=seeded_bot.id, user_id=user.id, order_id=order.id, product_code=code, title=title,
                        chart_data={"practice_plan": practice_plan(code, paired=paired), **(snapshot or {})},
                        status="ready", pdf_file_path="fixture-report.pdf")
        session.add(report)
        await session.flush()
        if starts or started:
            plan = interactive_practice(report, None, paired=paired)
            session.add(ReportPracticeProgress(report_id=report.id, plan_key=plan.key, starts_on=starts, completed_mask=0))
        return report, order

    finance, _ = await report_for("finance_report", "Личные финансы", starts=date(2026, 12, 1), snapshot={
        "finance_calendar": {"timezone": ZONE, "start_date": "2026-12-01", "end_date": "2026-12-30", "events": [
            {"local_date": "2026-12-01", "topic": "Вчерашняя сверка", "question": "Уточни расход."},
            {"local_date": "2026-12-02", "topic": "Одна категория", "question": "Что показала выписка?"},
            {"local_date": "2026-12-12", "topic": "Рабочее время", "question": "Сколько часов ушло на задачу?"},
        ]},
    })
    first = date(2026, 12, 1)
    reviews = {"timezone": ZONE, "quarters": [
        {"number": q + 1, "title": "Сверка квартала", "action": "Сравни два замера.",
         "start_date": (first + timedelta(days=90 * q)).isoformat(),
         "end_date": (first + timedelta(days=90 * (q + 1))).isoformat(),
         "review_date": (first + timedelta(days=4 + 90 * q)).isoformat()}
        for q in range(4)
    ]}
    solar, solar_order = await report_for("solar_year_report", "Соляр на год", snapshot={
        "solar_reviews": reviews, "solar_months": solar_month_planner(reviews, date(1992, 7, 10)),
    })
    paired, paired_order = await report_for("relationship_report", "Совместный план", paired=True, snapshot={
        "pair_numerology": pair_numerology_snapshot(date(1990, 11, 4), partner.birth_date, ZONE, now=NOW),
    })
    older, _ = await report_for("child_report", "Первая анкета", started=True)
    newer, _ = await report_for("child_report", "Вторая анкета", started=True)
    awaited, _ = await report_for("finance_report", "Неоплаченный отчёт", started=True, status="awaiting_payment")
    newcomer, _ = await report_for("child_report", "Чужой первый шаг", user=other)
    await session.commit()

    transport = DryRunTelegramSession()
    methods = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", methods)
    bot = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def feed(value, *, callback=False, actor=12345, group=False):
        """Открывает команду или выбранную сверку через реальный диспетчер."""
        number = next(serial)
        user = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {"message_id": number, "date": int(datetime.now(UTC).timestamp()), "from": user,
                   "chat": {"id": -12 if group else actor, "type": "group" if group else "private"},
                   "text": "Кнопка" if callback else value}
        data = {"update_id": number}
        if callback:
            data["callback_query"] = {"id": str(number), "from": user, "message": message,
                                      "chat_instance": "reviews-queue", "data": value}
        else:
            data["message"] = message
        await dispatcher.feed_update(bot, Update.model_validate(data, context={"bot": bot}))
        return methods.await_args.args[1]

    def callbacks(message):
        """Берёт последовательность кнопок из ответа бота."""
        return [button.callback_data for row in message.reply_markup.inline_keyboard for button in row]

    def click(message, label):
        """Получает действие с заданной подписью."""
        return next(item.callback_data for row in message.reply_markup.inline_keyboard for item in row if item.text == label)

    try:
        returning = await feed("/start")
        assert returning.caption.startswith("С возвращением!") and returning.protect_content
        assert "Ближайшая сверка" in returning.caption and "Одна категория" in returning.caption
        assert click(returning, "К финансовой сверке") == f"rfin:{finance.id}:20261202"
        assert click(returning, "🗓 Все сверки") == "rqueue:1"
        assert "Шаг 1 из 4" in (await feed("/start", actor=67890)).text
        assert "личный чат" in (await feed("/start", group=True)).text
        month_from_home = await feed(click(returning, "🧭 Личный месяц"), callback=True)
        assert "Личный месяц" in month_from_home.text and "Олег" in month_from_home.text
        overview = await feed(BTN_REVIEWS)
        assert (await feed("/reviews")).text == overview.text
        assert overview.text.startswith("Ближайшие сверки") and "Сверки 1–5 из 6" in overview.text
        assert "Вчерашняя сверка" not in overview.text and f"#{awaited.id}" not in overview.text
        assert callbacks(overview)[:5] == [
            f"rfin:{finance.id}:20261202", f"rsolar:{solar.id}:1", f"rplan:{finance.id}:1",
            f"rmonth:{paired.id}:202612", f"rplan:{newer.id}:1",
        ]
        second = await feed(click(overview, "Дальше ›"), callback=True)
        assert "Сверки 6 из 6" in second.text and callbacks(second)[0] == f"rplan:{older.id}:1"
        assert (await feed(click(second, "‹ Назад"), callback=True)).text == overview.text
        assert (await feed("rqueue:1", callback=True, group=True)).show_alert
        assert "личном чате" in (await feed("/reviews", group=True)).text

        other_queue = await feed("rqueue:1", callback=True, actor=67890)
        assert other_queue.text.startswith("С чего начать") and f"rplan:{newcomer.id}:1" in callbacks(other_queue)
        assert "Личные финансы" not in other_queue.text
        assert "открытых сверок нет" in (await feed("/reviews", actor=99999)).text
        assert "rqueue:1" in callbacks(await feed("/my_reports"))

        linked_plan = await feed(f"/start plan_{finance.id}")
        scoped_callback = click(linked_plan, "Сверки этого отчёта")
        assert scoped_callback == f"rqueue:1:{finance.id}"
        scoped = await feed(scoped_callback, callback=True)
        assert scoped.text.startswith("Сверки этого отчёта")
        assert "Одна категория" in scoped.text and "Совместный план" not in scoped.text
        assert callbacks(scoped)[:2] == [f"rfin:{finance.id}:20261202", f"rplan:{finance.id}:1"]
        assert all(f":{solar.id}:" not in (item or "") for item in callbacks(scoped))
        assert click(scoped, "Обновить") == scoped_callback and click(scoped, "Все сверки") == "rqueue:1"
        assert (await feed(scoped_callback, callback=True, actor=67890)).text == "Сейчас открытых сверок по этому отчёту нет."
        assert (await feed(scoped_callback, callback=True, group=True)).show_alert

        fiscal = await feed(callbacks(overview)[0], callback=True)
        assert "02.12.2026" in fiscal.text and "Что показала выписка?" in fiscal.text
        initial_solar = await feed(callbacks(overview)[1], callback=True)
        assert "Период 1 из 12" in initial_solar.text
        month = await feed(callbacks(overview)[3], callback=True)
        assert "Вопросы для двоих" in month.text
        await feed(click(month, "Записать итог"), callback=True)
        private_result = "Личный итог совместного месяца."
        await feed(private_result)
        invite_callback = click(month, "Приглашение на сверку")
        invite = await feed(invite_callback, callback=True)
        pair_month = paired.chart_data["pair_numerology"]["months"][0]
        assert "31.12.2026" in invite.text and not invite.protect_content
        assert all(pair_month[person]["question"] in invite.text for person in ("first", "second"))
        assert all(secret not in invite.text for secret in (private_result, "Анна", "Олег", "https://"))
        assert invite.reply_markup.inline_keyboard[0][0].copy_text.text == invite.text
        assert click(invite, "К месяцу") == callbacks(overview)[3]
        assert (await feed(invite_callback, callback=True, actor=67890)).show_alert
        assert (await feed(invite_callback, callback=True, group=True)).show_alert

        await feed(click(fiscal, "Записать наблюдение"), callback=True)
        memo = "Заметка покупателя о своих расходах."
        await feed(memo)
        await feed(click(initial_solar, "Записать наблюдение"), callback=True)
        await feed("Личная запись о соляре.")
        week = await feed(f"rplan:{finance.id}:1", callback=True)
        marked = await feed(click(week, "Отметить выполнение"), callback=True)
        refreshed = await feed(click(marked, "К ближайшим сверкам"), callback=True)
        assert (await feed(click(overview, "Обновить"), callback=True)).text == refreshed.text
        current = callbacks(refreshed)
        assert f"rfin:{finance.id}:20261202" not in current and f"rfin:{finance.id}:20261212" in current
        assert f"rplan:{finance.id}:1" not in current and f"rplan:{finance.id}:2" in current
        assert f"rsolar:{solar.id}:1" not in current and f"rsolar:{solar.id}:2" in current
        assert f"rmonth:{paired.id}:202612" not in current and f"rmonth:{paired.id}:202701" in current
        scoped = await feed(scoped_callback, callback=True)
        assert f"rfin:{finance.id}:20261212" in callbacks(scoped)
        assert f"rfin:{finance.id}:20261202" not in callbacks(scoped) and memo not in scoped.text
        assert all(secret not in refreshed.text for secret in (memo, "Личная запись о соляре", "Личный итог совместного месяца"))
        after_review = await feed("/start")
        assert callbacks(after_review)[0] == current[0] and "Одна категория" not in after_review.caption
        assert memo not in after_review.caption

        paired.chart_data = {**paired.chart_data, "pair_numerology": pair_numerology_snapshot(
            date(1990, 11, 4), partner.birth_date, ZONE, now=NOW - timedelta(days=30),
        )}
        private_step = "Сверим рабочие графики до воскресенья."
        await save_report_month_note(session, paired.id, "2026-11", None, None, intention=private_step,
                                     review_on=date(2026, 11, 18))
        await session.commit()
        pending = await feed("/reviews")
        assert "Шаг без итога" in pending.text and private_step not in pending.text
        previous_callback = f"rmonth:{paired.id}:202611"
        assert click(pending, "1 · Дописать итог") == previous_callback
        previous_month = await feed(previous_callback, callback=True)
        assert "Ноябрь 2026" in previous_month.text and private_step not in previous_month.text
        shown = await feed(click(previous_month, "Показать запись"), callback=True)
        assert private_step in shown.text and shown.protect_content
        invitation = await feed(click(previous_month, "Приглашение на сверку"), callback=True)
        assert "18.11.2026" in invitation.text and private_step not in invitation.text
        await feed(click(previous_month, "Записать итог"), callback=True)
        await feed("Сравнили варианты и выбрали один.")
        completed = await feed("/reviews")
        assert previous_callback not in callbacks(completed) and f"rmonth:{paired.id}:202701" in callbacks(completed)
        paired_order.status = "refunded"
        await session.commit()
        assert (await feed(invite_callback, callback=True)).show_alert

        solar_order.status = "refunded"
        await session.commit()
        assert "Соляр на год" not in (await feed("/reviews")).text
        assert (await feed(f"rsolar:{solar.id}:2", callback=True)).show_alert

        monkeypatch.setattr(settings, "miniapp_public_url", "https://mini.example")
        seeded_bot.telegram_username = "astro_test_bot"
        natal = report_chart_data(natal_ephemeris({"birth_date": "1992-07-10", "birth_time": "08:45",
                                                   "birth_city": "Новосибирск"}, as_of=NOW.date()))
        finance.chart_data = {**finance.chart_data, **natal}
        finance.content_text, finance.quality_status = "Сохранённый разбор", "passed"
        first, second = chart_review(finance.chart_data)[0]["aspects"][:2]
        earliest = ReportAspectNote(report_id=finance.id, aspect_key=first["key"], initial="", follow_up="",
                                    review_on=date(2026, 10, 3), revision="1" * 32)
        later = ReportAspectNote(report_id=finance.id, aspect_key=second["key"], initial="Приватная заметка", follow_up="",
                                 review_on=date(2026, 10, 4), revision="2" * 32)
        session.add_all([earliest, later])
        await session.commit()
        queue = await feed("/reviews")
        assert queue.text.index("03.10.2026") < queue.text.index("04.10.2026")
        assert "Приватная заметка" not in queue.text and "Карта рождения" in queue.text
        links = [button.web_app.url for row in queue.reply_markup.inline_keyboard for button in row if button.web_app]
        assert [parse_qs(urlsplit(link).query) for link in links] == [
            {"view": ["library"], "report": [str(finance.id)], "section": ["reading"], "aspect": [aspect["key"]]}
            for aspect in (first, second)
        ]
        assert "03.10.2026" not in (await feed("/reviews", actor=67890)).text
        calendar_button = click(queue, "Календарь аспектов (.ics)")
        assert (await feed(calendar_button, callback=True, group=True)).show_alert
        assert (await feed(calendar_button, callback=True, actor=67890)).show_alert
        downloaded = await feed(calendar_button, callback=True)
        assert downloaded.document.filename == "astro-ai-aspect-reviews.ics"
        calendar = downloaded.document.data.decode().replace("\r\n ", "")
        assert calendar.count("BEGIN:VEVENT") == 2 and "Приватная заметка" not in calendar
        assert f"URL:https://t.me/astro_test_bot?start=aspect_{finance.id}_{first['key']}" in calendar
        earliest.follow_up = "Сверка завершена."
        await session.commit()
        queue = await feed("/reviews")
        assert "03.10.2026" not in queue.text and "04.10.2026" in queue.text
        updated = await feed(calendar_button, callback=True)
        assert b"DTSTART;VALUE=DATE:20261003" not in updated.document.data

        worksheet = finance_trial_worksheet("work")
        repeat, repeat_order = await report_for("finance_report", "Проверка условий", starts=date(2026, 9, 3), snapshot={
            "finance_worksheet": worksheet,
        })
        first_sheet, _ = finance_measurement_exercises(worksheet)
        progress = await session.get(ReportPracticeProgress, repeat.id)
        progress.completed_mask = 0b0011
        progress.week_results = [{
            "plan_key": progress.plan_key, "week": 1, "revision": "3" * 32,
            "title": "Первый замер", "text": render_exercise_note(first_sheet, "Личная заметка", ["71", "0"]),
        }]
        await session.commit()
        pending_repeat = await feed("/reviews")
        target = f"rexercise:{repeat.id}:fin3"
        ordinary_week = f"rplan:{repeat.id}:3"
        assert callbacks(pending_repeat).count(target) == 1
        assert ordinary_week not in callbacks(pending_repeat)
        assert "23.09.2026" in pending_repeat.text and "Личная заметка" not in pending_repeat.text
        assert "Проверка условий" not in (await feed("/reviews", actor=67890)).text
        assert (await feed(target, callback=True, actor=67890)).show_alert

        worksheet_card = await feed(target, callback=True)
        assert worksheet_card.text.startswith("Повторный замер") and worksheet_card.protect_content
        await feed(click(worksheet_card, "Ответить по шагам"), callback=True)
        next_field = await feed("50")
        partial_draft = await feed(click(next_field, "Пропустить"), callback=True)
        await feed(click(partial_draft, "Сохранить ответы"), callback=True)
        assert target in callbacks(await feed("/reviews"))

        saved_card = await feed(target, callback=True)
        draft = await feed(click(saved_card, "Продолжить ответы"), callback=True)
        await feed(click(draft, "Поле 2"), callback=True)
        finished = await feed("0")
        await feed(click(finished, "Сохранить ответы"), callback=True)
        remaining = await feed("/reviews")
        assert target not in callbacks(remaining) and ordinary_week in callbacks(remaining)

        repeat_order.status = "refunded"
        await session.commit()
        assert "Проверка условий" not in (await feed("/reviews")).text
        assert (await feed(target, callback=True)).show_alert
    finally:
        await bot.session.close()
