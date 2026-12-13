"""Русский комментарий: модуль `app/bot/handlers/reports.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import re
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import is_shared_chat, private_chat_telegram_id
from app.bot.handlers.report_trials import TrialChoice, trial_menu_button
from app.bot.handlers.sky import SKY_NOW_ACTION
from app.bot.keyboards.main import BTN_PRODUCTS, BTN_SKY
from app.bot.keyboards.products import product_price_text, products_keyboard
from app.config import settings
from app.localization import NOTICE, language, translate
from app.models.product import Product
from app.repositories.products import ProductRepository
from app.services.payments.stars_checkout import TelegramCheckoutOptions, telegram_checkout_options
from app.services.reports.career import CAREER_PRODUCT
from app.services.reports.catalog import (
    PAIR_PRODUCT, REPORT_EDITIONS, finance_method_example, moon_method_comparison_params, report_methodology,
)
from app.services.reports.child_observations import CHILD_FOCUS_LABELS, CHILD_PRODUCT, ChildFocus, child_observation_examples
from app.services.reports.finance_focus import FINANCE_FOCUS_LABELS, FINANCE_PRODUCT
from app.services.reports.practice_links import miniapp_report_picker_url, miniapp_sky_url
from app.services.reports.samples import (
    CHILD_SAMPLE_CODES,
    FINANCE_SAMPLE_CODES,
    PAIR_SAMPLE,
    child_sample_focus,
    child_sample_views,
    date_only_sample_code,
    finance_sample_focus,
    finance_sample_views,
    report_sample_file,
    report_sample_worksheet_file,
    sample_product_code,
)
from app.services.reports.themes import COVER_THEMES
from app.services.reports.trial import TRIAL_STEPS

COVER_GALLERY = Path(__file__).resolve().parents[3] / "templates/assets/covers/all-covers.jpg"
REPORT_DETAIL_PREFIX = "report_detail:"
REPORT_COMPARE_ACTION = "report_compare"
FINANCE_SAMPLES_ACTION = "report_finance_samples"
CHILD_SAMPLES_ACTION = "report_child_samples"
CHILD_EXAMPLES_ACTION = "report_child_examples"
FOCUS_SAMPLE_MENUS = {
    FINANCE_PRODUCT: (FINANCE_SAMPLES_ACTION, "Примеры по финансовым задачам", finance_sample_views),
    CHILD_PRODUCT: (CHILD_SAMPLES_ACTION, "Примеры детского отчёта по ситуациям", child_sample_views),
}


def _focus_sample_menu(product_code: str):
    """Возвращает меню тематических образцов при доступном расчёте и опубликованных файлах."""
    menu = FOCUS_SAMPLE_MENUS.get(product_code)
    return menu if settings.astro_ephemeris_enabled and menu and menu[2]() else None


class ChildExampleChoice(CallbackData, prefix="child_example"):
    """Открывает общедоступный пример по возрасту и наблюдаемой ситуации."""

    age: int
    focus: ChildFocus | None = None

    def button(self, label: str) -> InlineKeyboardButton:
        """Сохраняет возрастную группу и ситуацию в кнопке."""
        return InlineKeyboardButton(text=label, callback_data=self.pack())

_REPORT_NAMES = {
    "free_mini_report": re.compile(r"\bмини[\s\-‑]?(?:разбор|отчет)\w*\b"),
    "finance_report": re.compile(r"\bфинанс(?:ы|ов\w*|ам|ах|ами)\b"),
    CAREER_PRODUCT: re.compile(r"\b(?:карьер\w*(?: и работ\w*)?|профессиональн\w+ разбор)\b"),
    PAIR_PRODUCT: re.compile(r"\b(?:отношени\w*|совместимост\w*|парн\w* (?:отчет|разбор)\w*|для двоих)\b"),
    "child_report": re.compile(r"\b(?:детск\w*|для ребенка)\b"),
    "solar_year_report": re.compile(r"\b(?:соляр\w*|годов\w* (?:отчет|разбор)\w*)\b"),
    "vip_all_reports": re.compile(r"\b(?:vip|вип)\b"),
}
_REPORT_REQUEST = re.compile(
    r"\b(?:что\s+(?:я\s+)?(?:входит|внутри|получу|включает|дает|будет)|состав|"
    r"стои(?:т|ть|мость)|стоят|цен[аыуе]|прайс|сколько\s+страниц|отлич(?:а\w*|и\w*)|разниц\w*|"
    r"сравн\w*|вариант\w*|пример\w*|образ[ец]\w*)\b",
)
_REPORT_WORD = re.compile(r"\b(?:отчет|разбор|программ|pdf)\w*\b")
_REPORT_OPTIONS = re.compile(
    r"\bкакие\s+(?:есть\s+)?(?:платные\s+|астрологические\s+)?(?:отчеты|разборы|программы)\b"
    r"|\bкакой\s+(?:отчет|разбор)\s+выбрать\b",
)
_REPORT_PERIOD = re.compile(
    r"\b(?:на\s+какой\s+(?:срок|период)|за\s+какой\s+период|"
    r"на\s+сколько\s+(?:дней|недель|месяцев)|период\s+расчета)\b",
)
_COVER_REQUEST = re.compile(r"\b(?:какие|какую|сколько|выбор|выбрать|посмотреть|покажи)\b.*\b(?:обложк|оформлени)\w*\b")
_COVER_TEMPLATE_COUNT = re.compile(
    r"\b(?:сколько|много)\s+(?:(?:у нас|у вас|сейчас)\s+)*шаблонов"
    r"(?:\s+(?:pdf|пдф|отчетов))?(?=\s*[?!.]|$)",
)
_REPORT_CALCULATION = re.compile(
    r"\bкак\s+(?:(?:вы|ты)\s+)?(?:стро\w*|счита\w*|рассчитыва\w*|формиру\w*|созда\w*|собира\w*)\b"
    r"|\bна\s+чем\s+основан\w*\b|\b(?:источник\w*|база\s+данных|бд)\b"
    r"|\bоткуда\s+(?:(?:вы|ты|бот)\s+)?(?:бер\w*|получ\w*|данные|информация)\b"
    r"|\bактуальн\w*\s+(?:данн\w*|информаци\w*)\b",
)
_CALCULATION_SUBJECT = re.compile(r"\b(?:отчет|разбор|прогноз|гороскоп|карт|данн|информаци|эфемерид|положени)\w*\b")
_REPORT_AI = re.compile(
    r"\b(?:использу\w*|пиш\w*|генериру\w*|участву\w*)\b.*\b(?:ии|ai|нейросет\w*|chatgpt|openai)\b"
    r"|\b(?:ии|ai|нейросет\w*|chatgpt|openai)\b.*\b(?:использу\w*|пиш\w*|генериру\w*|участву\w*)\b",
)
_PRIVATE_DATA_REQUEST = re.compile(
    r"\b(?:мо(?:и|их|им|ими)|личн\w*|персональн\w*)\s+данн\w*\b|\b(?:конфиденциальност|приватност)\w*\b",
)


def _catalog_price(product: Product, checkout: TelegramCheckoutOptions) -> str:
    """Различает бесплатный разбор и платную программу без заданной цены."""
    if product.code != "free_mini_report" and product.price <= 0 and product.code not in checkout.stars:
        return "цена уточняется"
    return product_price_text(product, checkout.stars)


async def _send_report_details(message: Message, product: Product, checkout: TelegramCheckoutOptions) -> None:
    """Показывает состав, условия анкеты и действия для одной программы."""
    edition = REPORT_EDITIONS[product.code]
    paid = product.code in TRIAL_STEPS
    lines = [
        f"{edition.icon} {product.title} · {_catalog_price(product, checkout)}",
        edition.promise,
        f"{edition.format}\n" + "\n".join(f"• {section}" for section in edition.sections),
        edition.birth_details,
        f"Практический результат\n{edition.result}",
    ]
    if paid:
        lines.insert(3, "Нумерология · число жизненного пути, личный год и 12 месяцев с вопросами для сверки.")
    elif product.code == "free_mini_report":
        lines.append("Чтобы получить мини-разбор, заполни анкету через /profile.")
    if settings.astro_ephemeris_enabled:
        lines.insert(-1, f"Период расчёта\n{edition.calculation_period}")
    shared = is_shared_chat(message)
    rows = []
    focus_menu = _focus_sample_menu(product.code)
    if focus_menu:
        rows.append([InlineKeyboardButton(text=focus_menu[1], callback_data=focus_menu[0])])
    elif report_sample_file(product.code):
        rows.append([InlineKeyboardButton(text="Открыть пример PDF", callback_data=f"report_sample:{product.code}")])
    if product.code == PAIR_PRODUCT and report_sample_file(PAIR_SAMPLE):
        rows.append([InlineKeyboardButton(text="Пример для двоих", callback_data=f"report_sample:{PAIR_SAMPLE}")])
    if product.code == CHILD_PRODUCT and settings.astro_ephemeris_enabled:
        rows.append([InlineKeyboardButton(text="Примеры упражнений по возрасту", callback_data=CHILD_EXAMPLES_ACTION)])
    if not focus_menu and settings.astro_ephemeris_enabled and (variant := date_only_sample_code(product.code)):
        rows.append([InlineKeyboardButton(text="Пример без точного времени", callback_data=f"report_sample:{variant}")])
    if paid and settings.astro_ephemeris_enabled:
        if shared:
            lines.append("Для бесплатной пробы открой личный чат с ботом и отправь /try.")
        else:
            rows.append([TrialChoice(action="profiles", product_id=product.id).button("Попробовать бесплатно")])
    if not shared and checkout.can_buy(product):
        rows.append([InlineKeyboardButton(text="Перейти к оформлению", callback_data=f"product:{product.id}")])
        if checkout.mock:
            lines.append("Тестовая оплата без списания.")
    rows.append([InlineKeyboardButton(text="Сравнить отчёты", callback_data=REPORT_COMPARE_ACTION)])
    await message.answer("\n\n".join(lines), parse_mode=None, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def send_report_catalog_details(
    message: Message, *, session: AsyncSession, bot_id: int, codes: tuple[str, ...] = (),
) -> None:
    """Выбирает активные программы и цены текущего бота для карточки или сравнения."""
    products = [product for product in await ProductRepository(session).list_for_bot(bot_id)
                if product.code in REPORT_EDITIONS and (not codes or product.code in codes)]
    if not products:
        await message.answer("Открой /reports, чтобы посмотреть доступные программы.")
        return
    checkout = await telegram_checkout_options(session, bot_id, telegram_id=private_chat_telegram_id(message))
    if len(products) == 1:
        await _send_report_details(message, products[0], checkout)
        return
    lines = ["Сравнение отчётов"]
    rows = []
    for product in products:
        edition = REPORT_EDITIONS[product.code]
        period = f"\nПериод расчёта · {edition.calculation_period}" if settings.astro_ephemeris_enabled else ""
        lines.append(
            f"{edition.icon} {product.title} · {_catalog_price(product, checkout)}\n"
            f"{edition.promise}\n{edition.result}{period}"
        )
        title = f"{edition.icon} {product.title}"[:64]
        rows.append([InlineKeyboardButton(text=title, callback_data=f"{REPORT_DETAIL_PREFIX}{product.code}")])
    await message.answer("\n\n".join(lines), parse_mode=None, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def answer_report_catalog_question(message: Message, *, session: AsyncSession, bot_id: int) -> bool:
    """Отвечает на вопросы о программе при помощи витрины выбранного бота."""
    text = " ".join((message.text or "")[:1000].casefold().replace("ё", "е").split())
    asking_covers = bool(_COVER_REQUEST.search(text) or _COVER_TEMPLATE_COUNT.search(text))
    asking_calculation = _CALCULATION_SUBJECT.search(text) and _REPORT_CALCULATION.search(text)
    if (_REPORT_AI.search(text) or asking_calculation) and not _PRIVATE_DATA_REQUEST.search(text) and (
        asking_covers or not _REPORT_REQUEST.search(text)
    ):
        await _show_report_methodology(message, bot_id, show_covers=asking_covers)
        return True
    if asking_covers:
        rows = [[InlineKeyboardButton(text="Посмотреть обложки", callback_data="cover_gallery")]]
        await message.answer(
            f"Можно выбрать одно из {len(COVER_THEMES)} оформлений PDF. Любая обложка входит в цену отчёта.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if COVER_GALLERY.is_file() else None,
        )
        return True
    codes = tuple(code for code, pattern in _REPORT_NAMES.items() if pattern.search(text))
    product_name = len(codes) == 1 and _REPORT_NAMES[codes[0]].fullmatch(text.strip(" .!?"))
    asking_details = _REPORT_REQUEST.search(text) and (codes or _REPORT_WORD.search(text))
    comparing = len(codes) > 1 and " или " in text
    asking_period = _REPORT_PERIOD.search(text) and (codes or _REPORT_WORD.search(text))
    if not (product_name or asking_details or comparing or asking_period or _REPORT_OPTIONS.search(text)):
        return False
    await send_report_catalog_details(message, session=session, bot_id=bot_id, codes=codes)
    return True


async def open_report_catalog_details(callback: CallbackQuery, bot_id: int, session: AsyncSession) -> None:
    """Открывает актуальную карточку или сравнение из кнопки Telegram."""
    data = callback.data or ""
    code = data.removeprefix(REPORT_DETAIL_PREFIX)
    if data != REPORT_COMPARE_ACTION and code not in REPORT_EDITIONS:
        await callback.answer("Эта программа недоступна.", show_alert=True)
        return
    await callback.answer()
    if isinstance(callback.message, Message):
        codes = () if data == REPORT_COMPARE_ACTION else (code,)
        await send_report_catalog_details(callback.message, session=session, bot_id=bot_id, codes=codes)


async def send_products_menu(
    message: Message, *, session: AsyncSession, bot_id: int, cover_theme: str | None = None,
) -> None:
    """Русский комментарий: функция `send_products_menu` в `app/bot/handlers/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    products = await ProductRepository(session).list_for_bot(bot_id=bot_id, only_active=True)
    checkout = await telegram_checkout_options(session, bot_id, telegram_id=private_chat_telegram_id(message))
    paid_products = [product for product in products if checkout.can_buy(product)]
    can_compare = any(item.code in REPORT_EDITIONS and item.code != "free_mini_report" for item in products)
    if paid_products:
        intro = "Выбери полный отчёт\n\nНажми на тему, чтобы узнать подробности. После оплаты PDF придёт в этот чат."
        if checkout.mock:
            intro = "Тестовая оплата без списания.\n\n" + intro
    elif any(product.code != "free_mini_report" for product in products):
        topics = [item.title for item in products if item.code != "free_mini_report"]
        intro = "Оплата отчётов в Telegram пока недоступна.\n\n" + " · ".join(topics[:10])
    else:
        intro = "Пока нет доступных полных отчётов."
    if cover_theme and paid_products:
        intro = f"Оформление PDF · {COVER_THEMES[cover_theme]}\n\n{intro}"
    keyboard = products_keyboard(paid_products, checkout.stars or None, cover_theme=cover_theme)
    if can_compare:
        keyboard.inline_keyboard.append([InlineKeyboardButton(text="Сравнить отчёты", callback_data=REPORT_COMPARE_ACTION)])
    resources = [InlineKeyboardButton(text="ⓘ Как строится отчёт", callback_data="report_method")]
    if any(report_sample_file(product.code) for product in products):
        resources.insert(0, InlineKeyboardButton(text="📖 Примеры PDF", callback_data="report_samples"))
    keyboard.inline_keyboard.append(resources)
    if not is_shared_chat(message) and settings.astro_ephemeris_enabled and products and (picker_url := miniapp_report_picker_url(bot_id)):
        keyboard.inline_keyboard.append([InlineKeyboardButton(text="🚀 Подобрать в Mini App", web_app=WebAppInfo(url=picker_url))])
    if settings.astro_ephemeris_enabled and any(product.code in TRIAL_STEPS for product in products):
        keyboard.inline_keyboard.append([trial_menu_button()])
    if paid_products:
        keyboard.inline_keyboard.append([InlineKeyboardButton(text="🎨 Выбрать оформление", callback_data="cover_gallery")])
    if language.get() != "ru":
        intro += "\n\n" + translate(NOTICE)
    await message.answer(intro, reply_markup=keyboard)


async def choose_report(message: Message, bot_id: int, session: AsyncSession):
    """Русский комментарий: функция `choose_report` в `app/bot/handlers/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await send_products_menu(message, session=session, bot_id=bot_id)


async def send_samples_menu(message: Message, bot_id: int, session: AsyncSession) -> None:
    """Показывает доступные образцы без оформления заказа."""
    products = await ProductRepository(session).list_for_bot(bot_id)
    rows = []
    for product in products:
        menu = _focus_sample_menu(product.code)
        if menu or report_sample_file(product.code):
            rows.append([InlineKeyboardButton(
                text=f"{REPORT_EDITIONS[product.code].icon} {product.title}",
                callback_data=menu[0] if menu else f"report_sample:{product.code}",
            )])
    if not rows:
        await message.answer("Примеры пока недоступны.")
        return
    if settings.astro_ephemeris_enabled and any(product.code in TRIAL_STEPS for product in products):
        rows.append([trial_menu_button()])
    await message.answer(
        "Выбери пример PDF. В образцах использованы вымышленные анкеты.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def open_samples_menu(callback: CallbackQuery, bot_id: int, session: AsyncSession) -> None:
    """Открывает образцы из приветствия или каталога."""
    await callback.answer()
    if isinstance(callback.message, Message):
        await send_samples_menu(callback.message, bot_id, session)


async def open_focus_samples(callback: CallbackQuery, bot_id: int, session: AsyncSession) -> None:
    """Показывает PDF по выбранной задаче или ситуации для двух типов анкет."""
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    products = await ProductRepository(session).list_for_bot(bot_id)
    code = CHILD_PRODUCT if callback.data == CHILD_SAMPLES_ACTION else FINANCE_PRODUCT
    examples = FOCUS_SAMPLE_MENUS[code][2]() if settings.astro_ephemeris_enabled and any(
        product.code == code for product in products
    ) else []
    if not examples:
        await callback.message.answer("Примеры пока недоступны. Открой список через /samples.")
        return
    rows = [
        [InlineKeyboardButton(text=f"{choice['label']} · {label}", callback_data=f"report_sample:{variant['code']}")]
        for choice in examples
        for label, variant in (("точное время", choice["exact"]), ("по дате и городу", choice["date_only"]))
        if variant
    ]
    if code == CHILD_PRODUCT:
        rows.append([InlineKeyboardButton(text="Примеры упражнений по возрасту", callback_data=CHILD_EXAMPLES_ACTION)])
    rows.append([InlineKeyboardButton(text="Все отчёты", callback_data="report_samples")])
    choice_label = "ситуацию" if code == CHILD_PRODUCT else "финансовую задачу"
    await callback.message.answer(
        f"Выбери {choice_label} и точность анкеты. Все примеры рассчитаны по вымышленной анкете.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def open_child_examples(
    callback: CallbackQuery, bot_id: int, session: AsyncSession, callback_data: ChildExampleChoice | None = None,
) -> None:
    """Показывает возрастные варианты без ввода и обработки анкеты ребёнка."""
    await callback.answer()
    message = callback.message
    if not isinstance(message, Message):
        return
    products = await ProductRepository(session).list_for_bot(bot_id)
    product = next((item for item in products if item.code == CHILD_PRODUCT), None)
    if product is None or not settings.astro_ephemeris_enabled:
        await message.answer("Эти примеры пока недоступны. Открой список через /samples.")
        return
    groups = child_observation_examples()
    if callback_data is None:
        rows = [[ChildExampleChoice(age=group["id"]).button(group["label"].capitalize())] for group in groups]
        text = "Выбери возраст для примера. Для персональной пробы возраст рассчитается по дате рождения."
    else:
        group = next((item for item in groups if item["id"] == callback_data.age), None)
        if group is None:
            await message.answer("Этот возраст недоступен в примерах. Открой список через /samples.")
            return
        example = next((item for item in group["situations"] if item["focus"] == callback_data.focus), None)
        if example is None:
            rows = [[ChildExampleChoice(age=group["id"], focus=item["focus"]).button(item["label"])]
                    for item in group["situations"]]
            text = f"{group['label'].capitalize()} · выбери ситуацию"
        else:
            text = "\n\n".join((
                f"{group['label'].capitalize()} · {example['label']}", example["situation"],
                f"Что попробовать · {example['change']}", f"Что заметить · {example['observe']}",
                f"Пример записи · {example['example']}", f"Как вернуться к наблюдению · {example['review']}",
            ))
            rows = [[ChildExampleChoice(age=group["id"]).button("Другие ситуации")]]
            if not is_shared_chat(message):
                trial = TrialChoice(action="profiles", product_id=product.id, focus=example["focus"])
                rows.insert(0, [trial.button("Попробовать эту ситуацию")])
        rows.append([InlineKeyboardButton(text="Другой возраст", callback_data=CHILD_EXAMPLES_ACTION)])
    await message.answer(text, parse_mode=None, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _show_report_methodology(message: Message, bot_id: int, *, show_covers: bool = False) -> None:
    """Объясняет источники и даёт переход к проверяемому расчёту без анкеты."""
    lines = ["Как строится отчёт", *report_methodology()]
    rows = [[InlineKeyboardButton(text=BTN_SKY, callback_data=SKY_NOW_ACTION)]]
    if url := miniapp_sky_url(bot_id):
        rows.append([InlineKeyboardButton(
            text="Сравнить расстояние до Луны", url=f"{url}&{moon_method_comparison_params()}",
        )])
        if settings.astro_ephemeris_enabled and not is_shared_chat(message):
            if calendar_url := miniapp_sky_url(bot_id, view="personal-calendar"):
                rows.append([InlineKeyboardButton(text="Мои транзиты на 4 недели", web_app=WebAppInfo(url=calendar_url))])
            if comparison_url := miniapp_sky_url(bot_id, view="birth-time"):
                rows.append([InlineKeyboardButton(text="Проверить время рождения", web_app=WebAppInfo(url=comparison_url))])
    else:
        lines.append("Для другой даты отправь /sky с датой в формате ДД.ММ.ГГГГ.")
    if (example := finance_method_example()) and (url := miniapp_sky_url(bot_id, moment=example.moment)):
        rows.append([InlineKeyboardButton(text="Небо на дату примера", url=url)])
    if show_covers and not settings.astro_ephemeris_enabled:
        lines.append(f"Для платных PDF доступно {len(COVER_THEMES)} оформлений.")
    if show_covers and COVER_GALLERY.is_file():
        rows.append([InlineKeyboardButton(text="Посмотреть обложки", callback_data="cover_gallery")])
    await message.answer("\n\n".join(lines), parse_mode=None, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def send_report_methodology(callback: CallbackQuery, bot_id: int) -> None:
    """Открывает объяснение расчётов из каталога Telegram."""
    await callback.answer()
    if isinstance(callback.message, Message):
        await _show_report_methodology(callback.message, bot_id)


async def show_cover_gallery(callback: CallbackQuery) -> None:
    """Показывает обложки и позволяет выбрать тему для будущего заказа."""
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    buttons = [InlineKeyboardButton(text=name, callback_data=f"cover_choice:{key}") for key, name in COVER_THEMES.items()]
    await callback.message.answer_photo(
        FSInputFile(COVER_GALLERY),
        caption="Выбери оформление, затем отчёт. Любая обложка входит в цену.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[buttons[i:i + 2] for i in range(0, len(buttons), 2)]),
    )


async def select_cover_theme(callback: CallbackQuery, bot_id: int, session: AsyncSession) -> None:
    """Открывает каталог с уже выбранным оформлением PDF."""
    key = (callback.data or "").partition(":")[2]
    if key not in COVER_THEMES:
        await callback.answer("Оформление недоступно.", show_alert=True)
        return
    await callback.answer()
    if isinstance(callback.message, Message):
        await send_products_menu(callback.message, session=session, bot_id=bot_id, cover_theme=key)


async def send_report_sample(callback: CallbackQuery, bot_id: int, session: AsyncSession) -> None:
    """Выдаёт готовый образец или рабочий лист выбранного активного отчёта."""
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    action, _, code = (callback.data or "").partition(":")
    worksheet = action == "sample_worksheet"
    pdf = report_sample_worksheet_file(code) if worksheet else report_sample_file(code)
    products = await ProductRepository(session).list_for_bot(bot_id)
    product_code = sample_product_code(code)
    product = next((item for item in products if item.code == product_code), None)
    if not (pdf and product):
        await callback.message.answer("Этот пример недоступен. Открой список через /samples.")
        return
    child_focus = child_sample_focus(code)
    if worksheet:
        label = f" Ситуация · {CHILD_FOCUS_LABELS[child_focus]}." if child_focus else ""
        await callback.message.answer_document(
            FSInputFile(pdf, filename=f"astro-list-{code}.pdf"),
            caption="Рабочий лист из примера. Можешь распечатать его и записать свои наблюдения." + label,
            parse_mode=None,
        )
        return
    caption = f"Пример «{product.title}» по вымышленной анкете."
    rows = []
    if report_sample_worksheet_file(code):
        rows.append([InlineKeyboardButton(text="Рабочий лист · 1 стр.", callback_data=f"sample_worksheet:{code}")])
    finance_task = finance_sample_focus(code)
    if finance_task:
        caption += f" Задача · {FINANCE_FOCUS_LABELS[finance_task]}."
    if child_focus:
        caption += f" Ситуация · {CHILD_FOCUS_LABELS[child_focus]}."
    pair_variant = date_only_sample_code(PAIR_SAMPLE)
    if code in {PAIR_SAMPLE, pair_variant}:
        caption = "Парный отчёт «Отношения» по двум вымышленным анкетам."
    elif product_code == PAIR_PRODUCT:
        paired = pair_variant if code.endswith("_date_only") else PAIR_SAMPLE
        if paired and report_sample_file(paired):
            rows.append([InlineKeyboardButton(text="Пример для двоих", callback_data=f"report_sample:{paired}")])
    if settings.astro_ephemeris_enabled and product.code in TRIAL_STEPS:
        rows.append([TrialChoice(action="profiles", product_id=product.id, focus=finance_task or child_focus)
                     .button("Попробовать на своей анкете")])
        if product.code == CHILD_PRODUCT:
            rows.append([InlineKeyboardButton(text="Примеры упражнений по возрасту", callback_data=CHILD_EXAMPLES_ACTION)])
    if code == "free_mini_report":
        caption += " Твой бесплатный мини-разбор придёт текстом в чат."
    if code.endswith("_date_only"):
        caption += " Время рождения неизвестно."
        if (finance_task or child_focus) and settings.astro_ephemeris_enabled:
            exact = FINANCE_SAMPLE_CODES[finance_task] if finance_task else CHILD_SAMPLE_CODES[child_focus]
            if report_sample_file(exact):
                rows.append([InlineKeyboardButton(text="Тот же пример с точным временем", callback_data=f"report_sample:{exact}")])
    elif settings.astro_ephemeris_enabled and (variant := date_only_sample_code(code)):
        rows.append([InlineKeyboardButton(text="Пример без точного времени", callback_data=f"report_sample:{variant}")])
    if finance_task and settings.astro_ephemeris_enabled:
        rows.append([InlineKeyboardButton(text="Другие финансовые задачи", callback_data=FINANCE_SAMPLES_ACTION)])
    if child_focus and settings.astro_ephemeris_enabled:
        rows.append([InlineKeyboardButton(text="Другие ситуации", callback_data=CHILD_SAMPLES_ACTION)])
    await callback.message.answer_document(
        FSInputFile(pdf, filename=f"astro-primer-{code}.pdf"),
        caption=caption,
        parse_mode=None,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None,
    )


def build_router() -> Router:
    """Русский комментарий: функция `build_router` в `app/bot/handlers/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    router = Router(name="reports")
    router.message.register(choose_report, Command("reports"))
    router.message.register(choose_report, F.text == BTN_PRODUCTS)
    router.message.register(send_samples_menu, Command("samples"))
    router.callback_query.register(open_report_catalog_details, F.data == REPORT_COMPARE_ACTION)
    router.callback_query.register(open_report_catalog_details, F.data.startswith(REPORT_DETAIL_PREFIX))
    router.callback_query.register(send_report_methodology, F.data == "report_method")
    router.callback_query.register(show_cover_gallery, F.data == "cover_gallery")
    router.callback_query.register(select_cover_theme, F.data.startswith("cover_choice:"))
    router.callback_query.register(open_samples_menu, F.data == "report_samples")
    router.callback_query.register(open_focus_samples, F.data.in_({FINANCE_SAMPLES_ACTION, CHILD_SAMPLES_ACTION}))
    router.callback_query.register(open_child_examples, F.data == CHILD_EXAMPLES_ACTION)
    router.callback_query.register(open_child_examples, ChildExampleChoice.filter())
    router.callback_query.register(send_report_sample, F.data.startswith("report_sample:"))
    router.callback_query.register(send_report_sample, F.data.startswith("sample_worksheet:"))
    return router


router = build_router()
