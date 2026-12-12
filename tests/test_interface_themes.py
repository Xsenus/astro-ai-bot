"""Проверки оформления, приватного входа и вывода длинного отчёта."""

from html import unescape
from types import SimpleNamespace

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.customer_help import customer_help, public_catalog_answer
from app.bot.handlers.common import is_profile_reply
from app.bot.handlers.start import open_app, start
from app.bot.keyboards.main import BTN_APP, main_menu_keyboard
from app.bot.report_text import mini_report_parts
from app.config import settings
from app.models.bot import BotSetting
from app.services.bots.appearance import (
    DEFAULT_THEME,
    SETTING,
    THEMES,
    interface_theme,
    welcome_art,
)
from tests.test_stage3_admin import _client, _login
from tests.test_stage7_6_bot_handler_paths import FakeMessage


async def test_admin_switches_only_this_bot(session, seeded_bot, monkeypatch):
    """Проверяет все темы от формы до клиентских страниц, включая отказ без CSRF."""
    monkeypatch.setattr(settings, "web_shop_enabled", True)
    path = f"/admin/bots/{seeded_bot.id}"
    original = seeded_bot.telegram_token_encrypted
    async with await _client(session) as client:
        await client.post(path + "/appearance", data={"theme": "atlas"})
        assert await interface_theme(session, seeded_bot.id) == DEFAULT_THEME
        csrf = await _login(client)
        edit = await client.get(path + "/edit")
        assert edit.text.count('name="theme"') == len(THEMES)
        assert (await client.post(path + "/appearance", data={"theme": "atlas"})).status_code == 403
        bad = await client.post(path + "/appearance", data={"theme": "unknown", "csrf_token": csrf})
        assert bad.status_code == 422
        assert await interface_theme(session, seeded_bot.id) == DEFAULT_THEME
        for key, theme in THEMES.items():
            res = await client.post(path + "/appearance", data={"theme": key, "csrf_token": csrf})
            assert res.status_code == 303 and res.headers["location"] == path + "/edit#appearance"
            assert await interface_theme(session, seeded_bot.id) == key
            assert await interface_theme(session, seeded_bot.id + 1) == DEFAULT_THEME
            assert f'value="{key}" checked' in (await client.get(path + "/edit")).text
            catalog = (await client.get(f"/miniapp/{seeded_bot.id}/catalog")).json()
            assert catalog["interface_theme"] == key
            assert f'data-theme="{key}"' in (await client.get(f"/shop/{seeded_bot.id}")).text
            assert (await client.get("/report-assets/telegram/" + theme.banner)).status_code == 200
            assert welcome_art(key).name == ("welcome.jpg" if key == "classic" else theme.banner)
        assert original == seeded_bot.telegram_token_encrypted


async def test_start_uses_configured_image_and_private_web_app(session, seeded_bot, monkeypatch):
    """Проверяет изображение и вход без записи текста кнопки в анкету."""
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example/")
    monkeypatch.setattr(settings, "telegram_api_test_environment", False)
    session.add(BotSetting(bot_id=seeded_bot.id, key=SETTING, value="lunar"))
    await session.commit()
    message = FakeMessage("/start")
    message.chat = SimpleNamespace(type="private")
    state = FSMContext(
        storage=MemoryStorage(), key=StorageKey(bot_id=seeded_bot.id, chat_id=7, user_id=7)
    )
    photos = []

    async def capture(photo, **kwargs):
        """Перехватывает запрос к Telegram локально."""
        photos.append((photo.path, kwargs["reply_markup"].inline_keyboard[0][0]))

    message.answer_photo = capture
    await start(message, state, seeded_bot.id, session)
    image, button = photos[0]
    assert image.name == "sky-lunar.jpg"
    assert (
        "Mini App" in button.text
        and button.web_app.url == f"https://miniapp.example/miniapp/{seeded_bot.id}"
    )
    message.text = BTN_APP
    assert not is_profile_reply(message)
    assert BTN_APP in [b.text for row in main_menu_keyboard().keyboard for b in row]
    await open_app(message, seeded_bot.id)
    assert message.answers[-1][1]["reply_markup"].inline_keyboard[0][0].web_app == button.web_app
    message.chat.type = "group"
    await open_app(message, seeded_bot.id)
    assert not message.answers[-1][1] and "личном" in message.answers[-1][0]
    monkeypatch.setattr(settings, "miniapp_public_url", "https://user@bad.example/")
    assert BTN_APP not in [b.text for row in main_menu_keyboard().keyboard for b in row]


def test_long_report_and_help():
    """Проверяет отсутствие обрезки, неполных тегов и внутренних подписей."""
    raw = "🔭<>&" * 1500
    parts = mini_report_parts(
        "# Мягкий CTA купить полный отчёт\n\n" + raw + "\n\nМягкий дисклеймер: Конец"
    )
    assert len(parts) > 2 and parts[-1].endswith("Об отчёте. Конец")
    assert all(
        len(p.encode("utf-16-le")) < 7900 and p.count("<b>") == p.count("</b>") for p in parts
    )
    assert raw in unescape("".join(parts)) and "CTA" not in parts[0]
    assert "/app" in customer_help("Как открыть Mini App?")
    assert "24 часов" in customer_help("Когда будет готов отчёт?")
    assert "Сравнить" in customer_help("Чем отличаются отчеты?")
    assert "/reports" in customer_help("Почему 599?")


def test_public_answers_use_short_editorial_copy():
    """Проверяет разные темы и блокирует вывод служебного текста на неизвестном ключе."""
    for key, fragment in (
        ("planet_aspect_moon_trine", "Луна"),
        ("astro_planet_south_node", "Южный узел"),
        ("zodiac_aries_overview", "Овен"),
        ("house_3_solar", "3-й дом"),
        ("phase_first_quarter_finance_report", "Первая четверть"),
        ("compat_taurus_aquarius", "Телец и Водолей"),
        ("retrograde_moon_child_report", "нет ретроградных"),
        ("astro_modality_cardinal_child_report", "Кардинальный"),
        ("astro_aspect_square", "Квадрат"),
        ("planet_aspect_", "/support"),
        ("admin_settings", "/support"),
    ):
        text = public_catalog_answer(key, "Внутренняя справка")
        assert fragment in text and "Внутренняя" not in text and len(text) < 360
