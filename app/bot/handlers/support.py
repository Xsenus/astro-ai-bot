"""Русский комментарий: модуль `app/bot/handlers/support.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import re

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.customer_help import customer_help, public_catalog_answer
from app.bot.handlers.common import is_shared_chat
from app.bot.handlers.profile import answer_birth_input_help
from app.bot.handlers.reports import answer_report_catalog_question
from app.bot.keyboards.main import BTN_SUPPORT, app_button
from app.bot.keyboards.products import price_text
from app.models.admin_log import AdminLog
from app.models.bot import Bot
from app.models.user import User
from app.models.order import Order
from app.models.payment import Payment
from app.localization import translate
from app.repositories.users import UserRepository
from app.services.admin.logger import log_admin_action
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


def _help_links(bot: Bot | None) -> list[list[InlineKeyboardButton]]:
    """Показывает только настроенные публичные HTTPS-адреса продавца."""
    links = (("Написать в поддержку", "support_url"), ("Условия покупки", "terms_url"),
             ("Как используются данные", "privacy_url"))
    return [[InlineKeyboardButton(text=label, url=url)] for label, key in links
            if (url := purchase_terms_url(getattr(bot, key, None)))]


async def support(message: Message, current_bot: Bot | None = None):
    """Предлагает быстрые действия и контакты именно этого магазина."""
    lines = [
        "Чем помочь?",
        "✏️ /profile — новая анкета",
        "📖 /samples — бесплатные примеры",
        "📄 /my_reports — мои PDF",
        "⭐ /paysupport — оплата и возврат",
        "🌐 /language — язык",
        "🔒 /delete_my_data — удаление данных",
    ]
    if url := purchase_terms_url(getattr(current_bot, "support_url", None)):
        lines.append(f"\n{translate('Связаться с нами')} — {url}")
    lines.append("Если деньги списались, не плати повторно. Для проверки хватит номера заказа. "
                 "Не присылай данные карты, пароли и коды из SMS.")
    rows = [] if is_shared_chat(message) else [[InlineKeyboardButton(text="Мои PDF", callback_data="welcome:reports"),
                                               InlineKeyboardButton(text="Примеры", callback_data="report_samples")]]
    if rows and getattr(current_bot, "id", None) and (button := app_button(current_bot.id)):
        rows.insert(0, [button])
    rows.extend(_help_links(current_bot))
    await message.answer("\n".join(lines), parse_mode=None,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None)


async def show_terms(message: Message, current_bot: Bot | None = None) -> None:
    """Показывает условия, контакты и политику до оформления заказа."""
    links = _help_links(current_bot)
    text = ("Перед оплатой ознакомься с условиями покупки."
            if purchase_terms_url(getattr(current_bot, "terms_url", None))
            else "Условия покупки пока не опубликованы.")
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=links) if links else None)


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
    lines.append("Если деньги списались, не плати повторно. Готовые PDF — в /my_reports.")
    if url := purchase_terms_url(getattr(current_bot, "support_url", None)):
        lines.append(f"Для проверки или возврата укажи номер заказа. {translate('Поддержка')} — {url}")
    else:
        lines.append("Помощь с заказами — /support.")
    rows = []
    if account and recent and (bot := current_bot or await session.get(Bot, bot_id)):
        pending = await resumable_telegram_payments(session, user=account, order_ids=[row[0] for row in recent if row[3] == "pending"])
        for order_id in pending:
            if url := telegram_order_resume_url(bot, order_id):
                rows.append([InlineKeyboardButton(text=f"{translate('Продолжить оплату')} №{order_id}", url=url)])
    await message.answer("\n".join(lines), parse_mode=None,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None)


async def delete_my_data(message: Message, current_bot: Bot | None = None, session: AsyncSession | None = None):
    """До подтверждения не регистрирует обращение и не меняет профиль."""
    if is_shared_chat(message) or message.from_user is None:
        await message.answer("Открой личный чат с ботом и отправь /delete_my_data.")
        return
    text = ("Запрос на удаление данных\n\nПосле обработки запроса станут недоступны анкеты и отчёты. "
            "Сохрани нужные PDF заранее. Для отправки запроса нажми кнопку ниже.")
    rows = _help_links(current_bot)
    if session is not None and current_bot:
        account = await UserRepository(session).get_by_telegram_id(current_bot.id, message.from_user.id)
        if account is None:
            await message.answer("В этом боте у тебя пока нет профиля.")
            return
        rows.insert(0, [InlineKeyboardButton(text="Отправить запрос на удаление", callback_data=f"erase_request:{account.id}")])
    else:
        text = f"Запрос на удаление данных можно передать через поддержку. Твой Telegram ID: {message.from_user.id}."
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None)


async def confirm_erasure(callback: CallbackQuery, session: AsyncSession, bot_id: int) -> None:
    """Регистрирует один запрос владельца анкеты для ручной проверки в админке."""
    if not callback.message or getattr(callback.message.chat, "type", None) != "private":
        await callback.answer("Открой личный чат с ботом.", show_alert=True)
        return
    user = await session.scalar(select(User).where(
        User.bot_id == bot_id, User.telegram_id == callback.from_user.id,
    ).with_for_update())
    if not user or callback.data != f"erase_request:{user.id}":
        await callback.answer("Анкета не найдена. Открой /delete_my_data заново.", show_alert=True)
        return
    entry = await session.scalar(select(AdminLog).where(
        AdminLog.bot_id == bot_id, AdminLog.entity_type == "user", AdminLog.entity_id == str(user.id),
        AdminLog.action == "request_erasure",
    ))
    if entry is None:
        entry = await log_admin_action(session, bot_id=bot_id, admin_username=None, action="request_erasure",
                                       entity_type="user", entity_id=user.id)
    number = entry.id
    await session.commit()
    await callback.answer(f"Запрос №{number} зарегистрирован. Данные удалят после проверки.", show_alert=True)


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
    if reply := customer_help(text):
        await message.answer(reply, parse_mode=None)
        return
    if re.match(r"^\s*\d{1,4}[./-]\d{1,2}[./-]\d{2,4}\b", text):
        await message.answer("Для ввода даты открой /profile и сначала укажи имя или псевдоним.")
        return
    analyzer = await get_telegram_analyzer()
    result = await analyzer.analyze_text(
        text,
        context=AnalysisContext(bot_id=bot_id, conversation_stage="telegram_fallback"),
        allow_external_ai=False,
    )
    await message.answer(public_catalog_answer(result.response_key, result.answer_text), parse_mode=None)


def build_router() -> Router:
    """Русский комментарий: функция `build_router` в `app/bot/handlers/support.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    router = Router(name="support")
    router.message.register(support, Command("support", "help"))
    router.message.register(payment_support, Command("paysupport"))
    router.message.register(show_terms, Command("terms"))
    router.message.register(support, F.text == BTN_SUPPORT)
    router.message.register(delete_my_data, Command("delete_my_data"))
    router.callback_query.register(confirm_erasure, F.data.startswith("erase_request:"))
    router.message.register(local_intent_fallback, F.text)
    return router


router = build_router()
