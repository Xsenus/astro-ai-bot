"""Русский комментарий: модуль `app/bot/handlers/support.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import re

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import is_shared_chat
from app.bot.handlers.profile import answer_birth_input_help
from app.bot.handlers.reports import answer_report_catalog_question
from app.bot.keyboards.main import BTN_SUPPORT
from app.bot.keyboards.products import price_text
from app.models.bot import Bot
from app.models.order import Order
from app.models.payment import Payment
from app.repositories.users import UserRepository
from app.services.analysis import AnalysisContext
from app.services.analysis.message_analyzer import get_telegram_analyzer
from app.services.payments.checkout_terms import purchase_terms_url
from app.services.payments.stars_checkout import resumable_telegram_payments
from app.services.reports.practice_links import miniapp_orders_url, telegram_order_resume_url


ORDER_LINK_QUESTION = re.compile(
    r"(?=.*\bссылк\w*\b)(?=.*\b(?:заказ|оплат)\w*\b)"
    r".*\b(?:где|найти|восстанов\w*|потер\w*|пропал\w*|вернуть|открыть)\b",
    re.IGNORECASE,
)


async def support(message: Message, current_bot: Bot | None = None):
    """Русский комментарий: функция `support` в `app/bot/handlers/support.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if current_bot and current_bot.support_url:
        await message.answer(f"Поддержка: {current_bot.support_url}\nНапиши туда, если нужна помощь с заказом или отчётом.")
    else:
        await message.answer("Поддержка MVP: напиши администратору проекта и укажи свой Telegram ID и номер заказа, если он есть.")


async def show_terms(message: Message, current_bot: Bot | None = None) -> None:
    """Показывает опубликованные условия по команде /terms."""
    url = purchase_terms_url(current_bot.terms_url if current_bot else None)
    if url is None:
        await message.answer("Условия покупки пока не опубликованы.")
        return
    await message.answer(
        "Здесь можно прочитать условия покупки до оплаты.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Условия покупки", url=url)]]),
    )


async def payment_support(message: Message, session: AsyncSession, bot_id: int, current_bot: Bot | None = None) -> None:
    """Показывает статусы последних покупок только в личном чате покупателя."""
    if is_shared_chat(message) or message.from_user is None:
        await message.answer("Проверь оплату командой /paysupport в личном чате с ботом.")
        return
    account = await UserRepository(session).get_by_telegram_id(bot_id, message.from_user.id)
    recent = (await session.execute(
        select(Order.id, Order.amount, Order.currency, Payment.status)
        .select_from(Payment).join(Order, Order.id == Payment.order_id)
        .where(Payment.bot_id == bot_id, Order.bot_id == bot_id, Order.user_id == account.id)
        .order_by(Payment.id.desc()).limit(5)
    )).all() if account and not account.is_anonymized else []
    status_names = {
        "pending": "ожидает оплаты", "succeeded": "оплачен", "refunded": "платёж возвращён",
        "failed": "ошибка оплаты", "cancelled": "отменён",
    }
    lines = ["Последние оплаты в этом боте"] if recent else ["Оплат в этом боте пока нет."]
    lines.extend(
        f"№{order_id} · {price_text(amount, 'Stars' if currency == 'XTR' else currency)} · {status_names.get(status, status)}"
        for order_id, amount, currency, status in recent
    )
    if current_bot and current_bot.support_url:
        lines.append(f"Напиши в поддержку магазина и укажи номер заказа. {current_bot.support_url}")
    else:
        lines.append("Укажи номер заказа при обращении к администратору магазина.")
    rows = []
    if account and recent and (bot := current_bot or await session.get(Bot, bot_id)):
        pending = await resumable_telegram_payments(session, user=account, order_ids=[row[0] for row in recent if row[3] == "pending"])
        for order_id in pending:
            if url := telegram_order_resume_url(bot, order_id):
                rows.append([InlineKeyboardButton(text=f"Продолжить оплату №{order_id}", url=url)])
    await message.answer("\n".join(lines), parse_mode=None,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None)


async def delete_my_data(message: Message, current_bot: Bot | None = None):
    """Русский комментарий: функция `delete_my_data` в `app/bot/handlers/support.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    support_line = f"Поддержка: {current_bot.support_url}" if current_bot and current_bot.support_url else "Напиши в поддержку проекта."
    await message.answer(
        "Запрос на удаление данных принят как MVP-заглушка. "
        "Для безопасности я не удаляю профиль автоматически без дополнительного подтверждения. "
        f"{support_line}\n"
        f"Твой Telegram ID: {message.from_user.id if message.from_user else 'не определён'}."
    )


async def local_intent_fallback(message: Message, bot_id: int | None = None, session: AsyncSession | None = None):
    """Русский комментарий: отвечает на свободный текст через offline-first анализатор."""

    text = message.text or ""
    if text.strip().startswith("/"):
        await message.answer("Такой команды пока нет. /cancel вернёт в меню, /profile начнёт анкету, /my_reports покажет твои отчёты.")
        return
    if ORDER_LINK_QUESTION.match(" ".join(text[:1000].split())):
        if is_shared_chat(message):
            await message.answer("Открой личный чат с ботом и отправь /my_reports, чтобы перейти к своим заказам.")
        elif bot_id is not None and (url := miniapp_orders_url(bot_id)):
            await message.answer(
                "Выбери покупку в «Моих заказах». Для открытого счёта там есть кнопка продолжения оплаты. "
                "Если её нет, напиши /support и укажи номер заказа.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="Мои заказы", web_app=WebAppInfo(url=url)),
                ]]),
            )
        else:
            await message.answer("Открой /paysupport, чтобы проверить статус и продолжить открытую оплату.")
        return
    if session is not None and bot_id is not None and await answer_report_catalog_question(message, session=session, bot_id=bot_id):
        return
    if await answer_birth_input_help(message):
        return
    analyzer = await get_telegram_analyzer()
    result = await analyzer.analyze_text(
        text,
        context=AnalysisContext(bot_id=bot_id, conversation_stage="telegram_fallback"),
        allow_external_ai=False,
    )
    await message.answer(result.answer_text)


def build_router() -> Router:
    """Русский комментарий: функция `build_router` в `app/bot/handlers/support.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    router = Router(name="support")
    router.message.register(support, Command("support"))
    router.message.register(payment_support, Command("paysupport"))
    router.message.register(show_terms, Command("terms"))
    router.message.register(support, F.text == BTN_SUPPORT)
    router.message.register(delete_my_data, Command("delete_my_data"))
    router.message.register(local_intent_fallback, F.text)
    return router


router = build_router()
