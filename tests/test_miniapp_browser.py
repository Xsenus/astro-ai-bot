"""Проверка старта Mini App и перехода к анкете в мобильном Chromium без доступа в Сеть."""

import os
from urllib.parse import urlsplit

import httpx
import pytest
from playwright.async_api import async_playwright

from app.database import get_session
from app.main import create_app


@pytest.mark.parametrize(
    ("locale", "titles"),
    [
        ("ru-RU", ("Финансы", "Отношения", "Соляр на год")),
        ("en-US", ("Finances", "Relationships", "Solar return")),
    ],
)
async def test_catalog_and_profile_in_mobile_chromium(session, seeded_bot, locale, titles):
    """Загружает HTML, стили, сборку JS и настоящий каталог исключительно через локальный ASGI."""
    app = create_app()

    async def local_session():
        """Использует уже заполненную тестовую базу."""
        yield session

    app.dependency_overrides[get_session] = local_session
    origin = "https://miniapp.test"
    assets = []
    errors = []
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=origin) as client:

        async def local_only(route):
            """Передаёт запросы в ASGI и имитирует просмотр витрины вне Telegram."""
            url = route.request.url
            if url == "https://telegram.org/js/telegram-web-app.js":
                await route.fulfill(content_type="application/javascript", body="")
                return
            if not url.startswith(origin + "/") or route.request.method != "GET":
                errors.append("Неожиданный запрос")
                await route.abort()
                return
            reply = await client.get(url)
            assets.append(urlsplit(url).path)
            if reply.status_code != 200:
                errors.append((urlsplit(url).path, reply.status_code))
            await route.fulfill(
                status=reply.status_code, headers=dict(reply.headers), body=reply.content
            )

        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                executable_path=os.getenv("ASTRO_QA_CHROMIUM")
            )
            try:
                page = await browser.new_page(viewport={"width": 390, "height": 844}, locale=locale)
                page.on("pageerror", lambda error: errors.append(str(error)))
                await page.route("**/*", local_only)
                await page.goto(f"{origin}/miniapp/{seeded_bot.id}")
                cards = page.locator("#products h3")
                await cards.filter(has_text=titles[0]).first.wait_for(state="visible")
                assert set(titles) <= set(await cards.all_text_contents())
                assert await page.locator("html").get_attribute("lang") == locale.split("-")[0]
                assert await page.locator("body").get_attribute("data-theme") == "planets"
                assert "/report-assets/sky.css" in assets
                compare = page.locator('[data-panel="report-comparison"]')
                await compare.click(timeout=3000)
                assert await page.locator("#report-comparison[open]").count() == 1
                await page.set_viewport_size({"width": 320, "height": 680})
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                await page.set_viewport_size({"width": 390, "height": 844})
                await page.locator('#catalog .hero a[href="#profile"]').click()
                await page.locator("#profile").wait_for(state="visible")
                assert await page.locator("#catalog").is_hidden()
                await page.locator('nav a[href="#catalog"]').click()
                await page.locator("#catalog").wait_for(state="visible")
                assert await page.locator("#profile").is_hidden()
            finally:
                await browser.close()
    assert not errors
    assert assets.count("/miniapp/assets/miniapp.js") == 1
    assert f"/miniapp/{seeded_bot.id}/catalog" in assets
