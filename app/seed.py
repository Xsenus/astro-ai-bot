"""Русский комментарий: модуль `app/seed.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import asyncio
from decimal import Decimal

from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.bot import Bot, BotPaymentSetting, BotReportSetting
from app.models.product import Product
from app.models.prompt import Prompt
from app.services.bots.token_crypto import TokenCrypto
from app.services.bots.telegram_settings import TELEGRAM_WEBHOOK_SECRET_KEY, get_bot_setting, set_bot_webhook_secret

PRODUCTS = [
    ("free_mini_report", "Бесплатный мини-отчёт", "Короткий персональный разбор для знакомства с продуктом.", Decimal("0"), 10),
    ("finance_report", "Финансы", "Денежные сценарии, таланты и практические финансовые рекомендации.", Decimal("599"), 20),
    ("relationship_report", "Отношения", "Паттерны близости, коммуникации и совместимости.", Decimal("599"), 30),
    ("child_report", "Детский гороскоп", "Понимание характера, интересов и мягких способов поддержки ребёнка.", Decimal("999"), 40),
    ("solar_year_report", "Соляр на год", "Главные темы персонального года, точки роста и ритм действий.", Decimal("1199"), 50),
    ("vip_all_reports", "VIP-пакет", "Комплексный пакет: личность, финансы, отношения, соляр и рекомендации.", Decimal("2299"), 60),
]

PROMPT_TEMPLATE = """Создай персональный астрологический отчёт типа {product_code} для {name}.

Профиль рождения: {birth_profile}
Продукт: {product_title}
Язык: {language}
Astro JSON: {astro_json}
Стиль: {report_style}
Дисклеймер: {disclaimers}

Обязательная структура:
{output_structure}

Правила безопасности:
{safety_rules}

Пиши структурно, тепло, без фатализма и с персональными рекомендациями."""

SAFETY_RULES = """Без медицинских диагнозов, финансовых гарантий, категоричных предсказаний, фатализма, страха и давления. Для детского отчёта не использовать ярлыки и диагнозы."""

OUTPUT_STRUCTURES = {
    "free_mini_report": "Короткое приветствие; 3 персональных инсайта; 2 сильные стороны; 1 зона роста; мягкий CTA купить полный отчёт; дисклеймер.",
    "finance_report": "Денежный стиль; сильные стороны в заработке; риски в деньгах; подходящие форматы работы; рекомендации; ближайший фокус; дисклеймер.",
    "relationship_report": "Стиль близости; потребности в отношениях; сильные стороны; повторяющиеся сценарии; рекомендации; что важно обсудить с партнёром; дисклеймер.",
    "child_report": "Темперамент; сильные стороны ребёнка; обучение и мотивация; как родителю поддерживать; чего избегать; дисклеймер.",
    "solar_year_report": "Главная тема года; возможности; зоны осторожности; отношения; деньги/работа; личный рост; рекомендации по кварталам; дисклеймер.",
    "vip_all_reports": "Общая персональная карта; финансы; отношения; соляр; общий план действий; итоговые рекомендации; дисклеймер.",
}




async def seed_session(session):
    """Русский комментарий: функция `seed_session` в `app/seed.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Seed demo bot/products/prompts into an existing AsyncSession for tests."""
    result = await session.execute(select(Bot).where(Bot.slug == "demo-astro"))
    bot = result.scalar_one_or_none()
    if bot is None:
        bot = Bot(
            name="Demo Astro Bot",
            slug="demo-astro",
            status="active",
            default_language="ru",
            brand_name="ASTRO AI",
            brand_primary_color="#7C3AED",
            brand_secondary_color="#F5D0FE",
            welcome_text="Привет! Я помогу подготовить персональный астрологический мини-разбор по твоим данным рождения. Это займёт пару минут.",
        )
        session.add(bot)
        await session.flush()
    else:
        bot.status = "active"
        bot.default_language = "ru"
        bot.brand_name = "ASTRO AI"
        bot.brand_primary_color = "#7C3AED"
        bot.brand_secondary_color = "#F5D0FE"
        bot.welcome_text = bot.welcome_text or "Привет! Я помогу подготовить персональный астрологический мини-разбор по твоим данным рождения. Это займёт пару минут."

    demo_token = settings.demo_telegram_token or settings.telegram_bot_token
    if demo_token:
        bot.telegram_token_encrypted = TokenCrypto().encrypt(demo_token)
        bot.telegram_username = bot.telegram_username or "demo_astro_bot"

    if await get_bot_setting(session, bot_id=bot.id, key=TELEGRAM_WEBHOOK_SECRET_KEY) is None:
        await set_bot_webhook_secret(session, bot_id=bot.id, secret=settings.telegram_webhook_secret)

    existing_payment_setting = (
        await session.execute(
            select(BotPaymentSetting).where(BotPaymentSetting.bot_id == bot.id, BotPaymentSetting.provider == "mock")
        )
    ).scalar_one_or_none()
    if existing_payment_setting is None:
        session.add(BotPaymentSetting(bot_id=bot.id, provider="mock", is_active=True))
    else:
        existing_payment_setting.is_active = True

    existing_report_setting = (
        await session.execute(select(BotReportSetting).where(BotReportSetting.bot_id == bot.id))
    ).scalar_one_or_none()
    if existing_report_setting is None:
        session.add(
            BotReportSetting(
                bot_id=bot.id,
                pdf_theme="cosmic_luxury",
                primary_color="#7C3AED",
                secondary_color="#F5D0FE",
                footer_text="ASTRO AI · персональный цифровой отчёт",
                disclaimer_text="Отчёт носит информационно-развлекательный характер и не заменяет консультации специалистов.",
                cover_title="Персональный астрологический отчёт",
                cover_subtitle="Красивая карта ключевых тем, сильных сторон и практических шагов.",
                contact_text="Поддержка и дополнительные отчёты доступны в Telegram-боте ASTRO AI.",
                support_url=bot.support_url,
            )
        )
    else:
        existing_report_setting.pdf_theme = existing_report_setting.pdf_theme or "cosmic_luxury"
        existing_report_setting.primary_color = "#7C3AED"
        existing_report_setting.secondary_color = "#F5D0FE"
        existing_report_setting.footer_text = existing_report_setting.footer_text or "ASTRO AI · персональный цифровой отчёт"
        existing_report_setting.disclaimer_text = existing_report_setting.disclaimer_text or "Отчёт носит информационно-развлекательный характер и не заменяет консультации специалистов."
        existing_report_setting.cover_title = existing_report_setting.cover_title or "Персональный астрологический отчёт"
        existing_report_setting.cover_subtitle = existing_report_setting.cover_subtitle or "Красивая карта ключевых тем, сильных сторон и практических шагов."
        existing_report_setting.contact_text = existing_report_setting.contact_text or "Поддержка и дополнительные отчёты доступны в Telegram-боте ASTRO AI."
        existing_report_setting.support_url = existing_report_setting.support_url or bot.support_url

    for code, title, description, price, sort_order in PRODUCTS:
        existing_product = (
            await session.execute(select(Product).where(Product.bot_id.is_(None), Product.code == code))
        ).scalar_one_or_none()
        if existing_product is None:
            session.add(
                Product(
                    bot_id=None,
                    code=code,
                    title=title,
                    description=description,
                    price=price,
                    currency="RUB",
                    is_active=True,
                    sort_order=sort_order,
                )
            )
        else:
            existing_product.title = title
            existing_product.description = description
            existing_product.price = price
            existing_product.currency = "RUB"
            existing_product.is_active = True
            existing_product.sort_order = sort_order

        existing_prompt = (
            await session.execute(
                select(Prompt).where(Prompt.bot_id.is_(None), Prompt.code == code, Prompt.version == "v1")
            )
        ).scalar_one_or_none()
        if existing_prompt is None:
            session.add(
                Prompt(
                    bot_id=None,
                    code=code,
                    version="v1",
                    system_prompt="Ты — бережный астрологический аналитик ASTRO AI. Не давай медицинских, юридических и финансовых гарантий.",
                    user_prompt_template=PROMPT_TEMPLATE,
                    safety_rules=SAFETY_RULES,
                    output_structure=OUTPUT_STRUCTURES.get(code),
                    is_active=True,
                )
            )
        else:
            existing_prompt.system_prompt = existing_prompt.system_prompt or "Ты — бережный астрологический аналитик ASTRO AI. Не давай медицинских, юридических и финансовых гарантий."
            existing_prompt.user_prompt_template = existing_prompt.user_prompt_template or PROMPT_TEMPLATE
            existing_prompt.safety_rules = existing_prompt.safety_rules or SAFETY_RULES
            existing_prompt.output_structure = existing_prompt.output_structure or OUTPUT_STRUCTURES.get(code)
            existing_prompt.is_active = True
    await session.flush()
    return bot


async def seed() -> None:
    """Русский комментарий: функция `seed` в `app/seed.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not settings.seed_demo_data:
        print("Seed skipped: SEED_DEMO_DATA=false")
        return
    async with AsyncSessionLocal() as session:
        await seed_session(session)
        await session.commit()


def run() -> None:
    """Русский комментарий: функция `run` в `app/seed.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    asyncio.run(seed())


if __name__ == "__main__":
    run()
