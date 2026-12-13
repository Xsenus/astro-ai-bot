"""Русский комментарий: модуль `app/bot/handlers/payments.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import asyncio
import logging
import re
from decimal import Decimal
from secrets import token_urlsafe

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, PreCheckoutQuery
from aiogram.types import User as TelegramUser
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import birth_profile_label, ensure_telegram_user, is_profile_reply, is_shared_chat
from app.bot.handlers.profile import start_profile_collection
from app.bot.handlers.report_trials import TrialChoice
from app.bot.keyboards.products import (
    SavedFinanceCheckoutChoice, TrialCheckoutChoice, chat_payment_url, open_order_keyboard, payment_keyboard, price_text,
)
from app.config import settings
from app.localization import NOTICE, language, translate
from app.models.birth_profile import BirthProfile
from app.models.product import Product
from app.models.saved_report_trial import SavedReportTrial
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.payments import PaymentRepository
from app.repositories.reports import ReportRepository
from app.repositories.users import UserRepository
from app.services.astro.locations import PlaceSelectionError
from app.services.astro.solar_options import (
    SOLAR_PRODUCTS, SolarSelection, compare_solar_locations, solar_year_limits, validate_solar_year,
)
from app.services.bot_flow import BotFlowService
from app.services.payments.base import PaymentWebhookEvent
from app.services.payments.processing import PaymentProcessingError, PaymentProcessingService
from app.services.payments.stars_checkout import (
    STARS, TELEGRAM_PURCHASE_UNAVAILABLE, prepare_stars_invoice, resumable_telegram_payments, saved_stars_invoice,
    stars_charge_id, telegram_checkout_options, validate_stars_receipt,
)
from app.services.payments.stars_refunds import record_stars_refund_notice
from app.services.reports.catalog import PAIR_PRODUCT, birth_profile_error, checkout_report_contents
from app.services.reports.child_observations import CHILD_FOCUS_LABELS, CHILD_PRODUCT
from app.services.reports.finance_focus import FINANCE_FOCUS_LABELS, FINANCE_PRODUCT
from app.services.reports.finance_trial import CONTINUE_FINANCE_TRIAL, owned_saved_finance_trial, saved_finance_exercise
from app.services.reports.order_history import QUEUED_REPORT, REPORT_NEEDS_HELP, RETRYABLE_REPORT
from app.services.reports.practice_links import ORDER_START_PREFIX
from app.services.reports.themes import COVER_THEMES, validate_cover_theme
from app.services.reports.trial import TRIAL_STEPS
from app.services.reports.trial_focus import trial_focus_label
from app.services.telegram_delivery import TelegramDeliveryService

logger = logging.getLogger(__name__)
PROFILES_PER_PAGE = 6
FOCUS_CHECKOUT = {
    FINANCE_PRODUCT: ("finance_focus", FINANCE_FOCUS_LABELS, "Стандартный план",
                      "Выбери задачу для четырёх недель практики или оставь стандартный план."),
    CHILD_PRODUCT: ("child_focus", CHILD_FOCUS_LABELS, "Подобрать по возрасту",
                    "Выбери знакомую ситуацию для четырёх недель наблюдений."),
}


class ProfileCheckoutStates(StatesGroup):
    """Хранит выбор анкеты для текущего заказа."""

    choosing = State()


class SolarCheckoutStates(StatesGroup):
    """Собирает год и город перед выставлением счёта за соляр."""

    year = State()
    city = State()
    preview = State()


class PurchaseTermsStates(StatesGroup):
    """Ожидает согласия покупателя с условиями перед выставлением счёта Stars."""

    confirming = State()


class ReportFocusCheckoutStates(StatesGroup):
    """Ожидает выбор задачи или ситуации перед выставлением счёта."""

    choosing = State()


async def create_payment(callback: CallbackQuery, bot_id: int, session: AsyncSession, state: FSMContext | None = None):
    """Русский комментарий: функция `create_payment` в `app/bot/handlers/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if is_shared_chat(callback.message):
        await callback.answer("Выбери отчёт в личном чате с ботом.", show_alert=True)
        return
    await callback.answer()
    try:
        value, _, theme = (callback.data or "").partition(":")[2].partition(":")
        product_id = int(value)
        cover_theme = theme or None
        validate_cover_theme(cover_theme)
    except ValueError:
        await callback.message.answer("Не получилось выбрать продукт. Попробуй открыть меню отчётов ещё раз.")
        return

    product = await session.get(Product, product_id)
    if product is None or not product.is_active or product.code == "free_mini_report":
        await callback.message.answer("Этот продукт сейчас недоступен. Выбери другой вариант в меню отчётов.")
        return
    if product.bot_id is not None and product.bot_id != bot_id:
        await callback.message.answer("Этот продукт относится к другому боту и недоступен здесь.")
        return
    if state is not None and await state.get_state() == PurchaseTermsStates.confirming.state:
        await state.clear()

    checkout = await telegram_checkout_options(session, bot_id, telegram_id=callback.from_user.id)
    if not checkout.can_buy(product):
        await callback.message.answer(TELEGRAM_PURCHASE_UNAVAILABLE)
        return
    user = await ensure_telegram_user(session, bot_id, callback.from_user)
    profiles = await BirthProfileRepository(session).list_for_user(bot_id=bot_id, user_id=user.id)
    if not profiles:
        await callback.message.answer("Сначала нужно заполнить данные рождения через кнопку «✨ Получить мини-отчёт».")
        return
    if checkout.terms_url:
        if state is not None:
            await _show_purchase_terms(callback.message, state, product.id, cover_theme, checkout.terms_url)
            return
        await callback.message.answer("Для оплаты нужны актуальные условия покупки. Открой отчёт снова через /reports.")
        return
    await _choose_checkout_profile(callback.message, state, session, user, product, profiles, cover_theme)


async def _show_purchase_terms(
    message: Message, state: FSMContext, product_id: int, cover_theme: str | None, url: str,
    *, trial_choice: TrialCheckoutChoice | None = None, source_trial_id: int | None = None,
) -> None:
    """Открывает условия и выдаёт одноразовую кнопку согласия в контексте заказа."""
    token = token_urlsafe(6)
    await state.set_data({
        "terms_token": token, "terms_url": url, "product_id": product_id, "cover_theme": cover_theme,
        "trial_choice": trial_choice.model_dump() if trial_choice else None,
        "source_trial_id": source_trial_id,
    })
    await state.set_state(PurchaseTermsStates.confirming)
    confirmation = "Прочитай условия покупки и подтверди согласие, чтобы продолжить оформление."
    if language.get() != "ru":
        confirmation = translate(NOTICE) + "\n\n" + translate(confirmation)
    await message.answer(
        confirmation,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Условия покупки", url=url)],
            [InlineKeyboardButton(text="Принимаю условия", callback_data=f"purchase_terms:{token}")],
        ]),
    )


async def confirm_purchase_terms(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot_id: int):
    """Проверяет редакцию условий и продолжает оформление для того же покупателя."""
    data = await state.get_data()
    if is_shared_chat(callback.message) or not data.get("terms_token") or callback.data != f"purchase_terms:{data['terms_token']}":
        await expired_purchase_terms(callback)
        return
    product = await session.get(Product, data["product_id"])
    checkout = await telegram_checkout_options(session, bot_id, telegram_id=callback.from_user.id)
    terms = checkout.terms_url
    if not product or product.bot_id not in (None, bot_id) or not checkout.can_buy(product) or not terms:
        await state.clear()
        await expired_purchase_terms(callback)
        return
    trial_choice = TrialCheckoutChoice.model_validate(data["trial_choice"]) if data.get("trial_choice") else None
    source_trial_id = data.get("source_trial_id")
    await callback.answer()
    if terms != data["terms_url"]:
        await _show_purchase_terms(callback.message, state, product.id, data.get("cover_theme"), terms,
                                   trial_choice=trial_choice, source_trial_id=source_trial_id)
        return
    if trial_choice:
        user = await UserRepository(session).get_by_telegram_id(bot_id, callback.from_user.id)
        trial_profiles = await _trial_checkout_profiles(session, user, product, trial_choice)
        source = await owned_saved_finance_trial(session, user, source_trial_id) if source_trial_id else None
        if source_trial_id and source is None:
            await state.clear()
            await callback.message.answer("Сохранённая проба недоступна. Открой «Мои пробы» через /my_trials.")
            return
        if not trial_profiles:
            await state.clear()
            await callback.message.answer("Анкеты пробы недоступны. Открой список заново через /try.")
            return
        await _show_trial_profile_confirmation(
            callback.message, state, product, *trial_profiles,
            terms_accepted_url=terms, focus=trial_choice.focus, source_trial=source,
        )
        return
    user = await ensure_telegram_user(session, bot_id, callback.from_user)
    profiles = await BirthProfileRepository(session).list_for_user(bot_id=bot_id, user_id=user.id)
    await state.clear()
    await _choose_checkout_profile(
        callback.message, state, session, user, product, profiles, data.get("cover_theme"), terms,
    )


async def expired_purchase_terms(callback: CallbackQuery) -> None:
    """Закрывает устаревшее подтверждение условий без создания заказа."""
    await callback.answer("Подтверждение устарело. Открой отчёт заново через /reports.", show_alert=True)


async def _trial_checkout_profiles(
    session: AsyncSession, user: User | None, product: Product, choice: TrialCheckoutChoice,
) -> tuple[BirthProfile, BirthProfile | None] | None:
    """Проверяет обе анкеты пробы в границах текущего аккаунта."""
    if (not settings.astro_ephemeris_enabled or not user or user.is_anonymized or product.code not in TRIAL_STEPS
            or (choice.focus and not trial_focus_label(product.code, choice.focus))
            or choice.product_id != product.id or (choice.partner_id and product.code != PAIR_PRODUCT)):
        return None
    repository = BirthProfileRepository(session)
    profile = await repository.get_for_user(bot_id=user.bot_id, user_id=user.id, profile_id=choice.profile_id)
    if profile is None or birth_profile_error(product.code, profile):
        return None
    try:
        return profile, await repository.resolve_partner(profile, choice.partner_id or None)
    except ValueError:
        return None


async def _show_trial_profile_confirmation(
    message: Message, state: FSMContext, product: Product, profile: BirthProfile, partner: BirthProfile | None,
    *, terms_accepted_url: str | None = None, focus: str | None = None, source_trial: SavedReportTrial | None = None,
) -> None:
    """Предлагает явно продолжить с анкетами пробы до создания заказа."""
    token = token_urlsafe(6)
    await state.set_data({
        "profile_product_id": product.id, "profile_token": token, "terms_accepted_url": terms_accepted_url,
        "trial_profile_id": profile.id, "trial_partner_id": partner.id if partner else 0,
        "trial_focus": focus, "source_trial_id": source_trial.id if source_trial else None,
    })
    await state.set_state(ProfileCheckoutStates.choosing)
    details = [product.title, f"Анкета · {birth_profile_label(profile)}"]
    if partner:
        details.append(f"Вторая анкета · {birth_profile_label(partner)}")
    if source_trial:
        details.append(f"Упражнение из пробы · {source_trial.snapshot['trial']['step']['title']}")
    if label := trial_focus_label(product.code, focus):
        caption = "Ситуация" if product.code == CHILD_PRODUCT else "Задача"
        details.append(f"{caption} из пробы · {label}")
        alternative = TrialChoice(action="profiles", product_id=product.id, focus=focus)
        alternative_profile = alternative.button("Выбрать другую анкету")
    else:
        alternative_profile = InlineKeyboardButton(
            text="Выбрать другие анкеты" if partner else "Выбрать другую анкету", callback_data=f"product:{product.id}",
        )
    rows = [
        [InlineKeyboardButton(text="Продолжить", callback_data=f"report_profile:{token}:trial:{profile.id}")],
        [alternative_profile],
    ]
    await message.answer("\n".join(details), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
                         parse_mode=None, protect_content=True)


async def create_trial_payment(
    callback: CallbackQuery, callback_data: TrialCheckoutChoice, bot_id: int, session: AsyncSession, state: FSMContext,
    *, source_trial: SavedReportTrial | None = None,
) -> None:
    """Возвращает из пробы к выбору оплаты с сохранением обеих анкет."""
    message, choice = callback.message, callback_data
    if (not isinstance(message, Message) or is_shared_chat(message)
            or not (0 < choice.product_id <= 2_147_483_647 and 0 < choice.profile_id <= 2_147_483_647
                    and 0 <= choice.partner_id <= 2_147_483_647)):
        await expired_report_profile(callback)
        return
    product = await session.get(Product, choice.product_id)
    if not product or not product.is_active or product.bot_id not in (bot_id, None):
        await expired_report_profile(callback)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id, callback.from_user.id)
    profiles = await _trial_checkout_profiles(session, user, product, choice)
    if not profiles:
        await expired_report_profile(callback)
        return
    await callback.answer()
    checkout = await telegram_checkout_options(session, bot_id, telegram_id=callback.from_user.id)
    if not checkout.can_buy(product):
        await message.answer(TELEGRAM_PURCHASE_UNAVAILABLE)
        return
    if checkout.terms_url:
        await _show_purchase_terms(message, state, product.id, None, checkout.terms_url, trial_choice=choice,
                                   source_trial_id=source_trial.id if source_trial else None)
        return
    await _show_trial_profile_confirmation(message, state, product, *profiles, focus=choice.focus, source_trial=source_trial)


async def create_saved_finance_payment(
    callback: CallbackQuery, callback_data: SavedFinanceCheckoutChoice, bot_id: int, session: AsyncSession,
    state: FSMContext,
) -> None:
    """Передаёт сохранённую пробу в обычное оформление после проверки владельца."""
    if not isinstance(callback.message, Message) or is_shared_chat(callback.message):
        await expired_report_profile(callback)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id, callback.from_user.id)
    source = await owned_saved_finance_trial(session, user, callback_data.trial_id)
    if source is None:
        await callback.answer("Сохранённая проба недоступна. Открой «Мои пробы» через /my_trials.", show_alert=True)
        return
    choice = TrialCheckoutChoice(
        product_id=source.product_id, profile_id=source.profile_id,
        focus=source.snapshot["selection"].get("finance_focus"),
    )
    await create_trial_payment(callback, choice, bot_id, session, state, source_trial=source)


async def _choose_checkout_profile(
    message: Message, state: FSMContext | None, session: AsyncSession, user: User,
    product: Product, profiles: list[BirthProfile], cover_theme: str | None, terms_accepted_url: str | None = None,
) -> None:
    """Передаёт выбранный отчёт и согласие в подбор анкеты."""
    if not profiles:
        await message.answer("Сначала заполни анкету через /profile.")
        return
    if len(profiles) > 1 and state is not None:
        await state.set_data({
            "profile_product_id": product.id, "profile_token": token_urlsafe(6), "cover_theme": cover_theme,
            "terms_accepted_url": terms_accepted_url,
        })
        await _show_profile_choices(message, state, product, profiles, page=0)
        return
    if len(profiles) > 1:
        await message.answer("Выбери, для кого отчёт, через /reports.")
        return
    await _start_report_checkout(
        message, state, session, user, product, profiles[0], cover_theme, terms_accepted_url=terms_accepted_url,
    )


async def _show_profile_choices(
    message: Message, state: FSMContext, product: Product, profiles: list[BirthProfile], *, page: int,
) -> None:
    """Выводит постраничный список подходящих для отчёта анкет."""
    data = await state.get_data()
    token = data["profile_token"]
    first_profile_id = data.get("partner_main_id")
    eligible = [
        profile for profile in profiles if profile.id != first_profile_id and birth_profile_error(product.code, profile) is None
    ]
    last_page = max(0, (len(eligible) - 1) // PROFILES_PER_PAGE)
    page = max(0, min(page, last_page))
    offset = page * PROFILES_PER_PAGE
    current = eligible[offset:offset + PROFILES_PER_PAGE]
    await state.update_data(profile_choices=[profile.id for profile in current])
    await state.set_state(ProfileCheckoutStates.choosing)
    rows = [[InlineKeyboardButton(
        text=birth_profile_label(profile, compact=True), callback_data=f"report_profile:{token}:use:{profile.id}",
    )] for profile in current]
    navigation = []
    if page > 0:
        navigation.append(InlineKeyboardButton(text="← Назад", callback_data=f"report_profile:{token}:page:{page - 1}"))
    if page < last_page:
        navigation.append(InlineKeyboardButton(text="Ещё →", callback_data=f"report_profile:{token}:page:{page + 1}"))
    if navigation:
        rows.append(navigation)
    rows.append([InlineKeyboardButton(text="➕ Добавить анкету", callback_data=f"report_profile:{token}:new:0")])
    prompt = "Для кого подготовить отчёт?"
    if first_profile_id is not None:
        rows.append([InlineKeyboardButton(text="Личный разбор без сравнения", callback_data=f"report_profile:{token}:solo:0")])
        prompt = "Выбери вторую анкету для сравнения карт."
    elif not eligible and profiles:
        prompt = birth_profile_error(product.code, profiles[0]) or prompt
    await message.answer(
        f"{product.title}\n{prompt}", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None,
    )


async def select_report_profile(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot_id: int):
    """Проверяет выбор анкеты для открытого заказа и начинает его оформление."""
    _, _, body = (callback.data or "").partition(":")
    parts = body.split(":")
    data = await state.get_data()
    if (is_shared_chat(callback.message) or len(parts) != 3 or parts[0] != data.get("profile_token")
            or not parts[2].isascii() or not parts[2].isdecimal()):
        await expired_report_profile(callback)
        return
    _, action, raw_value = parts
    value = int(raw_value)
    if action == "new":
        await callback.answer()
        await start_profile_collection(callback.message, state, adding_profile=True)
        return
    product = await session.get(Product, data["profile_product_id"])
    if not product or not product.is_active or product.bot_id not in (bot_id, None):
        await state.clear()
        await callback.answer("Отчёт больше недоступен.", show_alert=True)
        return
    user = await ensure_telegram_user(session, bot_id, callback.from_user)
    profiles = BirthProfileRepository(session)
    if action == "trial":
        if value != data.get("trial_profile_id"):
            await expired_report_profile(callback)
            return
        choice = TrialCheckoutChoice(
            product_id=product.id, profile_id=value, partner_id=data["trial_partner_id"],
            focus=data.get("trial_focus") or data.get("trial_finance_focus"),
        )
        trial_profiles = await _trial_checkout_profiles(session, user, product, choice)
        if not trial_profiles:
            await state.clear()
            await expired_report_profile(callback)
            return
        await callback.answer()
        source_id = data.get("source_trial_id")
        source = await owned_saved_finance_trial(session, user, source_id) if source_id else None
        if source_id and source is None:
            await state.clear()
            await callback.message.answer("Сохранённая проба недоступна. Открой «Мои пробы» через /my_trials.")
            return
        await _start_report_checkout(
            callback.message, state, session, user, product, trial_profiles[0], offer_partner=False,
            partner_profile_id=choice.partner_id or None, terms_accepted_url=data.get("terms_accepted_url"),
            focus=choice.focus, source_trial=source,
        )
        return
    if action == "page":
        await callback.answer()
        await _show_profile_choices(
            callback.message, state, product, await profiles.list_for_user(bot_id=bot_id, user_id=user.id), page=value,
        )
        return
    first_profile_id = data.get("partner_main_id")
    if first_profile_id is not None and (action == "solo" or (action == "use" and value in data.get("profile_choices", []))):
        profile = await profiles.get_for_user(bot_id=bot_id, user_id=user.id, profile_id=first_profile_id)
        if profile is None:
            await state.clear()
            await expired_report_profile(callback)
            return
        await callback.answer()
        await _start_report_checkout(
            callback.message, state, session, user, product, profile, data.get("cover_theme"),
            partner_profile_id=value if action == "use" else None, offer_partner=False,
            terms_accepted_url=data.get("terms_accepted_url"),
        )
        return
    if action != "use" or value not in data.get("profile_choices", []):
        await expired_report_profile(callback)
        return
    profile = await profiles.get_for_user(bot_id=bot_id, user_id=user.id, profile_id=value)
    if profile is None:
        await expired_report_profile(callback)
        return
    await callback.answer()
    await _start_report_checkout(
        callback.message, state, session, user, product, profile, data.get("cover_theme"),
        terms_accepted_url=data.get("terms_accepted_url"),
    )


async def expired_report_profile(callback: CallbackQuery):
    """Закрывает старую кнопку выбора анкеты без создания заказа."""
    await callback.answer("Этот выбор уже закрыт. Открой отчёт через /reports.", show_alert=True)


async def _start_report_checkout(
    message: Message, state: FSMContext | None, session: AsyncSession,
    user: User, product: Product, profile: BirthProfile, cover_theme: str | None = None,
    *, partner_profile_id: int | None = None, offer_partner: bool = True,
    terms_accepted_url: str | None = None, focus: str | None = None,
    source_trial: SavedReportTrial | None = None,
) -> None:
    """Привязывает анкету к настройкам соляра или сразу открывает счёт."""
    if error := birth_profile_error(product.code, profile):
        if state is not None:
            await state.set_data({
                "profile_product_id": product.id, "profile_token": token_urlsafe(6), "cover_theme": cover_theme,
                "terms_accepted_url": terms_accepted_url,
            })
            await _show_profile_choices(message, state, product, [profile], page=0)
        else:
            await message.answer(error)
        return
    if state is not None and product.code in FOCUS_CHECKOUT:
        field, labels, standard, prompt = FOCUS_CHECKOUT[product.code]
        choices = {**labels, "standard": standard}
        if focus in labels:
            selected = choices.pop(focus)
            choices = {focus: f"Продолжить · {selected}", **choices}
            caption = "Ситуация" if product.code == CHILD_PRODUCT else "Задача"
            prompt = f"{caption} из пробы · {selected}\nМожно продолжить с ней или выбрать другую."
        continue_trial = bool(source_trial and saved_finance_exercise(source_trial))
        if continue_trial:
            title = source_trial.snapshot["trial"]["step"]["title"]
            choices = {CONTINUE_FINANCE_TRIAL: "Продолжить сохранённое упражнение", **choices}
            prompt = f"Исходное упражнение · {title}\nМожно продолжить его или выбрать другую задачу."
        token = token_urlsafe(6)
        await state.set_data({
            "focus_token": token, "focus_product_id": product.id, "focus_product_code": product.code,
            "focus_profile_id": profile.id,
            "cover_theme": cover_theme, "terms_accepted_url": terms_accepted_url,
            "source_trial_id": source_trial.id if source_trial else None, "continue_trial": continue_trial,
        })
        await state.set_state(ReportFocusCheckoutStates.choosing)
        await message.answer(
            f"{product.title}\nАнкета · {birth_profile_label(profile)}\n\n{prompt}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=label, callback_data=f"{field}:{token}:{key}")]
                for key, label in choices.items()
            ]), parse_mode=None,
        )
        return
    if state is not None and settings.astro_ephemeris_enabled and product.code in SOLAR_PRODUCTS:
        minimum, maximum = solar_year_limits(profile)
        await state.set_data({
            "solar_profile_id": profile.id, "solar_product_id": product.id, "cover_theme": cover_theme,
            "terms_accepted_url": terms_accepted_url,
        })
        await state.set_state(SolarCheckoutStates.year)
        await message.answer(
            f"☀️ {product.title}\nАнкета · {birth_profile_label(profile)}\n"
            f"Выбери ближайший цикл или введи год с {minimum} по {maximum}.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Ближайший цикл", callback_data="solar_year:next"),
            ]]), parse_mode=None,
        )
        return
    if state is not None and offer_partner and settings.astro_ephemeris_enabled and product.code == PAIR_PRODUCT:
        profiles = await BirthProfileRepository(session).list_for_user(bot_id=user.bot_id, user_id=user.id)
        if len(profiles) > 1:
            await state.set_data({
                "profile_product_id": product.id, "profile_token": token_urlsafe(6),
                "partner_main_id": profile.id, "cover_theme": cover_theme,
                "terms_accepted_url": terms_accepted_url,
            })
            await _show_profile_choices(message, state, product, profiles, page=0)
            return
    if state is not None:
        data = await state.get_data()
        if "solar_product_id" in data or "profile_product_id" in data:
            await state.clear()
    try:
        await _publish_checkout(
            message, session, user, product, profile, cover_theme=cover_theme, partner_profile_id=partner_profile_id,
            terms_accepted_url=terms_accepted_url,
        )
    except ValueError as exc:
        await message.answer(str(exc))


async def expired_report_focus(callback: CallbackQuery) -> None:
    """Закрывает устаревший или неподходящий выбор задачи отчёта."""
    await callback.answer("Этот выбор уже закрыт. Открой нужный отчёт через /reports.", show_alert=True)


async def select_report_focus(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot_id: int) -> None:
    """Фиксирует выбор упражнения и открывает счёт по сохранённой анкете."""
    if is_shared_chat(callback.message):
        await expired_report_focus(callback)
        return
    field, _, body = (callback.data or "").partition(":")
    token, _, key = body.partition(":")
    data = await state.get_data()
    product_code = data.get("focus_product_code")
    options = FOCUS_CHECKOUT.get(product_code)
    continuing = key == CONTINUE_FINANCE_TRIAL and data.get("continue_trial")
    if options is None or field != options[0] or token != data.get("focus_token") or (
        key != "standard" and key not in options[1] and not continuing
    ):
        await expired_report_focus(callback)
        return
    product = await session.get(Product, data["focus_product_id"])
    user = await ensure_telegram_user(session, bot_id, callback.from_user)
    profile = await BirthProfileRepository(session).get_for_user(
        bot_id=bot_id, user_id=user.id, profile_id=data["focus_profile_id"],
    )
    await state.clear()
    if not product or product.code != product_code or not product.is_active or product.bot_id not in (bot_id, None) or not profile:
        await expired_report_focus(callback)
        return
    await callback.answer()
    try:
        await _publish_checkout(
            callback.message, session, user, product, profile, cover_theme=data.get("cover_theme"),
            terms_accepted_url=data.get("terms_accepted_url"), source_trial_id=data.get("source_trial_id"),
            finance_trial_id=data.get("source_trial_id") if continuing else None,
            **({field: key} if key in options[1] else {}),
        )
    except ValueError as exc:
        await callback.message.answer(str(exc))


async def _publish_checkout(
    message: Message, session: AsyncSession, user: User, product: Product, profile: BirthProfile,
    selection: SolarSelection | None = None,
    *, cover_theme: str | None = None, partner_profile_id: int | None = None, terms_accepted_url: str | None = None,
    finance_focus: str | None = None,
    child_focus: str | None = None,
    finance_trial_id: int | None = None, source_trial_id: int | None = None,
):
    """Создаёт и показывает счёт с зафиксированной анкетой и настройками."""
    cover_summary = f"Оформление PDF · {COVER_THEMES[cover_theme]}\n" if cover_theme else ""
    finance_summary = f"Задача · {FINANCE_FOCUS_LABELS[finance_focus]}\n" if finance_focus else ""
    child_summary = f"Ситуация · {CHILD_FOCUS_LABELS[child_focus]}\n" if child_focus else ""
    partner = None
    partner_summary = ""
    if partner_profile_id is not None:
        partner = await BirthProfileRepository(session).resolve_partner(profile, partner_profile_id)
        partner_summary = f"Вторая анкета · {birth_profile_label(partner)}\n"
    contents = checkout_report_contents(product.code, profile, partner)
    contents_summary = f"В PDF · {contents}\n" if contents else ""
    checkout = await telegram_checkout_options(session, user.bot_id, telegram_id=user.telegram_id)
    if not checkout.can_buy(product):
        raise ValueError(TELEGRAM_PURCHASE_UNAVAILABLE)
    if product.code in checkout.stars:
        order, payment = await prepare_stars_invoice(
            session, user=user, product=product, birth_profile_id=profile.id, solar_selection=selection,
            cover_theme=cover_theme,
            finance_focus=finance_focus,
            finance_trial_id=finance_trial_id, source_trial_id=source_trial_id,
            child_focus=child_focus,
            partner_profile_id=partner_profile_id,
            terms_accepted_url=terms_accepted_url,
        )
        await session.commit()
        summary = f"Анкета · {birth_profile_label(profile)}"
        if options := order.solar_options:
            summary += f"\nЦикл {options['year']} · {options['city']}"
        if exercise := order.finance_trial:
            finance_summary = f"Упражнение из пробы · {exercise['step']['title']}\n"
        await message.answer(f"{finance_summary}{child_summary}{cover_summary}{partner_summary}{contents_summary}{summary}", parse_mode=None)
        try:
            await message.answer_invoice(**payment.raw_payload["invoice"], start_parameter=f"{ORDER_START_PREFIX}{payment.order_id}")
        except TelegramAPIError:
            await message.answer("Telegram не открыл счёт. Выбери отчёт ещё раз.")
        return

    if terms_accepted_url is not None:
        raise ValueError("Оплата Stars пока недоступна. Попробуй позже.")
    result = await BotFlowService(session).create_order_and_payment(
        bot_id=user.bot_id, user=user, product_id=product.id, birth_profile_id=profile.id, solar_selection=selection,
        cover_theme=cover_theme,
        finance_focus=finance_focus,
        finance_trial_id=finance_trial_id, source_trial_id=source_trial_id,
        child_focus=child_focus,
        partner_profile_id=partner_profile_id,
    )
    order, payment = result.order, result.payment
    if exercise := order.finance_trial:
        finance_summary = f"Упражнение из пробы · {exercise['step']['title']}\n"
    checkout_url = chat_payment_url(payment)
    if checkout_url:
        instructions = f"Ссылка на оплату: {checkout_url}"
    elif payment.provider == "mock":
        instructions = "Подтверди тестовую оплату кнопкой ниже."
    else:
        instructions = "Ссылка на оплату пока недоступна."
    options = order.solar_options
    solar_summary = f"Соляр {options['year']} · {options['city']}\n" if options else ""
    await message.answer(
        f"Заказ #{order.id} создан.\n"
        f"Продукт: {product.title}\n"
        f"Анкета · {birth_profile_label(profile)}\n"
        f"{partner_summary}"
        f"{solar_summary}"
        f"{cover_summary}"
        f"{finance_summary}"
        f"{child_summary}"
        f"{contents_summary}"
        f"Цена: {price_text(order.amount, order.currency)}\n\n"
        f"{instructions}",
        reply_markup=payment_keyboard(payment), parse_mode=None,
    )


async def _request_solar_city(message: Message, state: FSMContext, year: int | None) -> None:
    """Просит указать место, в котором пользователь планирует встретить соляр."""
    await state.update_data(solar_year=year, solar_place_ids=[], solar_city_query=None, solar_preview_token=None)
    await state.set_state(SolarCheckoutStates.city)
    await message.answer(
        "Укажи город, в котором планируешь встретить соляр. Можно оставить город рождения.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Город рождения", callback_data="solar_city:birth"),
        ]]),
    )


async def solar_year_entry(message: Message, state: FSMContext, session: AsyncSession):
    """Принимает введённый вручную год цикла."""
    value = (message.text or "").strip()
    if len(value) != 4 or not value.isascii() or not value.isdecimal():
        await message.answer("Введи год четырьмя цифрами или нажми «Ближайший цикл».")
        return
    profile_id = (await state.get_data()).get("solar_profile_id")
    profile = await BirthProfileRepository(session).get(profile_id) if profile_id is not None else None
    if profile is None:
        await state.clear()
        await message.answer("Анкета недоступна. Выбери отчёт заново через /reports.")
        return
    try:
        year = validate_solar_year(profile, int(value))
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await _request_solar_city(message, state, year)


async def solar_year_default(callback: CallbackQuery, state: FSMContext):
    """Переходит к выбору города для ближайшего цикла."""
    await callback.answer()
    await _request_solar_city(callback.message, state, None)


async def _finish_solar_checkout(
    message: Message, state: FSMContext, session: AsyncSession, bot_id: int, sender: TelegramUser,
    city: str | None, geonames_id: int | None = None, *, confirmed: bool = False,
):
    """Разрешает одноимённые города и передаёт проверенный выбор в кассу."""
    data = await state.get_data()
    product_id, profile_id = data.get("solar_product_id"), data.get("solar_profile_id")
    product = await session.get(Product, product_id) if product_id is not None else None
    if (not product or not product.is_active or product.bot_id not in (None, bot_id)
        or product.code not in SOLAR_PRODUCTS or profile_id is None or not settings.astro_ephemeris_enabled):
        await state.clear()
        await message.answer("Отчёт недоступен. Выбери его заново через /reports.")
        return
    user = await ensure_telegram_user(session, bot_id, sender)
    profile = await BirthProfileRepository(session).get_for_user(bot_id=bot_id, user_id=user.id, profile_id=profile_id)
    if profile is None:
        await state.clear()
        await message.answer("Анкета недоступна. Выбери отчёт заново через /reports.")
        return
    try:
        selection = SolarSelection(data.get("solar_year"), city, geonames_id)
        if not confirmed:
            preview = await asyncio.to_thread(compare_solar_locations, profile, selection)
            token = token_urlsafe(6)
            await state.update_data(solar_year=preview["year"], solar_preview_city=city,
                                    solar_preview_geonames_id=geonames_id, solar_preview_token=token)
            await state.set_state(SolarCheckoutStates.preview)
            lines = [f"Соляр {preview['year']}", f"Момент возвращения · {preview['utc']}"]
            for place in preview["places"]:
                lines.extend(("", f"{place['heading']} · {place['city']}", f"Местное время · {place['local_time']}"))
                if place["sun_house"]:
                    lines.extend((f"Асцендент · {place['ascendant']} · Солнце в {place['sun_house']}-м доме",
                                  f"Тема для наблюдения · {place['focus']}"))
            if len(preview["places"]) > 1:
                lines.extend(("", "Момент один. Местное время и горизонт рассчитываются для каждого города."))
            await message.answer("\n".join(lines), parse_mode=None, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Открыть счёт", callback_data=f"solar_preview:pay:{token}"),
                InlineKeyboardButton(text="Другой город", callback_data=f"solar_preview:city:{token}"),
            ]]))
            return
        await _publish_checkout(
            message, session, user, product, profile, selection, cover_theme=data.get("cover_theme"),
            terms_accepted_url=data.get("terms_accepted_url"),
        )
    except PlaceSelectionError as exc:
        await state.set_state(SolarCheckoutStates.city)
        await state.update_data(solar_city_query=city, solar_place_ids=[place.geonames_id for place in exc.choices])
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=place.telegram_label, callback_data=f"solar_city:{place.geonames_id}")]
            for place in exc.choices
        ]) if exc.choices else None
        await message.answer(str(exc), reply_markup=markup)
        return
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await state.clear()


async def expired_solar_preview(callback: CallbackQuery) -> None:
    """Подсказывает, как открыть действующий выбор города."""
    await callback.answer("Этот расчёт уже закрыт. Открой соляр через /reports.", show_alert=True)


async def solar_preview_choice(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot_id: int):
    """Открывает счёт для просмотренного города или возвращает к выбору города."""
    _, _, body = (callback.data or "").partition(":")
    action, _, token = body.partition(":")
    data = await state.get_data()
    if is_shared_chat(callback.message) or not token or token != data.get("solar_preview_token") or action not in {"pay", "city"}:
        await expired_solar_preview(callback)
        return
    await callback.answer()
    if action == "city":
        await _request_solar_city(callback.message, state, data["solar_year"])
        return
    await _finish_solar_checkout(
        callback.message, state, session, bot_id, callback.from_user,
        data.get("solar_preview_city"), data.get("solar_preview_geonames_id"), confirmed=True,
    )


async def solar_city_entry(message: Message, state: FSMContext, session: AsyncSession, bot_id: int):
    """Принимает текстовое название города соляра."""
    city = (message.text or "").strip()
    if not 2 <= len(city) <= 255:
        await message.answer("Напиши название города, например «Москва» или «Париж, Франция».")
        return
    await _finish_solar_checkout(message, state, session, bot_id, message.from_user, city)


async def solar_city_choice(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot_id: int):
    """Принимает город рождения или один из последних предложенных вариантов."""
    _, _, value = (callback.data or "").partition(":")
    if value == "birth":
        await callback.answer()
        await _finish_solar_checkout(callback.message, state, session, bot_id, callback.from_user, None)
        return
    data = await state.get_data()
    if not value.isascii() or not value.isdecimal() or int(value) not in data.get("solar_place_ids", []):
        await callback.answer("Выбор устарел. Напиши город заново.", show_alert=True)
        return
    await callback.answer()
    await _finish_solar_checkout(
        callback.message, state, session, bot_id, callback.from_user, data["solar_city_query"], int(value),
    )


async def send_linked_order_payment(message: Message, session: AsyncSession, bot_id: int, locator: str) -> None:
    """Открывает в личном чате сохранённый счёт без нового заказа или платежа."""
    if is_shared_chat(message) or not message.from_user:
        await message.answer("Открой счёт в личном чате с ботом.")
        return
    match = re.fullmatch(fr"{ORDER_START_PREFIX}([1-9][0-9]{{0,9}})", locator)
    order_id = int(match[1]) if match else 0
    account = await UserRepository(session).get_by_telegram_id(bot_id, message.from_user.id) if 0 < order_id <= 2_147_483_647 else None
    pending = await resumable_telegram_payments(session, user=account, order_ids=[order_id]) if account else {}
    if order_id not in pending:
        await message.answer("Этот счёт сейчас недоступен. Проверь покупку через /paysupport.")
        return
    order, payment = pending[order_id]
    if payment.provider == "mock":
        await message.answer(
            f"Заказ №{order.id} · {price_text(order.amount, order.currency)}\nТестовая оплата без списания.",
            reply_markup=payment_keyboard(payment), parse_mode=None,
        )
        return
    invoice = saved_stars_invoice(order, payment)
    if invoice is None:
        await message.answer("Этот счёт сейчас недоступен. Проверь покупку через /paysupport.")
        return
    try:
        await message.answer_invoice(**invoice, start_parameter=locator)
    except TelegramAPIError:
        await message.answer("Telegram пока не открыл счёт. Попробуй открыть тот же заказ позже.")


async def mock_payment_paid(callback: CallbackQuery, bot_id: int, session: AsyncSession):
    """Русский комментарий: функция `mock_payment_paid` в `app/bot/handlers/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await callback.answer()
    if is_shared_chat(callback.message):
        await callback.message.answer("Подтверди тестовую оплату в личном чате с ботом.")
        return
    try:
        payment_id = int((callback.data or "").split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.message.answer("Не получилось определить тестовый платёж.")
        return

    payment = await PaymentRepository(session).get(payment_id)
    user = await ensure_telegram_user(session, bot_id, callback.from_user)
    order = await OrderRepository(session).get(payment.order_id) if payment else None
    if (
        payment is None
        or payment.provider != "mock"
        or payment.bot_id != bot_id
        or order is None
        or order.bot_id != bot_id
        or order.user_id != user.id
        or user.is_anonymized
        or order.web_payment_method is not None
        or order.web_request_key is not None
    ):
        await callback.message.answer("Тестовый платёж не найден для твоего профиля.")
        return

    if payment.status != "succeeded":
        pending = (await resumable_telegram_payments(session, user=user, order_ids=[order.id])).get(order.id)
        if pending is None or pending[1].id != payment.id:
            await callback.message.answer("Этот тестовый счёт закрыт или касса сейчас недоступна. Проверь /paysupport.")
            return
        await callback.message.answer("Оплата получена. Я уже готовлю твой полный отчёт.")
    try:
        result = await PaymentProcessingService(session).succeed_mock_payment(
            payment_id=payment_id,
            send_to_telegram=False,
            defer_delivery=True,
        )
    except PaymentProcessingError:
        await callback.message.answer(
            "Не получилось завершить действие автоматически. Заказ сохранён, можно попробовать повторить или обратиться в поддержку."
        )
        return

    logger.info("Telegram mock payment %s, report %s, already_succeeded=%s", payment_id, result.report.id, result.already_succeeded)
    delivery = TelegramDeliveryService(session, bot_client=getattr(callback, "bot", None))
    delivery_result = await delivery.complete_paid_report(
        result.report, first_confirmation=not result.already_succeeded,
    )
    order_button = open_order_keyboard(bot_id, order.id)
    if result.report.status != "ready":
        await callback.message.answer(
            "Оплата подтверждена. PDF пока не удалось подготовить. "
            f"Проверь заказ №{payment.order_id} в разделе «Мои заказы».", reply_markup=order_button,
        )
        return
    if result.already_succeeded and delivery_result is None:
        await callback.message.answer("Этот платёж уже подтверждён. PDF доступен в разделе «Мои отчёты».",
                                      reply_markup=order_button)
        return
    if delivery_result and delivery_result.ok:
        await callback.message.answer("Готово! Твой PDF уже в чате.")
    elif delivery_result is None:
        await callback.message.answer("Готово! PDF можно открыть в разделе «Мои отчёты».", reply_markup=order_button)
    elif delivery_result.waiting_for_delivery:
        await callback.message.answer(
            "PDF готов. Бот повторит отправку автоматически. Файл также доступен в разделе «Мои отчёты».",
            reply_markup=order_button,
        )
    else:
        await callback.message.answer(
            "PDF готов и доступен в разделе «Мои отчёты». Доставка в чат пока не подтверждена.",
            reply_markup=order_button,
        )


async def stars_pre_checkout(query: PreCheckoutQuery, bot_id: int, session: AsyncSession):
    """Подтверждает сумму и владельца до списания звёзд."""
    try:
        await validate_stars_receipt(
            session, bot_id=bot_id, telegram_id=query.from_user.id,
            invoice_payload=query.invoice_payload, amount=query.total_amount, currency=query.currency,
            pre_checkout_id=query.id,
        )
        await session.commit()
    except ValueError as exc:
        await query.answer(ok=False, error_message=str(exc))
        return
    await query.answer(ok=True)


async def stars_success(message: Message, bot_id: int, session: AsyncSession):
    """Обрабатывает квитанцию от Telegram и выдаёт PDF при первом подтверждении."""
    receipt = message.successful_payment
    if not receipt or not message.from_user or not receipt.telegram_payment_charge_id:
        return
    delivery = TelegramDeliveryService(session, bot_client=getattr(message, "bot", None))
    try:
        order, payment = await validate_stars_receipt(
            session, bot_id=bot_id, telegram_id=message.from_user.id,
            invoice_payload=receipt.invoice_payload, amount=receipt.total_amount, currency=receipt.currency,
        )
        if payment.status == "succeeded":
            if stars_charge_id(payment) != receipt.telegram_payment_charge_id:
                logger.error("Unexpected second Stars charge for order %s", order.id)
                return
            report = await ReportRepository(session).get_by_order(order.id, bot_id=bot_id)
            if report and report.status not in {"pending", QUEUED_REPORT, "pdf_failed"}:
                await delivery.deliver_pending_pdf(report.id)
                return
            # Квитанция может возобновить очередь до старта или повторить рендер проверенного текста.
        elif payment.status != "pending":
            return
        payment.raw_payload = {**(payment.raw_payload or {}), "stars_charge_id": receipt.telegram_payment_charge_id}
        event = PaymentWebhookEvent(
            provider=STARS, provider_payment_id=receipt.invoice_payload, status="succeeded",
            raw_payload={"telegram_payment_charge_id": receipt.telegram_payment_charge_id},
            bot_id=bot_id, order_id=order.id, user_id=order.user_id,
            amount=Decimal(receipt.total_amount), currency=receipt.currency,
            event_id=receipt.telegram_payment_charge_id, signature_verified=True,
        )
        result = await PaymentProcessingService(session).process_event(event, send_to_telegram=False, defer_delivery=True)
    except (ValueError, PaymentProcessingError):
        await session.rollback()
        logger.warning("Rejected Stars receipt for bot %s", bot_id)
        return
    if result.report:
        delivery_result = await delivery.complete_paid_report(
            result.report, first_confirmation=not result.duplicate,
        )
        if result.duplicate or is_shared_chat(message):
            return
        order_button = open_order_keyboard(bot_id, order.id)
        if result.report.status in {RETRYABLE_REPORT, REPORT_NEEDS_HELP, "pdf_failed"}:
            await message.answer(
                "Оплата подтверждена. Подготовка отчёта прервалась. "
                "В «Моих отчётах» открой «Мои заказы», чтобы продолжить подготовку.", reply_markup=order_button,
            )
        elif result.report.status == "ready" and (delivery_result is None or not delivery_result.ok):
            await message.answer("PDF готов. Его можно скачать в разделе «Мои отчёты».", reply_markup=order_button)


async def stars_refunded(message: Message, bot_id: int, session: AsyncSession) -> None:
    """Сверяет уведомление о возврате в уже связанном личном чате."""
    receipt = message.refunded_payment
    if not receipt or message.chat.type != "private":
        return
    try:
        await record_stars_refund_notice(
            session, bot_id=bot_id, telegram_id=message.chat.id, invoice_payload=receipt.invoice_payload,
            amount=receipt.total_amount, currency=receipt.currency, charge=receipt.telegram_payment_charge_id,
        )
        await session.commit()
    except (ValueError, PaymentProcessingError):
        await session.rollback()
        logger.warning("Rejected Stars refund notice for bot %s", bot_id)


def build_router() -> Router:
    """Русский комментарий: функция `build_router` в `app/bot/handlers/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    router = Router(name="payments")
    router.callback_query.register(create_payment, F.data.startswith("product:"))
    router.callback_query.register(create_trial_payment, TrialCheckoutChoice.filter())
    router.callback_query.register(create_saved_finance_payment, SavedFinanceCheckoutChoice.filter())
    router.callback_query.register(expired_report_profile, F.data.startswith("trial_order:"))
    router.callback_query.register(confirm_purchase_terms, PurchaseTermsStates.confirming, F.data.startswith("purchase_terms:"))
    router.callback_query.register(expired_purchase_terms, F.data.startswith("purchase_terms:"))
    router.callback_query.register(
        select_report_profile, ProfileCheckoutStates.choosing, F.data.startswith("report_profile:"),
    )
    router.callback_query.register(expired_report_profile, F.data.startswith("report_profile:"))
    focus_callback = F.data.startswith(("finance_focus:", "child_focus:"))
    router.callback_query.register(select_report_focus, ReportFocusCheckoutStates.choosing, focus_callback)
    router.callback_query.register(expired_report_focus, focus_callback)
    router.message.register(solar_year_entry, SolarCheckoutStates.year, is_profile_reply)
    router.callback_query.register(solar_year_default, SolarCheckoutStates.year, F.data == "solar_year:next")
    router.message.register(solar_city_entry, SolarCheckoutStates.city, is_profile_reply)
    router.callback_query.register(solar_city_choice, SolarCheckoutStates.city, F.data.startswith("solar_city:"))
    router.callback_query.register(solar_preview_choice, SolarCheckoutStates.preview, F.data.startswith("solar_preview:"))
    router.callback_query.register(expired_solar_preview, F.data.startswith("solar_preview:"))
    router.callback_query.register(mock_payment_paid, F.data.startswith("mock_paid:"))
    router.pre_checkout_query.register(stars_pre_checkout)
    router.message.register(stars_success, F.successful_payment)
    router.message.register(stars_refunded, F.refunded_payment)
    return router


router = build_router()
