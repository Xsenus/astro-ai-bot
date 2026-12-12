"""Проверяет недельный возврат и закрытую сводку по платным отчётам."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import httpx

from app.database import get_session
from app.main import create_app
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot
from app.models.payment import Payment
from app.models.report import Report, ReportReadingActivity, ReportReadingBookmark, ReportReadingPosition
from app.models.report_house_note import ReportHouseNote
from app.models.report_month_note import ReportMonthNote
from app.models.report_practice import ReportPracticeProgress
from app.models.report_year_followup import ReportYearFollowup
from app.models.report_year_note import ReportYearNote
from app.models.saved_report_trial import SavedReportTrial
from app.models.solar_journal import SolarJournalNote, SolarReminder
from app.models.user import User
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.admin.report_engagement import (
    annual_followup_engagement, house_report_engagement, monthly_report_engagement, reading_report_engagement,
    repeat_report_engagement, report_engagement, saved_trial_engagement, solar_report_engagement, weekly_report_engagement,
)
from app.services.astro.numerology import pair_numerology_snapshot
from app.services.reports.house_notes import house_reading_key
from app.services.reports.interactive_practice import record_practice_activity
from app.services.reports.month_journal import (
    ADDITIONAL_MONTH_PLAN, report_months, save_report_month_note, save_report_review_note, save_report_year_followup,
)
from app.services.reports.month_practice import report_numerology
from app.services.reports.solar_journal import save_solar_note
from app.services.reports.solar_note_content import merge_chat_solar_priority


async def test_saved_trial_engagement_requires_matching_profile_and_purchase_window(session, seeded_bot):
    """Считает владельцев, учитывает срок покупки и оставляет текст заметок закрытым."""
    now = datetime.now(UTC).replace(microsecond=0)
    bot_id = seeded_bot.id
    product = await ProductRepository(session).get_by_code(bot_id=bot_id, code="finance_report")
    owners = [User(bot_id=bot_id, telegram_id=5000 + number) for number in range(3)]
    session.add_all(owners)
    await session.flush()
    profiles = [BirthProfile(bot_id=bot_id, user_id=owner.id, name="Анкета", birth_date=date(1994, 5, 1),
                             birth_city="Томск") for owner in [*owners, owners[1]]]
    session.add_all(profiles)
    await session.flush()
    private_note = "Текст личной заметки о сохранённой пробе"
    for index, (profile, elapsed, note) in enumerate([
        (profiles[0], 10, private_note), (profiles[0], 11, ""), (profiles[1], 10, ""), (profiles[2], 2, ""),
    ]):
        session.add(SavedReportTrial(
            user_id=profile.user_id, profile_id=profile.id, product_id=product.id, text=note, snapshot={},
            created_at=now - timedelta(days=elapsed), fingerprint=f"{index:064x}", revision="f" * 32,
        ))

    async def buy(profile, paid_at, provider, *, with_result=False, continuation=None, origin=None, status="completed"):
        """Создаёт тестовую покупку с заданной датой, источником и необязательным итогом."""
        order = await OrderRepository(session).create(
            bot_id=bot_id, user_id=profile.user_id, product_id=product.id, birth_profile_id=profile.id,
            amount=product.price, status=status, finance_trial={"trial_id": continuation} if continuation else None,
            source_trial_id=origin,
        )
        order.paid_at = paid_at
        session.add(Payment(bot_id=bot_id, order_id=order.id, provider=provider, status="succeeded",
                            raw_payload={"test_mode": False, "test": False}))
        if with_result:
            report = Report(bot_id=bot_id, user_id=profile.user_id, order_id=order.id, product_code=product.code,
                            title=product.title, status="ready", pdf_file_path="synthetic.pdf")
            session.add(report)
            await session.flush()
            session.add(ReportPracticeProgress(report_id=report.id, plan_key="a" * 64,
                                               week_results=[{"week": 1, "text": private_note}]))

    await buy(profiles[0], now - timedelta(days=3), "mock", with_result=True)
    await buy(profiles[1], now - timedelta(days=3) + timedelta(seconds=1), "mock")
    await buy(profiles[3], now - timedelta(days=5), "telegram_stars")
    await buy(profiles[2], now - timedelta(days=1), "telegram_stars")

    browsers = [User(bot_id=bot_id, web_session_digest=f"{number:064x}") for number in range(1, 4)]
    anonymous = User(bot_id=bot_id)
    session.add_all([*browsers, anonymous])
    await session.flush()
    web_profiles = [BirthProfile(bot_id=bot_id, user_id=owner.id, name="Закрытая анкета", birth_date=date(1994, 5, 1),
                                 birth_city="Томск") for owner in [*browsers, anonymous]]
    session.add_all(web_profiles)
    await session.flush()
    web_trials = [SavedReportTrial(
        user_id=profile.user_id, profile_id=profile.id, product_id=product.id, text=private_note, snapshot={},
        review_on=now.date() - timedelta(days=4) if index < 2 else None,
        review_text=private_note if index == 0 else None,
        created_at=now - timedelta(days=12), fingerprint=f"{index + 4:064x}", revision="f" * 32,
    ) for index, profile in enumerate([*web_profiles, web_profiles[0]])]
    session.add_all(web_trials)
    await session.flush()
    await buy(web_profiles[0], now - timedelta(days=1), "yookassa", with_result=True, continuation=web_trials[0].id)
    await buy(web_profiles[0], now - timedelta(days=1), "yookassa", continuation=web_trials[0].id)
    await buy(web_profiles[1], now - timedelta(days=6), "mock", origin=web_trials[1].id)
    await buy(web_profiles[2], now - timedelta(days=1), "yookassa", continuation=web_trials[0].id)
    await buy(web_profiles[2], now - timedelta(days=6), "yookassa", continuation=web_trials[2].id, status="refunded")
    await session.commit()

    async def stats(mode):
        """Возвращает показатели той же программы по каналам для выбранной среды."""
        rows = await saved_trial_engagement(session, bot_id=bot_id, days=30, mode=mode, now=now)
        fields = ("saved", "with_note", "scheduled", "reviewed", "paid", "from_trial", "continued",
                  "with_result", "mature", "mature_paid", "percent")
        return {row["channel"]: tuple(row[name] for name in fields) for row in rows}

    assert await stats("all") == {"telegram": (3, 1, 0, 0, 2, 0, 0, 1, 2, 1, 50),
                                  "web": (3, 3, 2, 1, 1, 2, 1, 0, 3, 1, 33)}
    assert await stats("test") == {"telegram": (3, 1, 0, 0, 1, 0, 0, 1, 2, 1, 50),
                                   "web": (3, 3, 2, 1, 1, 1, 0, 0, 3, 1, 33)}
    assert await stats("live") == {"telegram": (3, 1, 0, 0, 1, 0, 0, 0, 2, 0, 0),
                                   "web": (3, 3, 2, 1, 0, 1, 1, 0, 3, 0, 0)}

    app = create_app()

    async def scoped_session():
        """Передаёт админке сессию с вымышленными пробами и покупками."""
        yield session

    app.dependency_overrides[get_session] = scoped_session
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        path = f"/admin/report-engagement?mode=test&bot_id={bot_id}"
        assert (await client.get(path)).status_code == 401
        page = (await client.get(path, auth=httpx.BasicAuth("admin", "password"))).raise_for_status()
        assert page.headers["cache-control"] == "private, no-store"
        assert 'data-trial-edition="finance_report"' in page.text
        assert 'data-trial-channel="web"' in page.text and "Продолжили задачу" in page.text
        assert "Закрытая анкета" not in page.text
        assert private_note not in page.text


async def test_house_engagement_counts_buyers_and_requires_both_notes_on_the_same_house(session, seeded_bot):
    """Проверяет повторные покупки, разные дома, среду оплаты и приватность сводки."""
    now = datetime.now(UTC)
    bot_id = seeded_bot.id
    buyers = [User(bot_id=bot_id, first_name="Закрытое имя наблюдателя") for _ in range(3)]
    session.add_all(buyers)
    await session.flush()
    primary, started, empty = buyers
    partner = BirthProfile(
        bot_id=bot_id, user_id=started.id, name="Вторая анкета", birth_date=date(1993, 6, 18), birth_city="Томск",
    )
    session.add(partner)
    await session.flush()
    private_text = "Личный текст наблюдения, который нельзя показать в сводке"

    async def issue(buyer, observations=(), *, code="finance_report", paired=False,
                    provider="mock", status="completed", elapsed=2):
        """Сохраняет вымышленную покупку и её наблюдения по карте."""
        product = await ProductRepository(session).get_by_code(bot_id=bot_id, code=code)
        order = await OrderRepository(session).create(
            bot_id=bot_id, user_id=buyer.id, product_id=product.id, amount=product.price, status=status,
            partner_profile_id=partner.id if paired else None,
        )
        order.completed_at = now - timedelta(days=elapsed)
        report = Report(
            bot_id=bot_id, user_id=buyer.id, order_id=order.id, product_code=product.code,
            title=product.title, status="ready", pdf_file_path="synthetic.pdf",
        )
        session.add(report)
        session.add(Payment(bot_id=bot_id, order_id=order.id, provider=provider, status="succeeded",
                            raw_payload={"test_mode": False}))
        await session.flush()
        session.add_all([
            ReportHouseNote(
                report_id=report.id, house_key=house_reading_key(chart, number),
                initial=private_text if initial else "", follow_up=private_text if follow_up else "", revision="f" * 32,
            )
            for chart, number, initial, follow_up in observations
        ])

    await issue(primary, (("natal", 2, True, True), ("natal", 3, True, True)))
    await issue(primary, (("natal", 7, True, True),))
    await issue(started, (("natal", 2, True, False), ("natal", 7, False, True)))
    await issue(empty, (("natal", 7, False, True),))
    await issue(started, (("partner", 7, True, True),), code="relationship_report", paired=True)
    await issue(started, code="relationship_report")
    await issue(started, (("natal", 1, True, True),), provider="telegram_stars")
    await issue(started, (("natal", 1, True, True),), status="refunded")
    await issue(started, (("natal", 1, True, True),), elapsed=31)
    await session.commit()

    async def stats(mode):
        """Собирает сводку по программам для выбранной среды оплаты."""
        return {row["edition"]: row for row in await house_report_engagement(
            session, bot_id=bot_id, days=30, mode=mode, now=now,
        )}

    test = await stats("test")
    assert test["finance_report"] == {
        "edition": "finance_report", "title": "Финансы", "buyers": 3, "started": 2, "repeated": 1, "percent": 50,
    }
    assert test["relationship_pair_report"]["repeated"] == 1
    assert test["relationship_pair_report"]["title"] == "Отношения для двоих"
    assert test["relationship_report"]["buyers"] == 1 and test["relationship_report"]["percent"] is None
    assert (await stats("live"))["finance_report"]["repeated"] == 1
    assert (await stats("all"))["finance_report"]["repeated"] == 2

    app = create_app()

    async def scoped_session():
        """Подключает админку к сессии с тестовыми покупателями."""
        yield session

    app.dependency_overrides[get_session] = scoped_session
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        path = f"/admin/report-engagement?mode=test&bot_id={bot_id}"
        assert (await client.get(path)).status_code == 401
        page = (await client.get(path, auth=httpx.BasicAuth("admin", "password"))).raise_for_status()
        assert page.headers["cache-control"] == "private, no-store"
        assert 'data-house-edition="finance_report"' in page.text and "1 из 2" in page.text
        assert 'data-house-edition="relationship_pair_report"' in page.text and "Нет первых наблюдений" in page.text
        assert private_text not in page.text and "Закрытое имя наблюдателя" not in page.text


def test_return_window_requires_a_repeat_between_24_hours_and_seven_days():
    """Проверяет границы и сохранение даты первого подходящего возврата."""
    now = datetime(2026, 11, 21, 8, 45, tzinfo=UTC)
    progress = ReportPracticeProgress(report_id=1, plan_key="f" * 64)
    record_practice_activity(progress, now=now)
    assert progress.first_activity_at == now
    record_practice_activity(progress, now=now + timedelta(hours=23, minutes=59))
    assert progress.week_return_at is None
    day_later = now + timedelta(days=1)
    record_practice_activity(progress, now=day_later)
    record_practice_activity(progress, now=now + timedelta(days=7))
    assert progress.week_return_at == day_later
    edge = ReportPracticeProgress(
        report_id=2, plan_key="f" * 64, first_activity_at=now.replace(tzinfo=None),
    )
    record_practice_activity(edge, now=now + timedelta(days=7, seconds=1))
    assert edge.week_return_at is None
    record_practice_activity(edge, now=now + timedelta(days=7))
    assert edge.week_return_at == now + timedelta(days=7)


async def test_solar_engagement_uses_elapsed_local_dates_and_aggregate_notes(session, seeded_bot):
    """Проверяет сроки сверок, повторные покупки, настройки и закрытие личных записей."""
    now = datetime.now(UTC).replace(hour=22, minute=30, second=0, microsecond=0)
    buyer = User(bot_id=seeded_bot.id, first_name="Личное имя тестовой анкеты")
    session.add(buyer)
    await session.flush()
    dates = [now.date() - timedelta(days=30), now.date() - timedelta(days=4), now.date()]
    dates.extend(now.date() + timedelta(days=2 + 30 * offset) for offset in range(9))
    periods = [{"number": n, "review_date": day.isoformat()} for n, day in enumerate(dates, 1)]
    secret_note = "Скрытый текст годового дневника"

    async def issue(code, zone, periods_with_notes=(), *, provider="mock", status="completed", reminder=False,
                    priority_period=None):
        """Добавляет синтетический годовой отчёт с выбранным состоянием."""
        product = await ProductRepository(session).get_by_code(bot_id=seeded_bot.id, code=code)
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=buyer.id, product_id=product.id,
            status=status, amount=product.price,
        )
        order.completed_at = now - timedelta(days=5)
        report = Report(
            bot_id=seeded_bot.id, user_id=buyer.id, order_id=order.id, product_code=code,
            title=product.title, status="ready", pdf_file_path="synthetic.pdf",
            chart_data={"solar_months": {"timezone": zone, "periods": periods}} if zone else None,
        )
        session.add(report)
        if provider:
            session.add(Payment(
                bot_id=seeded_bot.id, order_id=order.id, provider=provider, status="succeeded",
                raw_payload={"test_mode": False} if provider == "telegram_stars" else {},
            ))
        await session.flush()
        session.add_all([
            SolarJournalNote(report_id=report.id, period=period, text=secret_note, revision="1" * 32)
            for period in periods_with_notes
        ])
        if priority_period:
            await save_solar_note(session, report.id, priority_period, merge_chat_solar_priority(
                "", "Сделать пробу\nОдин законченный рисунок",
            ), None)
        if reminder:
            session.add(SolarReminder(
                report_id=report.id, timezone="Asia/Novosibirsk", starts_on=dates[0], ends_on=dates[-1],
            ))

    await issue("solar_year_report", "Asia/Novosibirsk", (1, 2, 3, 4), reminder=True)
    await issue("solar_year_report", "America/Los_Angeles", (3,))
    await issue("solar_year_report", None)
    await issue("solar_year_report", "Asia/Novosibirsk", (1, 2), status="refunded", reminder=True)
    await issue("solar_year_report", "Asia/Novosibirsk", (1,), provider=None)
    await issue("vip_all_reports", "Asia/Novosibirsk", provider="telegram_stars", priority_period=3)
    await session.commit()

    test = await solar_report_engagement(session, bot_id=seeded_bot.id, days=30, mode="test", now=now)
    row, = test["rows"]
    assert (row["pdfs"], row["planners"], row["with_notes"], row["multiple"], row["reminders"]) == (3, 2, 2, 1, 1)
    assert test["periods"][:4] == [
        {"number": 1, "elapsed": 0, "written": 0},
        {"number": 2, "elapsed": 2, "written": 1},
        {"number": 3, "elapsed": 1, "written": 1},
        {"number": 4, "elapsed": 0, "written": 0},
    ]
    live = await solar_report_engagement(session, bot_id=seeded_bot.id, days=30, mode="live", now=now)
    assert len(live["rows"]) == 1 and live["rows"][0]["planners"] == 1
    assert live["rows"][0]["with_notes"] == 0
    assert live["periods"][2] == {"number": 3, "elapsed": 1, "written": 0}
    too_recent = await solar_report_engagement(session, bot_id=seeded_bot.id, days=3, mode="all", now=now)
    assert not too_recent["rows"]

    app = create_app()

    async def scoped_session():
        """Использует только данные сценария проверки."""
        yield session

    app.dependency_overrides[get_session] = scoped_session
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        path = "/admin/report-engagement?mode=test"
        assert (await client.get(path)).status_code == 401
        panel = (await client.get(path, auth=httpx.BasicAuth("admin", "password"))).raise_for_status()
        assert panel.headers["cache-control"] == "private, no-store"
        assert "Годовые дневники" in panel.text and "Записи по 12 сверкам" in panel.text
        assert secret_note not in panel.text and buyer.first_name not in panel.text


async def test_monthly_engagement_counts_only_published_notes_and_elapsed_local_days(session, seeded_bot, monkeypatch):
    """Проверяет личные и парные отчёты, сверки на границе месяца и смену записи."""
    now = datetime(2027, 3, 31, 19, tzinfo=UTC)
    born = date(1992, 8, 14)
    reference = datetime(2026, 11, 15, tzinfo=UTC)
    zone = "Asia/Novosibirsk"
    secret_note = "Скрытый текст месячного дневника"
    owner = User(bot_id=seeded_bot.id, first_name="Имя для проверки месячной сводки")
    session.add(owner)
    await session.flush()
    partner = BirthProfile(bot_id=seeded_bot.id, user_id=owner.id, name="Вторая анкета", birth_date=born)
    session.add(partner)
    await session.flush()

    async def issue(code, snapshot, periods=(), *, when=reference, status="completed", live=False, paired=False):
        """Создаёт оплаченный PDF и сохранённые месяцы в изолированной БД."""
        product = await ProductRepository(session).get_by_code(bot_id=seeded_bot.id, code=code)
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, amount=product.price, status=status,
            partner_profile_id=partner.id if paired else None,
        )
        order.completed_at = when
        report = Report(
            bot_id=seeded_bot.id, user_id=owner.id, order_id=order.id, product_code=code,
            title=product.title, status="ready", pdf_file_path="synthetic.pdf", chart_data=snapshot,
        )
        session.add_all([report, Payment(
            bot_id=seeded_bot.id, order_id=order.id, provider="telegram_stars" if live else "mock", status="succeeded",
            raw_payload={"test_mode": False} if live else {},
        )])
        await session.flush()
        for period in periods:
            await save_report_month_note(session, report.id, period, secret_note, None)
        return report

    finance_ns = {"numerology": report_numerology(born, zone, "finance_report", now=reference)}
    finance_la = {"numerology": report_numerology(born, "America/Los_Angeles", "finance_report", now=reference)}
    finance = await issue("finance_report", finance_ns, ("2026-11", "2027-02", "2027-04", "2026-10"))
    await issue("finance_report", finance_la, ("2027-03",))
    await issue("finance_report", None, ("2027-02",))
    refunded = await issue("finance_report", finance_ns, ("2026-11",), status="refunded")
    live = await issue("finance_report", finance_ns, ("2026-11",), live=True)
    pair = pair_numerology_snapshot(born, date(1990, 7, 16), zone, now=datetime(2026, 12, 2, tzinfo=UTC))
    await issue("relationship_report", {"pair_numerology": pair}, ("2026-12", "2027-03"),
                when=datetime(2027, 2, 1, tzinfo=UTC), paired=True)
    session.add(ReportMonthNote(report_id=finance.id, period="2026-12", text="", revision="c" * 32))
    await session.commit()

    async def stats(mode="test", days=365):
        """Считает месячные показатели для выбранной среды и периода выдачи."""
        return await monthly_report_engagement(session, bot_id=seeded_bot.id, days=days, mode=mode, now=now)

    result = await stats()
    personal, paired = result["rows"]
    assert personal == {"edition": "finance_report", "title": "Финансы", "pdfs": 3, "journals": 2,
                        "with_notes": 2, "multiple": 1, "continuation": 2}
    assert paired == {"edition": "relationship_pair_report", "title": "Отношения для двоих", "pdfs": 1,
                      "journals": 1, "with_notes": 1, "multiple": 1, "continuation": 1}
    assert [(p["elapsed"], p["written"]) for p in result["periods"][:6]] == [
        (2, 1), (2, 0), (3, 0), (3, 2), (1, 0), (0, 0),
    ]
    assert (await stats("live"))["rows"][0]["pdfs"] == 1
    assert not (await stats(days=30))["rows"]
    first = await session.get(ReportMonthNote, (finance.id, "2026-11"))
    await save_report_month_note(session, finance.id, first.period, "", first.revision)
    await session.commit()
    assert (await stats())["periods"][0] == {"number": 1, "elapsed": 2, "written": 0}

    midnight = datetime(2026, 12, 5, 17, tzinfo=UTC)
    plan_time = midnight - timedelta(seconds=1)
    await save_report_month_note(session, finance.id, "2026-12", None, "c" * 32,
                                 intention=secret_note, now=plan_time)
    december = await session.get(ReportMonthNote, (finance.id, "2026-12"))
    await save_report_month_note(session, finance.id, "2026-12", secret_note, december.revision, now=midnight)
    await save_report_month_note(session, finance.id, "2026-12", "Уточнённый итог.", december.revision,
                                 now=midnight + timedelta(days=1))
    assert december.intention_recorded_at == plan_time and december.result_recorded_at == midnight
    await save_report_month_note(session, finance.id, "2027-01", secret_note, None,
                                 intention=secret_note, now=datetime(2027, 1, 2, tzinfo=UTC))
    await save_report_month_note(session, finance.id, "2026-11", None, None, intention=secret_note, now=reference)
    await save_report_month_note(session, finance.id, "2027-05", None, None, intention=secret_note, now=now)
    session.add(ReportMonthNote(report_id=finance.id, period="2027-03", text=secret_note,
                                intention=secret_note, revision="d" * 32))
    for report in (refunded, live):
        await save_report_month_note(session, report.id, "2026-12", None, None, intention=secret_note, now=plan_time)
    await session.commit()

    steps, pair_steps = (await stats())["steps"]
    assert steps == {"edition": "finance_report", "title": "Финансы", "planned": 5, "with_result": 3,
                     "dated_results": 2, "later_day": 1, "past_without_result": 1}
    assert pair_steps["edition"] == "relationship_pair_report" and pair_steps["planned"] == 0
    assert (await stats("live"))["steps"][0]["planned"] == 1
    assert (await stats("all"))["steps"][0]["planned"] == 6

    monkeypatch.setattr("app.admin_panel.routes_products.datetime", SimpleNamespace(now=lambda tz: now))
    app = create_app()

    async def scoped_session():
        """Предоставляет закрытой странице изолированные тестовые отчёты."""
        yield session

    app.dependency_overrides[get_session] = scoped_session
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        path = "/admin/report-engagement?mode=test&period=365"
        assert (await client.get(path)).status_code == 401
        panel = (await client.get(path, auth=httpx.BasicAuth("admin", "password"))).raise_for_status()
        assert panel.headers["cache-control"] == "private, no-store"
        section = panel.text.split('id="monthly-engagement"', 1)[1].split("</section>", 1)[0]
        assert "Заполнение по месяцам" in section and "Отношения для двоих" in section
        assert 'max="3" value="2"' in section and "67%" in section
        assert "Шаги и итоги по программам" in section and "из 2 с датами" in section and "60%" in section
        assert secret_note not in panel.text and owner.first_name not in panel.text
    april = await session.get(ReportMonthNote, (finance.id, "2027-04"))
    review_day = date(2027, 4, 5)
    await save_report_month_note(session, finance.id, april.period, None, april.revision,
                                 intention="Продолжу проверку.", review_on=review_day)
    await session.commit()
    early = await monthly_report_engagement(
        session, bot_id=seeded_bot.id, days=365, mode="test", now=datetime(2027, 4, 6, 3, tzinfo=UTC),
    )
    assert early["periods"][5] == {"number": 6, "elapsed": 1, "written": 1}


async def test_annual_followup_engagement_respects_local_dates_filters_and_privacy(session, seeded_bot, monkeypatch):
    """Проверяет отчёты с выводом, отдельной сверкой, результатом и разными часовыми поясами."""
    now = datetime(2027, 3, 31, 18, tzinfo=UTC)
    issued = now - timedelta(days=20)
    born = date(1992, 8, 14)
    review_on = date(2027, 3, 31)
    summary = "Личный годовой вывод для проверки сводки"
    step = "Личный шаг для проверки сводки"
    result = "Личный итог сверки для проверки сводки"
    owner = User(bot_id=seeded_bot.id, first_name="Личное имя читателя")
    session.add(owner)
    await session.flush()
    partner = BirthProfile(bot_id=seeded_bot.id, user_id=owner.id, name="Вымышленная анкета", birth_date=born)
    session.add(partner)
    await session.flush()

    finance = "finance_report"
    novosibirsk, california = "Asia/Novosibirsk", "America/Los_Angeles"
    personal = report_numerology(born, novosibirsk, finance, now=issued)
    additional = report_numerology(born, california, finance, now=issued)
    pair = pair_numerology_snapshot(born, date(1990, 7, 16), california, now=issued)

    async def issue(*, when=issued, status="completed", live=False, paired=False, extra_plan=False):
        """Создаёт отчёт и платёж синтетического покупателя."""
        code = "relationship_report" if paired else finance
        product = await ProductRepository(session).get_by_code(bot_id=seeded_bot.id, code=code)
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, amount=product.price, status=status,
            partner_profile_id=partner.id if paired else None,
        )
        order.completed_at = when
        snapshot = {"numerology": personal}
        if paired:
            snapshot["pair_numerology"] = pair
        if extra_plan:
            snapshot[ADDITIONAL_MONTH_PLAN] = {"numbers": additional, "paired": False}
        report = Report(
            bot_id=seeded_bot.id, user_id=owner.id, order_id=order.id, product_code=code, title=product.title,
            status="ready", quality_status="passed", pdf_file_path="synthetic.pdf", chart_data=snapshot,
        )
        session.add_all([report, Payment(
            bot_id=seeded_bot.id, order_id=order.id, provider="telegram_stars" if live else "mock", status="succeeded",
            raw_payload={"test_mode": False} if live else {},
        )])
        await session.flush()
        return report

    async def record(report, *, comment=summary, intention=step, schedule=True, outcome=None, clear_note=False):
        """Заполняет годовой итог теми же операциями, что и журнал владельца."""
        months = report_months(report, include_details=False)
        period = months[-1]["period"]
        await save_report_review_note(session, report.id, months, period, comment, intention, None, kind="year")
        if schedule:
            saved = await session.get(ReportYearNote, report.id)
            await save_report_year_followup(
                session, report.id, months, period, revision=None, source_revision=saved.revision,
                review_on=review_on, result=outcome,
            )
            if clear_note:
                await save_report_review_note(session, report.id, months, period, "", "", saved.revision, kind="year")
        await session.flush()

    await record(await issue(), intention="", schedule=False)
    await record(await issue(), comment="", schedule=False)
    open_followup = await issue()
    await record(open_followup, clear_note=True)
    await record(await issue(extra_plan=True))
    await record(await issue(), outcome=result)
    await record(await issue(paired=True))
    await record(await issue(live=True), outcome=result)
    await record(await issue(status="refunded"))
    await record(await issue(when=issued - timedelta(days=31)))
    await issue()
    await session.commit()

    async def stats(mode="test", days=30, bot_id=seeded_bot.id):
        """Запрашивает текущие числа с фильтрами тестового покупателя."""
        return await annual_followup_engagement(session, bot_id=bot_id, days=days, mode=mode, now=now)

    personal_stats, pair_stats = await stats()
    assert personal_stats == {
        "edition": finance, "title": "Финансы", "with_summary": 3, "with_step": 4,
        "scheduled": 3, "with_result": 1, "past_without_result": 1,
    }
    assert pair_stats == {
        "edition": "relationship_pair_report", "title": "Отношения для двоих", "with_summary": 1, "with_step": 1,
        "scheduled": 1, "with_result": 0, "past_without_result": 0,
    }
    assert (await stats("live"))[0]["with_result"] == 1
    assert (await stats("all"))[0]["scheduled"] == 4
    assert (await stats(days=90))[0]["past_without_result"] == 2
    assert not await stats(bot_id=seeded_bot.id + 100)
    assert not await stats(days=7)

    monkeypatch.setattr("app.admin_panel.routes_products.datetime", SimpleNamespace(now=lambda tz: now))
    app = create_app()

    async def scoped_session():
        """Использует ту же изолированную сессию для запроса страницы."""
        yield session

    app.dependency_overrides[get_session] = scoped_session
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        url = f"/admin/report-engagement?mode=test&period=30&bot_id={seeded_bot.id}"
        assert (await client.get(url)).status_code == 401
        page = (await client.get(url, auth=httpx.BasicAuth("admin", "password"))).raise_for_status()
        assert page.headers["cache-control"] == "private, no-store"
        section = page.text.split('id="annual-followup-engagement"', 1)[1].split("</section>", 1)[0]
        assert "Срок прошёл без результата" in section and "Отношения для двоих" in section
        assert all(value not in page.text for value in (summary, step, result, owner.first_name))

    saved_followup = await session.get(ReportYearFollowup, open_followup.id)
    months = report_months(open_followup, include_details=False)
    await save_report_year_followup(
        session, open_followup.id, months, months[-1]["period"], revision=saved_followup.revision, result=result,
    )
    await session.commit()
    updated = (await stats())[0]
    assert updated["with_result"] == 2 and updated["past_without_result"] == 0
    assert updated["with_summary"] == 3 and updated["with_step"] == 4


async def test_engagement_groups_buyers_and_separates_payment_modes(session, seeded_bot):
    """Считает зрелые когорты, отсекает неоплаченные заказы и защищает страницу."""
    another = Bot(name="Второй бот", slug="engagement-another", brand_name="ASTRO AI")
    session.add(another)
    await session.flush()
    users = [
        User(bot_id=seeded_bot.id, first_name="Скрытое имя", telegram_id=810001),
        User(bot_id=seeded_bot.id, telegram_id=810002),
        User(bot_id=seeded_bot.id, telegram_id=810003),
    ]
    session.add_all(users)
    await session.flush()
    active, recent, older = users
    products = ProductRepository(session)
    product = await products.get_by_code(bot_id=seeded_bot.id, code="finance_report")
    now = datetime.now(UTC)
    issued = now - timedelta(days=13)
    repo = OrderRepository(session)

    async def paid_pdf(
        owner, provider, payload, *, status="completed", amount=Decimal(599), when=issued,
    ):
        """Добавляет историю выдачи и подтверждённый платёж синтетического покупателя."""
        order = await repo.create(
            bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, status=status,
            amount=amount,
        )
        order.completed_at = when
        report = Report(
            bot_id=seeded_bot.id, user_id=owner.id, order_id=order.id, product_code=product.code,
            title=product.title, status="ready", pdf_file_path="synthetic.pdf",
        )
        session.add(report)
        if provider:
            session.add(Payment(
                bot_id=seeded_bot.id, order_id=order.id, provider=provider, status="succeeded",
                raw_payload=payload,
            ))
        await session.flush()
        return report

    pilot = await paid_pdf(active, "yookassa", {"test": True})
    another_pdf = await paid_pdf(active, "mock", {})
    session.add(Payment(
        bot_id=seeded_bot.id, order_id=pilot.order_id, provider="yookassa", status="succeeded",
        raw_payload={"test_mode": False, "simulation": True},
    ))
    live = await paid_pdf(
        recent, "telegram_stars", {"test_mode": False}, when=now - timedelta(days=2),
    )
    legacy = await paid_pdf(older, "yookassa", {"test": "неизвестно"})
    await paid_pdf(active, None, {})
    refunded = await paid_pdf(active, "mock", {}, status="refunded")
    await paid_pdf(active, "mock", {}, amount=Decimal(0))
    await paid_pdf(active, "mock", {}, when=now - timedelta(days=31))
    session.add_all([
        ReportReadingActivity(
            report_id=pilot.id, first_opened_at=now - timedelta(days=11), week_return_at=now - timedelta(days=9),
        ),
        ReportReadingActivity(report_id=another_pdf.id, first_opened_at=now - timedelta(days=10)),
        ReportReadingActivity(
            report_id=live.id, first_opened_at=now - timedelta(days=2), week_return_at=now - timedelta(days=1),
        ),
        ReportReadingActivity(report_id=refunded.id, first_opened_at=now - timedelta(days=11)),
        ReportReadingPosition(report_id=legacy.id, chapter_key="d" * 24),
        ReportReadingBookmark(report_id=pilot.id, chapter_key="e" * 24),
        ReportReadingBookmark(report_id=pilot.id, chapter_key="f" * 24),
        ReportPracticeProgress(
            report_id=pilot.id, plan_key="a" * 64, completed_mask=4,
            first_activity_at=now - timedelta(days=12), week_return_at=now - timedelta(days=10),
            week_results=[{
                "text": "Закрытая личная запись", "week": 3, "plan_key": "a" * 64,
                "revision": "c" * 32, "title": "Проба",
            }],
            repeat_reviews=[{
                "day": (now - timedelta(days=1)).date().isoformat(), "plan_key": "a" * 64,
                "result": "Личный итог повтора", "first_result": "Личный исходный результат",
            }],
        ),
        ReportPracticeProgress(
            report_id=live.id, plan_key="b" * 64, completed_mask=2,
            first_activity_at=now - timedelta(days=2),
        ),
        ReportPracticeProgress(
            report_id=legacy.id, plan_key="c" * 64, completed_mask=0, starts_on=date(2027, 4, 1),
        ),
    ])
    await session.commit()

    async def stats(mode, days=30):
        """Читает агрегаты для выбранной среды."""
        return await report_engagement(session, bot_id=seeded_bot.id, days=days, mode=mode, now=now)

    test, = await stats("test")
    assert test == {
        "edition": "finance_report", "title": "Финансы", "pdfs": 2, "buyers": 1, "started": 1,
        "with_result": 1, "eligible": 1, "returned": 1, "percent": 100,
    }
    production, = await stats("live", days=7)
    assert production["pdfs"] == production["started"] == 1 and production["eligible"] == 0
    assert production["percent"] is None
    unknown, = await stats("unknown")
    assert unknown["started"] == 1 and unknown["eligible"] == 0
    overall, = await stats("all")
    assert (overall["pdfs"], overall["buyers"], overall["started"]) == (4, 3, 3)

    async def reading(mode):
        """Читает сводку читалки по одной среде оплаты."""
        result, = await reading_report_engagement(session, bot_id=seeded_bot.id, days=30, mode=mode, now=now)
        return result

    web_buyer = User(bot_id=seeded_bot.id)
    session.add(web_buyer)
    await session.flush()
    await paid_pdf(web_buyer, "mock", {})
    await session.commit()
    assert await reading("test") == {
        "edition": "finance_report", "title": "Финансы", "buyers": 1, "opened": 1, "bookmarked": 1,
        "with_result": 1, "eligible": 1, "returned": 1, "percent": 100,
    }
    live_reading = await reading("live")
    assert (live_reading["opened"], live_reading["eligible"], live_reading["returned"], live_reading["percent"]) == (1, 0, 0, None)
    legacy_reading = await reading("unknown")
    assert legacy_reading["opened"] == 1 and legacy_reading["eligible"] == 0

    app = create_app()

    async def scoped_session():
        """Подключает изолированную сессию к закрытой странице."""
        yield session

    app.dependency_overrides[get_session] = scoped_session
    transport = httpx.ASGITransport(app=app)
    url = "/admin/report-engagement"
    async with httpx.AsyncClient(transport=transport, base_url="http://local") as client:
        assert (await client.get(url)).status_code == 401
        auth = httpx.BasicAuth("admin", "password")
        query = {"mode": "test", "period": "30"}
        panel = (await client.get(url, auth=auth, params=query)).raise_for_status()
        assert panel.headers["cache-control"] == "private, no-store"
        assert "100%" in panel.text and "1 из 1" in panel.text
        assert 'id="reading-engagement"' in panel.text and 'data-reading-edition="finance_report"' in panel.text
        assert 'id="weekly-engagement"' in panel.text and 'data-weekly-edition="finance_report"' in panel.text
        assert 'id="repeat-engagement"' in panel.text and 'data-repeat-edition="finance_report"' in panel.text
        assert "Личный итог повтора" not in panel.text and "Личный исходный результат" not in panel.text
        assert "Скрытое имя" not in panel.text and "Закрытая личная запись" not in panel.text
        other = (await client.get(url, auth=auth, params={"bot_id": another.id})).raise_for_status()
        assert "нет готовых платных отчётов" in other.text
        assert (await client.get(url, auth=auth, params={"mode": "mistaken"})).status_code == 422


async def test_weekly_engagement_uses_elapsed_reviews_and_current_results(session, seeded_bot):
    """Различает даты, редакции плана и два вида действий по сохранённым отчётам."""
    now = datetime(2026, 12, 1, 20, 30, tzinfo=UTC)
    issued = now - timedelta(days=36)
    buyer = User(bot_id=seeded_bot.id)
    session.add(buyer)
    await session.flush()
    profile = BirthProfile(
        bot_id=seeded_bot.id, user_id=buyer.id, name="Вымышленная анкета",
        birth_date=date(1992, 8, 14), timezone="Asia/Novosibirsk",
    )
    session.add(profile)
    await session.flush()
    products = ProductRepository(session)
    finance = await products.get_by_code(bot_id=seeded_bot.id, code="finance_report")
    relation = await products.get_by_code(bot_id=seeded_bot.id, code="relationship_report")
    repo = OrderRepository(session)
    key = "a" * 64

    async def record(
        *, start=None, first=None, mask=0, results=None, reminder=None, provider="mock", paired=False,
        status="completed", repeats=None,
    ):
        """Создаёт заказ и прогресс для выбранной комбинации оплаты и активности."""
        product = relation if paired else finance
        order = await repo.create(
            bot_id=seeded_bot.id, user_id=buyer.id, product_id=product.id, status=status, amount=product.price,
            birth_profile_id=profile.id, partner_profile_id=profile.id if paired else None,
        )
        order.completed_at = issued
        document = Report(
            bot_id=seeded_bot.id, user_id=buyer.id, order_id=order.id, product_code=product.code,
            title=product.title, status="ready", pdf_file_path="synthetic.pdf",
        )
        session.add_all([document, Payment(
            bot_id=seeded_bot.id, order_id=order.id, provider=provider, status="succeeded",
            raw_payload={"test_mode": provider == "mock"},
        )])
        await session.flush()
        session.add(ReportPracticeProgress(
            report_id=document.id, plan_key=key, starts_on=start, first_activity_at=first, completed_mask=mask,
            week_results=results, reminder_timezone=reminder, repeat_reviews=repeats,
        ))

    def note(week, value="Личные данные", plan_key=key):
        """Формирует заметку для выбранной недели и версии плана."""
        return {"week": week, "text": value, "plan_key": plan_key}

    def repeat(day, result="", plan_key=key):
        """Добавляет повтор актуальной или сохранённой прежней редакции."""
        return {"day": day, "result": result, "plan_key": plan_key}

    await record(start=date(2026, 11, 4), mask=5, results=[
        note(1), note(2), note(2), note(4, plan_key="b" * 64), note(4, "  "), "старое значение",
    ], repeats=[
        repeat("2026-11-16", "Результат прошлой версии", plan_key="b" * 64),
        repeat("2026-12-02"), repeat("2026-12-01", plan_key="b" * 64),
        repeat("2026-11-40", "Ошибочная дата"), 42,
    ])
    await record(start=date(2026, 11, 25), results=[note(1), note(2)], repeats=[repeat("2026-12-03")])
    await record(first=datetime(2026, 11, 24, 21, tzinfo=UTC), results=[note(2)])
    await record(start=date(2026, 11, 25), reminder="UTC", mask=1, provider="telegram_stars",
                 repeats=[repeat("2026-12-02")])
    await record(start=date(2026, 11, 4), mask=15, status="refunded",
                 repeats=[repeat("2026-11-25", "Итог возвращённого заказа")])
    await record(start=date(2026, 11, 25), mask=1, paired=True,
                 repeats=[repeat("2026-12-03", "Сохранили раньше срока")])
    await session.commit()

    paid = {"bot_id": seeded_bot.id, "days": 90, "now": now}
    test, paired = await weekly_report_engagement(session, mode="test", **paid)
    assert test["edition"] == "finance_report"
    assert [(week["elapsed"], week["acted"], week["completed"], week["written"]) for week in test["weeks"]] == [
        (3, 2, 1, 2), (1, 1, 0, 1), (1, 1, 1, 0), (1, 0, 0, 0),
    ]
    assert paired["title"] == "Отношения для двоих" and paired["weeks"][0]["acted"] == 1
    live, = await weekly_report_engagement(session, mode="live", **paid)
    assert not any(week["elapsed"] for week in live["weeks"])
    later, = await weekly_report_engagement(session, mode="live", **{**paid, "now": now + timedelta(hours=4)})
    assert later["weeks"][0]["elapsed"] == later["weeks"][0]["completed"] == 1
    test_repeats, paired_repeats = await repeat_report_engagement(session, mode="test", **paid)
    assert test_repeats == {
        "edition": "finance_report", "title": "Финансы", "buyers": 1, "future": 1, "due": 1, "finished": 1,
        "eligible": 2, "percent": 50,
    }
    assert paired_repeats["title"] == "Отношения для двоих"
    assert paired_repeats["finished"] == paired_repeats["eligible"] == 1 and paired_repeats["percent"] == 100
    live_repeats, = await repeat_report_engagement(session, mode="live", **paid)
    assert (live_repeats["future"], live_repeats["due"], live_repeats["percent"]) == (1, 0, None)
    later_repeats, = await repeat_report_engagement(session, mode="live", **{**paid, "now": now + timedelta(hours=4)})
    assert (later_repeats["future"], later_repeats["due"], later_repeats["percent"]) == (0, 1, 0)
