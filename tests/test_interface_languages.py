"""Проверки языка интерфейса без обращения к Telegram или внешнему переводчику."""

import asyncio
from datetime import date, time
from types import SimpleNamespace

import httpx
import pytest
from aiogram.types import Update

from app.bot.keyboards.main import BTN_PRODUCTS
from app.bot.languages import localize_update, menu_actions
from app.localization import LANGUAGES, NOTICE, language, locale, translate, translations
from app.main import create_app
from app.repositories.users import UserRepository
from app.services.bots.bot_manager import BotManager
from app.services.bots.session_factory import ExistingSessionFactory
from app.utils.dates import parse_birth_date, parse_birth_time
from tests.test_stage5_telegram_runtime import start_update


@pytest.mark.parametrize("code", list(LANGUAGES)[1:])
def test_localized_buttons_and_prices(code):
    """Проверяет сохранность цены и команды, а также обратное распознавание клавиатуры."""
    assert locale(code + "-XX") == code
    assert translate(NOTICE, code) != NOTICE
    for sample_line in (
        "🌌 VIP-пакет",
        "Выбери финансовую задачу и точность анкеты. Все примеры рассчитаны по вымышленной анкете.",
        "Разобраться с расходами · точное время",
        "Пример «Финансы» по вымышленной анкете. Задача · Разобраться с расходами.",
        "Пример «Детский гороскоп» по вымышленной анкете. Ситуация · Пауза после нагрузки.",
    ):
        translated = translate(sample_line, code)
        assert not any("а" <= char <= "я" or char == "ё" for char in translated.lower())
        assert "time-line" not in translated
    assert "1" not in translate("Рабочий лист · 1 стр.", code)
    assert (
        translate("💰 Финансы · 399 ⭐", code)
        == "💰 " + translations(code)["Финансы"] + " · 399 ⭐"
    )
    assert translate("https://example.org/42", code) == "https://example.org/42"
    assert translate("Alix · 2001-03-20", code) == "Alix · 2001-03-20"
    assert "/start" in translate("Продолжи анкету или открой меню командой /start.", code)
    assert menu_actions()[translate(BTN_PRODUCTS, code)] == BTN_PRODUCTS
    assert translate(BTN_PRODUCTS, code) != BTN_PRODUCTS


@pytest.mark.parametrize(
    "value",
    [
        "10 July 1992",
        "10. Juli 1992",
        "10 juillet 1992",
        "10 de julio de 1992",
        "1992年7月10日",
        "１９９２年７月１０日",
    ],
)
def test_international_dates(value):
    """Все форматы в подсказках задают одинаковый календарный день."""
    assert parse_birth_date(value) == date(1992, 7, 10)


@pytest.mark.parametrize("value", ["8:45 PM", "20:45 Uhr", "20h45", "下午8点45分", "午後8時45分"])
def test_international_clocks(value):
    """Отличает вторую половину дня при вводе часов на разных языках."""
    assert parse_birth_time(value) == time(20, 45)


@pytest.mark.parametrize("value", ["unknown", "unbekannt", "不详", "不明", "inconnue", "no sé"])
def test_time_unknown(value):
    """Локальное обозначение пропуска не подменяется полночью."""
    assert parse_birth_time(value) is None


async def test_language_assets():
    """Выдаёт только известные файлы, без доступа к произвольному пути."""
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="https://example.test"
    ) as client:
        for code in list(LANGUAGES)[1:]:
            response = await client.get(f"/miniapp/assets/locale-{code}.json")
            assert response.status_code == 200
            assert response.json()[NOTICE] == translate(NOTICE, code)
        assert (await client.get("/miniapp/assets/locale-xx.json")).status_code == 404
        assert (await client.get("/miniapp/assets/language.js")).status_code == 200


async def test_update_scope_isolation():
    """Одновременные ответы пользователей не могут изменить язык друг друга."""

    async def resolve(code):
        """Имитирует обработку нескольких одновременных команд."""

        async def handle(event, data):
            """Переключает задачу перед чтением локального контекста."""
            await asyncio.sleep(0)
            return language.get()

        return await localize_update(
            handle, SimpleNamespace(), {"event_from_user": SimpleNamespace(language_code=code)}
        )

    assert await asyncio.gather(resolve("zh-Hans"), resolve("fr_CA"), resolve("xx")) == [
        "zh",
        "fr",
        "ru",
    ]
    assert language.get() == "ru"


async def test_bot_select_and_remember_language(session, seeded_bot):
    """Проверяет выбор в реальном диспетчере с имитацией транспорта Telegram."""
    manager = BotManager(ExistingSessionFactory(session))
    bot = manager._create_aiogram_bot(SimpleNamespace(token=None, id=seeded_bot.id), dry_run=True)
    if not hasattr(bot.session, "middleware"):
        pytest.skip("Проверка требует aiogram")
    dispatcher = manager._build_dispatcher(seeded_bot.id)
    sent = []

    async def capture(make_request, bot, method):
        """Читает итоговый метод до сериализации заглушкой Telegram."""
        sent.append(method)
        return await make_request(bot, method)

    bot.session.middleware(capture)

    async def send(data):
        """Передаёт тестовое обновление без обращения к сети."""
        await dispatcher.feed_update(bot, Update.model_validate(data, context={"bot": bot}))

    raw = start_update()
    raw["message"]["from"]["language_code"] = "es-MX"
    await send(raw)
    assert "Paso 1 de 4" in sent[-1].text
    message = raw["message"]
    await send(
        {
            "update_id": 2,
            "callback_query": {
                "id": "language",
                "from": message["from"],
                "chat_instance": "test",
                "message": message,
                "data": "locale:ja",
            },
        }
    )
    user = await UserRepository(session).get_by_telegram_id(
        bot_id=seeded_bot.id, telegram_id=message["from"]["id"]
    )
    assert user.interface_language == "ja"
    raw["update_id"] = 3
    await send(raw)
    assert "ステップ 1/4" in sent[-1].text
    raw["update_id"] = 4
    message.pop("entities")
    message["text"] = translate(BTN_PRODUCTS, "ja")
    await send(raw)
    assert translate(NOTICE, "ja") in sent[-1].text
    raw["update_id"] = 5
    message["text"] = "/support"
    message["entities"] = [{"type": "bot_command", "offset": 0, "length": 8}]
    await send(raw)
    assert "/language" in sent[-1].text
    assert "/paysupport" in sent[-1].text
    assert translate("Если деньги списались, не плати повторно.", "ja") in sent[-1].text
    assert language.get() == "ru"
    await bot.session.close()


async def test_browser_language_switch(session, seeded_bot, monkeypatch):
    """Проверяет экран 375 пикселей, возврат на русский и неизменность введённых данных."""
    import os

    from app.config import settings
    from tests.test_stage3_admin import _login
    from tests.test_stage5_telegram_runtime import async_client_with_session

    api = pytest.importorskip("playwright.async_api")
    monkeypatch.setattr(settings, "web_shop_enabled", True)
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    seeded_bot.brand_name = "АстроПочерк"
    async with await async_client_with_session(session) as client, api.async_playwright() as driver:
        try:
            engine = await driver.chromium.launch(executable_path=os.getenv("ASTRO_QA_CHROMIUM"))
        except api.Error as exc:
            if "Executable doesn't exist" in str(exc):
                pytest.skip("В этом окружении нет Chromium для Playwright")
            raise
        page = await engine.new_page(viewport={"width": 375, "height": 830}, locale="ru-RU")

        async def local(route):
            """Перехватывает запросы до обращения к сети."""
            url = route.request.url
            if not url.startswith("https://test.invalid/"):
                await route.abort()
                return
            response = await client.get(url.removeprefix("https://test.invalid"))
            await route.fulfill(
                status=response.status_code,
                body=response.content,
                content_type=response.headers.get("content-type", "text/plain"),
            )

        await page.route("**/*", local)
        for name in ("shop", "miniapp", "admin", "dashboard"):
            path = f"/{name}/{seeded_bot.id}" if name != "admin" else "/admin/login"
            if name == "dashboard":
                await _login(client)
                path = "/admin"
            await page.goto("https://test.invalid" + path, wait_until="networkidle")
            control = page.locator("[data-astro-language] select")
            for code in ("de", "ja", "es", "fr", "zh", "en", "ru"):
                await control.select_option(code, timeout=5000)
                await page.locator(f'html[lang^="{code}"]').wait_for(timeout=5000)
                assert await page.evaluate("document.documentElement.scrollWidth") <= 375
                if name == "dashboard":
                    assert await page.locator("h1").inner_text() == translate("Dashboard", code)
                    labels = await page.locator(".stat-label").all_text_contents()
                    assert translate("Успешных оплат", code) in labels
                if name in ("shop", "miniapp"):
                    note = page.locator("[data-language-note]")
                    assert await note.is_hidden() == (code == "ru")
                    if code != "ru":
                        assert await note.text_content() == translate(NOTICE, code)
                    assert translate("Финансы", code) in await page.locator("body").inner_text()
            if name == "miniapp":
                await page.locator('nav a[href="#profile"]').click()
                await page.locator("#name").fill("Финансы")
                await page.locator("#birth_date").fill("1992年7月10日")
                await control.select_option("ja")
                await page.locator('html[lang="ja"]').wait_for()
                assert await page.locator("#name").input_value() == "Финансы"
                assert await page.locator("#birth_date").input_value() == "1992年7月10日"
                await page.reload(wait_until="networkidle")
                await page.locator('html[lang="ja"]').wait_for()
        await engine.close()
