"""Открывает бесплатные персональные пробы платных программ в личном чате."""

import asyncio
from datetime import datetime
from secrets import token_urlsafe
from typing import Literal, Self

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from fastapi.encoders import jsonable_encoder
from pydantic import AliasChoices, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import birth_profile_label, is_profile_reply, is_shared_chat, private_chat_telegram_id
from app.bot.keyboards.products import SavedFinanceCheckoutChoice, TrialCheckoutChoice
from app.config import settings
from app.models.birth_profile import BirthProfile
from app.models.product import Product
from app.models.saved_report_trial import SavedReportTrial
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.products import ProductRepository
from app.repositories.users import UserRepository
from app.services.payments.stars_checkout import telegram_checkout_options
from app.services.reports.catalog import PAIR_PRODUCT, REPORT_EDITIONS, birth_profile_error
from app.services.reports.child_observations import CHILD_PRODUCT
from app.services.reports.finance_focus import FINANCE_PRODUCT
from app.services.reports.finance_measurements import normalize_measurements
from app.services.reports.finance_trial import owned_saved_finance_trial, saved_finance_trials
from app.services.reports.practice_exercises import PracticeExercise, exercise_answers, split_exercise_note
from app.services.reports.practice_links import miniapp_report_trial_url, miniapp_saved_trials_url, miniapp_sky_url
from app.services.reports.samples import FINANCE_SAMPLE_CODES, PAIR_SAMPLE, date_only_sample_code, report_sample_file
from app.services.reports.saved_trials import (
    SavedTrialMeasurementsChanged, issue_trial_save_token, persist_trial_snapshot, saved_finance_measurement_sheet,
    update_saved_finance_measurements, verify_trial_save_token,
)
from app.services.reports.trial import TRIAL_STEPS, build_report_trial
from app.services.reports.trial_focus import TrialFocus, trial_focus_fields, trial_focus_label

PROFILES_PER_PAGE = 6
UNAVAILABLE = "Проба недоступна. Открой список заново через /try."


class TrialChoice(CallbackData, prefix="trial"):
    """Маршрут к списку или одной пробе. Каждый запрос заново проверяет владельца анкеты."""

    action: Literal["profiles", "partners", "read", "add"]
    product_id: int
    profile_id: int = 0
    partner_id: int = 0
    page: int = 0
    focus: TrialFocus | None = Field(default=None, validation_alias=AliasChoices("focus", "finance_focus"))

    @classmethod
    def unpack(cls, value: str) -> Self:
        """Принимает также ранее отправленные кнопки без задачи."""
        if value.count(cls.__separator__) == len(cls.model_fields) - 1:
            value += cls.__separator__
        return super().unpack(value)

    def button(self, text: str) -> InlineKeyboardButton:
        """Упаковывает выбранное действие для кнопки Telegram."""
        return InlineKeyboardButton(text=text, callback_data=self.pack())


class SaveFinanceTrialChoice(CallbackData, prefix="trial_fin_save"):
    """Связывает кнопку сохранения с открытой финансовой пробой."""
    nonce: str


class ReadFinanceTrialChoice(CallbackData, prefix="trial_fin_read"):
    """Открывает сохранённую пробу по идентификатору записи."""
    trial_id: int


class FinanceTrialMeasureChoice(CallbackData, prefix="trial_fin_measure"):
    """Начинает ввод замеров для выбранной финансовой пробы."""
    trial_id: int


class EditFinanceTrialMeasureChoice(CallbackData, prefix="trial_fin_edit"):
    """Передаёт действие и номер поля текущего черновика замеров."""
    nonce: str
    action: Literal["field", "review", "clear", "save"]
    index: int = 0


class FinanceTrialMeasurementStates(StatesGroup):
    """Хранит состояние пошагового редактирования замеров в Telegram."""
    editing = State()


def trial_menu_button() -> InlineKeyboardButton:
    """Открывает общий список проб из каталога или карточки."""
    return InlineKeyboardButton(text="✨ Попробовать на своей анкете", callback_data="report_trials")


async def _trial_catalog(session: AsyncSession, bot_id: int) -> list[Product]:
    """Оставляет программы, доступные в текущем каталоге этого бота."""
    products = await ProductRepository(session).list_for_bot(bot_id)
    return [product for product in products if product.code in TRIAL_STEPS]


async def get_trial_product(session: AsyncSession, bot_id: int, product_id: int) -> Product | None:
    """Проверяет, что программа активна в каталоге этого бота и допускает пробу."""
    if not settings.astro_ephemeris_enabled:
        return None
    return next((product for product in await _trial_catalog(session, bot_id) if product.id == product_id), None)


async def eligible_trial_profiles(
    session: AsyncSession, product: Product, bot_id: int, user_id: int,
) -> list[BirthProfile]:
    """Оставляет анкеты владельца, подходящие для выбранной программы."""
    profiles = await BirthProfileRepository(session).list_for_user(bot_id=bot_id, user_id=user_id)
    return [profile for profile in profiles if birth_profile_error(product.code, profile) is None]


async def send_trial_menu(message: Message, bot_id: int, session: AsyncSession, state: FSMContext) -> None:
    """Предлагает выбрать программу для одного упражнения на своей анкете."""
    if is_shared_chat(message):
        await message.answer("Открой личный чат с ботом и отправь /try.")
        return
    if await state.get_state() == FinanceTrialMeasurementStates.editing.state:
        await state.clear()
    products = await _trial_catalog(session, bot_id) if settings.astro_ephemeris_enabled else []
    if not products:
        await message.answer("Персональные пробы пока недоступны. Примеры отчётов есть в /samples.")
        return
    rows = [[TrialChoice(action="profiles", product_id=product.id).button(
        f"{REPORT_EDITIONS[product.code].icon} {product.title}",
    )] for product in products]
    if url := miniapp_saved_trials_url(bot_id):
        rows.append([InlineKeyboardButton(text="Мои пробы", web_app=WebAppInfo(url=url))])
    await message.answer(
        "Выбери программу и получи одно упражнение по своей анкете. Это бесплатно.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def open_trial_menu(callback: CallbackQuery, bot_id: int, session: AsyncSession, state: FSMContext) -> None:
    """Открывает список по кнопке без показа личных данных в группе."""
    await callback.answer()
    if isinstance(callback.message, Message):
        await send_trial_menu(callback.message, bot_id, session, state)


async def show_trial_profiles(
    message: Message, product: Product, profiles: list[BirthProfile], *, page: int, primary: BirthProfile | None = None,
    focus: str | None = None,
) -> None:
    """Показывает страницу подходящих анкет и защищает её от пересылки."""
    if not profiles:
        if primary:
            prompt = "Для совместной пробы нужна вторая анкета. Её можно добавить через /profile."
        else:
            prompt = REPORT_EDITIONS[product.code].birth_details + " Добавь подходящую анкету через /profile."
        await message.answer(prompt, protect_content=True)
        return
    last_page = (len(profiles) - 1) // PROFILES_PER_PAGE
    page = min(page, last_page)
    start = page * PROFILES_PER_PAGE
    rows = []
    for profile in profiles[start:start + PROFILES_PER_PAGE]:
        choice = TrialChoice(action="read", product_id=product.id, profile_id=profile.id, focus=focus)
        if primary:
            choice.profile_id, choice.partner_id = primary.id, profile.id
        rows.append([choice.button(birth_profile_label(profile, compact=True))])
    navigation = []
    for label, target in (("← Назад", page - 1), ("Ещё →", page + 1)):
        if 0 <= target <= last_page:
            navigation.append(TrialChoice(
                action="partners" if primary else "profiles", product_id=product.id,
                profile_id=primary.id if primary else 0, page=target, focus=focus,
            ).button(label))
    if navigation:
        rows.append(navigation)
    if focus:
        rows.append([TrialChoice(action="add", product_id=product.id, focus=focus).button("➕ Добавить анкету")])
    rows.append([trial_menu_button()])
    prompt = "Выбери вторую анкету." if primary else "Для кого подобрать упражнение?"
    await message.answer(
        f"{product.title} · бесплатная проба\n{_trial_focus_line(product.code, focus)}{prompt}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None, protect_content=True,
    )


def _trial_focus_line(product_code: str, focus: str | None) -> str:
    """Добавляет выбранную тему к заголовку соответствующей пробы."""
    if label := trial_focus_label(product_code, focus):
        caption = "Ситуация" if product_code == CHILD_PRODUCT else "Задача"
        return f"{caption} · {label}\n"
    return ""


async def start_trial_profile_collection(
    message: Message, state: FSMContext, product: Product, *, focus: str | None = None,
) -> None:
    """Открывает анкету и запоминает настройки бесплатной пробы."""
    from app.bot.handlers.profile import start_profile_collection

    await message.answer(
        f"{product.title} · бесплатная проба\n{_trial_focus_line(product.code, focus)}{REPORT_EDITIONS[product.code].birth_details}",
        parse_mode=None,
    )
    await start_profile_collection(message, state, trial_product_id=product.id, trial_focus=focus)


async def _send_trial(
    message: Message, product: Product, profile: BirthProfile, partner: BirthProfile | None, *, can_buy: bool,
    focus: str | None = None, state: FSMContext, user: User,
) -> None:
    """Считает одну практику и предлагает путь к примеру или к заказу."""
    options = trial_focus_fields(product.code, focus)
    try:
        trial = await asyncio.to_thread(build_report_trial, product.code, profile, partner=partner, **options)
    except ValueError as exc:
        await message.answer(str(exc), parse_mode=None, protect_content=True)
        return

    edition, step = REPORT_EDITIONS[product.code], trial.step
    names = profile.name + (f" и {partner.name}" if partner else "")
    lines = [f"{edition.icon} {product.title} · бесплатная проба", f"Анкета · {names}", *trial.context,
             "", step["title"]]
    if focus:
        lines.insert(2, _trial_focus_line(product.code, focus).rstrip())
    if basis := step.get("basis"):
        lines.append(basis)
    lines.extend((step["action"], f"Что записать · {step['result']}"))
    if worksheet := trial.worksheet:
        lines.extend(("", worksheet.title))
        lines.extend(f"{label} · {guidance}" for label, guidance in worksheet.fields)
    if practice := trial.month_practice:
        lines.extend(("", f"Задание личного месяца · {practice.title}", practice.action, *practice.questions))
    rows = []
    sky_url = None
    if calculation := trial.calculation:
        lines.append("\nКак получились расчёты")
        for index, (year, month) in enumerate(calculation.month_formulas):
            prefix = ("Первая анкета · ", "Вторая анкета · ")[index] if partner else ""
            lines.append(f"{prefix}Личный год {year}, личный месяц {month}.")
        if event := calculation.transit:
            moment = datetime.fromisoformat(event["local_time"])
            lines.append(f"{moment:%d.%m.%Y, %H:%M} ({event['offset']}) · {event['label']}")
            sky_url = miniapp_sky_url(profile.bot_id, moment=moment)
    lines.extend(("", f"В полном PDF · {', '.join(edition.sections)}."))
    partner_id = partner.id if partner else None
    if product.code == FINANCE_PRODUCT:
        token = issue_trial_save_token(
            user, product_id=product.id, title=product.title,
            selection={"birth_profile_id": profile.id, **options}, trial=jsonable_encoder(trial),
        )
        nonce = token_urlsafe(6)
        await state.update_data(finance_save_nonce=nonce, finance_save_token=token)
        rows.append([InlineKeyboardButton(text="Сохранить пробу", callback_data=SaveFinanceTrialChoice(nonce=nonce).pack())])
    if url := miniapp_report_trial_url(profile.bot_id, product.id, profile.id, partner_id, **options):
        rows.append([InlineKeyboardButton(text="Открыть пробу в Mini App", web_app=WebAppInfo(url=url))])
    if sky_url:
        rows.append([InlineKeyboardButton(text="Небо в этот момент", web_app=WebAppInfo(url=sky_url))])
    if can_buy:
        choice = TrialCheckoutChoice(
            product_id=product.id, profile_id=profile.id, partner_id=partner_id or 0, focus=focus,
        )
        rows.append([InlineKeyboardButton(text="К настройкам заказа", callback_data=choice.pack())])
    sample_code = PAIR_SAMPLE if partner else product.code
    if focus and product.code == FINANCE_PRODUCT:
        sample_code = FINANCE_SAMPLE_CODES[focus]
        if profile.birth_time is None:
            sample_code = date_only_sample_code(sample_code) or sample_code
    if report_sample_file(sample_code):
        rows.append([InlineKeyboardButton(text="Открыть пример PDF", callback_data=f"report_sample:{sample_code}")])
    if product.code == PAIR_PRODUCT and not partner:
        rows.append([TrialChoice(action="partners", product_id=product.id, profile_id=profile.id).button("Попробовать для двоих")])
    rows.append([trial_menu_button()])
    await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
                         parse_mode=None, protect_content=True)


async def send_trial_on_new_profile(
    message: Message, session: AsyncSession, product_id: int, profile: BirthProfile, *, focus: str | None = None,
    state: FSMContext, user: User,
) -> None:
    """Возобновляет ту же пробу после заполнения анкеты и сверяет доступность заново."""
    product = await get_trial_product(session, profile.bot_id, product_id)
    if product is None:
        await message.answer(UNAVAILABLE)
        return
    if issue := birth_profile_error(product.code, profile):
        await message.answer(
            f"{product.title} · бесплатная проба\n{issue}\n\n"
            "Можно добавить анкету через /profile и вернуться к выбору.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                TrialChoice(action="profiles", product_id=product.id, focus=focus)
                .button("Выбрать подходящую анкету")
            ]]), protect_content=True,
        )
        return
    checkout = await telegram_checkout_options(session, profile.bot_id, telegram_id=user.telegram_id)
    await _send_trial(message, product, profile, None, can_buy=checkout.can_buy(product), focus=focus,
                      state=state, user=user)


async def select_trial(
    callback: CallbackQuery, callback_data: TrialChoice, bot_id: int, session: AsyncSession, state: FSMContext,
) -> None:
    """Открывает пробу по анкете этого аккаунта без изменения её или создания заказа."""
    message, choice = callback.message, callback_data
    if not isinstance(message, Message) or is_shared_chat(message) or not settings.astro_ephemeris_enabled:
        await unavailable_trial(callback)
        return
    if any(not 0 <= value <= 2_147_483_647 for value in (choice.product_id, choice.profile_id, choice.partner_id, choice.page)):
        await unavailable_trial(callback)
        return
    product = await get_trial_product(session, bot_id, choice.product_id)
    if product is None or ((choice.partner_id or choice.action == "partners") and product.code != PAIR_PRODUCT):
        await unavailable_trial(callback)
        return
    focus = choice.focus
    if (focus and not trial_focus_label(product.code, focus)) or (choice.action == "add" and not focus):
        await unavailable_trial(callback)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id, callback.from_user.id)
    if choice.action in {"profiles", "add"} and focus:
        if user and user.is_anonymized:
            await unavailable_trial(callback)
            return
        profiles = await eligible_trial_profiles(session, product, bot_id, user.id) if user and choice.action == "profiles" else []
        await callback.answer()
        if profiles:
            await show_trial_profiles(message, product, profiles, page=choice.page, focus=focus)
        else:
            await start_trial_profile_collection(message, state, product, focus=focus)
        return
    if not user or user.is_anonymized:
        await callback.answer("Для пробы заполни анкету через /profile.", show_alert=True)
        return
    repository = BirthProfileRepository(session)
    if choice.action == "profiles":
        await callback.answer()
        profiles = await eligible_trial_profiles(session, product, bot_id, user.id)
        await show_trial_profiles(message, product, profiles, page=choice.page)
        return
    profile = await repository.get_for_user(bot_id=bot_id, user_id=user.id, profile_id=choice.profile_id)
    if profile is None or birth_profile_error(product.code, profile):
        await unavailable_trial(callback)
        return
    if choice.action == "partners":
        await callback.answer()
        profiles = await repository.list_for_user(bot_id=bot_id, user_id=user.id)
        others = [item for item in profiles if item.id != profile.id]
        await show_trial_profiles(message, product, others, page=choice.page, primary=profile)
        return
    try:
        partner = await repository.resolve_partner(profile, choice.partner_id or None)
    except ValueError:
        await unavailable_trial(callback)
        return
    await callback.answer()
    checkout = await telegram_checkout_options(session, bot_id, telegram_id=user.telegram_id)
    await _send_trial(message, product, profile, partner, can_buy=checkout.can_buy(product), focus=focus,
                      state=state, user=user)


async def unavailable_trial(callback: CallbackQuery) -> None:
    """Закрывает недействительную кнопку без раскрытия анкеты."""
    await callback.answer(UNAVAILABLE, show_alert=True)


async def _show_saved_finance_trial(message: Message, session: AsyncSession, record: SavedReportTrial,
                                    product: Product, bot_id: int) -> None:
    """Показывает исходное упражнение и переход к заказу или замерам."""
    trial = record.snapshot["trial"]
    step = trial["step"]
    lines = ["Финансы · Сохранённая проба", step["title"], step["action"], f"Что записать · {step['result']}"]
    rows = []
    if sheet := saved_finance_measurement_sheet(trial):
        _, values = exercise_answers(sheet, record.text)
        if any(values):
            lines.append("Замеры\n" + "\n".join(
                f"{label} · {value.replace('.', ',')}" for (label, _), value in zip(sheet.fields, values, strict=True)
                if value
            ))
        rows.append([InlineKeyboardButton(text="Изменить замеры" if any(values) else "Записать замеры",
                                          callback_data=FinanceTrialMeasureChoice(trial_id=record.id).pack())])
    checkout = await telegram_checkout_options(session, bot_id, telegram_id=private_chat_telegram_id(message))
    if checkout.can_buy(product):
        rows.append([InlineKeyboardButton(text="К настройкам заказа", callback_data=SavedFinanceCheckoutChoice(
            trial_id=record.id,
        ).pack())])
    if url := miniapp_saved_trials_url(bot_id, trial_id=record.id):
        rows.append([InlineKeyboardButton(text="Открыть запись и замеры", web_app=WebAppInfo(url=url))])
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None)


async def save_finance_trial(
    callback: CallbackQuery, callback_data: SaveFinanceTrialChoice, bot_id: int, session: AsyncSession, state: FSMContext,
) -> None:
    """Сохраняет ровно ту пробу, которую показал бот, без создания заказа."""
    message = callback.message
    draft = await state.get_data()
    if (not isinstance(message, Message) or is_shared_chat(message) or not settings.astro_ephemeris_enabled
            or callback_data.nonce != draft.get("finance_save_nonce") or not draft.get("finance_save_token")):
        await unavailable_trial(callback)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id, callback.from_user.id)
    if user is not None:
        user = await session.get(User, user.id, with_for_update=True, populate_existing=True)
    if not user or user.is_anonymized:
        await unavailable_trial(callback)
        return
    try:
        data = verify_trial_save_token(draft["finance_save_token"], user)
    except ValueError:
        await unavailable_trial(callback)
        return
    product = await get_trial_product(session, bot_id, data["product_id"])
    profile = await BirthProfileRepository(session).get_for_user(
        bot_id=bot_id, user_id=user.id, profile_id=data["snapshot"]["selection"]["birth_profile_id"],
    )
    if not product or product.code != FINANCE_PRODUCT or not profile:
        await unavailable_trial(callback)
        return
    record, created = await persist_trial_snapshot(session, user=user, data=data, product_id=product.id, note="")
    await session.commit()
    await callback.answer("Проба сохранена." if created else "Эта проба уже сохранена.")
    await _show_saved_finance_trial(message, session, record, product, bot_id)


async def read_saved_finance_trial(
    callback: CallbackQuery, callback_data: ReadFinanceTrialChoice, bot_id: int, session: AsyncSession, state: FSMContext,
) -> None:
    """Открывает сохранённую финансовую запись только в личном чате владельца."""
    message = callback.message
    if not isinstance(message, Message) or is_shared_chat(message) or not settings.astro_ephemeris_enabled:
        await unavailable_trial(callback)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id, callback.from_user.id)
    record = await owned_saved_finance_trial(session, user, callback_data.trial_id)
    if record is None:
        await unavailable_trial(callback)
        return
    product = await session.get(Product, record.product_id)
    if await state.get_state() == FinanceTrialMeasurementStates.editing.state:
        await state.clear()
    await callback.answer()
    await _show_saved_finance_trial(message, session, record, product, bot_id)


async def _show_finance_measurement_draft(
    message: Message, state: FSMContext, sheet: PracticeExercise, data: dict, *,
    saved: list[str] | None = None,
) -> None:
    """Показывает вопрос или предпросмотр с теми же полями, что и в отчёте."""
    nonce = token_urlsafe(6)
    await state.update_data(measure_nonce=nonce)
    answers, index = data["measure_answers"], data["measure_index"]
    if index is None:
        lines = ["Проверь замеры перед сохранением."]
        rows = []
        for field, ((label, _), value) in enumerate(zip(sheet.fields, answers, strict=True)):
            lines.append(f"{label} · {value.replace('.', ',') if value else 'пока пусто'}")
            if saved is not None and saved[field] != value:
                lines.append(f"Сохранено сейчас · {saved[field].replace('.', ',') or 'пусто'}")
            rows.append([InlineKeyboardButton(text=f"Изменить · {label}", callback_data=EditFinanceTrialMeasureChoice(
                nonce=nonce, action="field", index=field,
            ).pack())])
        if answers != data["measure_before"]:
            rows.append([InlineKeyboardButton(
                text="Сохранить мои изменения" if saved is not None else "Сохранить замеры",
                callback_data=EditFinanceTrialMeasureChoice(nonce=nonce, action="save").pack(),
            )])
    else:
        label, hint = sheet.fields[index]
        lines = [f"Замер {index + 1} из {len(answers)} · {label}", hint]
        if answers[index]:
            lines.append(f"В черновике · {answers[index].replace('.', ',')}")
        rows = [[
            InlineKeyboardButton(text="Очистить поле" if answers[index] else "Пропустить",
                                 callback_data=EditFinanceTrialMeasureChoice(nonce=nonce, action="clear").pack()),
            InlineKeyboardButton(text="К черновику",
                                 callback_data=EditFinanceTrialMeasureChoice(nonce=nonce, action="review").pack()),
        ]]
    rows.append([InlineKeyboardButton(text="Вернуться к пробе", callback_data=ReadFinanceTrialChoice(
        trial_id=data["measure_trial_id"],
    ).pack())])
    await message.answer("\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def open_finance_measurements(
    callback: CallbackQuery, callback_data: FinanceTrialMeasureChoice, bot_id: int,
    session: AsyncSession, state: FSMContext,
) -> None:
    """Открывает черновик по сохранённой схеме замеров."""
    message = callback.message
    if not isinstance(message, Message) or is_shared_chat(message) or not settings.astro_ephemeris_enabled:
        await unavailable_trial(callback)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id, callback.from_user.id)
    record = await owned_saved_finance_trial(session, user, callback_data.trial_id)
    if not record or (sheet := saved_finance_measurement_sheet(record.snapshot["trial"])) is None:
        await unavailable_trial(callback)
        return
    try:
        _, answers = split_exercise_note(sheet, record.text)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    empty = not any(answers)
    data = {
        "measure_trial_id": record.id, "measure_before": answers, "measure_answers": answers,
        "measure_revision": record.revision, "measure_base_revision": record.revision,
        "measure_index": 0 if empty else None, "measure_advance": empty,
    }
    await state.set_state(FinanceTrialMeasurementStates.editing)
    await state.set_data(data)
    await callback.answer()
    await _show_finance_measurement_draft(message, state, sheet, data)


async def _enter_finance_measurement(
    message: Message, state: FSMContext, sheet: PracticeExercise, data: dict, value: str,
) -> None:
    """Проверяет отдельное число, оставляя проверку связи показателей до сохранения."""
    index = data["measure_index"]
    answers = list(data["measure_answers"])
    candidate = [""] * len(answers)
    candidate[index] = "" if value.strip() in {"-", "—", "−"} else value
    try:
        answers[index] = normalize_measurements(sheet.measurement_focus, candidate)[index]
    except ValueError as exc:
        await message.answer(str(exc), protect_content=True)
        return
    next_index = index + 1 if data["measure_advance"] and index + 1 < len(answers) else None
    data = await state.update_data(measure_answers=answers, measure_index=next_index,
                                   measure_revision=data["measure_base_revision"])
    await _show_finance_measurement_draft(message, state, sheet, data)


async def answer_finance_measurement(message: Message, bot_id: int, session: AsyncSession, state: FSMContext) -> None:
    """Принимает число только во время открытого вопроса владельца."""
    if is_shared_chat(message) or not message.from_user or not settings.astro_ephemeris_enabled:
        return
    data = await state.get_data()
    user = await UserRepository(session).get_by_telegram_id(bot_id, message.from_user.id)
    record = await owned_saved_finance_trial(session, user, data["measure_trial_id"])
    if not record or (sheet := saved_finance_measurement_sheet(record.snapshot["trial"])) is None:
        await state.clear()
        await message.answer(UNAVAILABLE, protect_content=True)
        return
    if data["measure_index"] is None:
        await message.answer("Выбери поле для изменения или сохрани замеры.", protect_content=True)
        return
    await _enter_finance_measurement(message, state, sheet, data, message.text or "")


async def edit_finance_measurements(
    callback: CallbackQuery, callback_data: EditFinanceTrialMeasureChoice, bot_id: int,
    session: AsyncSession, state: FSMContext,
) -> None:
    """Обновляет черновик или изменённые поля записи под блокировкой владельца."""
    message = callback.message
    data = await state.get_data()
    if (not isinstance(message, Message) or is_shared_chat(message) or not settings.astro_ephemeris_enabled
            or await state.get_state() != FinanceTrialMeasurementStates.editing.state
            or callback_data.nonce != data.get("measure_nonce")):
        await callback.answer("Эта кнопка относится к старому черновику. Открой пробу через /my_trials.", show_alert=True)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id, callback.from_user.id)
    action = callback_data.action
    if action == "save" and user is not None:
        user = await session.get(User, user.id, with_for_update=True, populate_existing=True)
    record = await owned_saved_finance_trial(session, user, data["measure_trial_id"])
    if not record or (sheet := saved_finance_measurement_sheet(record.snapshot["trial"])) is None:
        await state.clear()
        await unavailable_trial(callback)
        return
    if action == "clear" and data["measure_index"] is not None:
        await callback.answer()
        await _enter_finance_measurement(message, state, sheet, data, "")
        return
    if action == "field" and 0 <= callback_data.index < len(sheet.fields):
        data = await state.update_data(measure_index=callback_data.index, measure_advance=False,
                                       measure_revision=data["measure_base_revision"])
        await callback.answer()
        await _show_finance_measurement_draft(message, state, sheet, data)
        return
    if action == "review":
        data = await state.update_data(measure_index=None, measure_revision=data["measure_base_revision"])
        await callback.answer()
        await _show_finance_measurement_draft(message, state, sheet, data)
        return
    if action != "save" or data["measure_index"] is not None:
        await unavailable_trial(callback)
        return
    try:
        update_saved_finance_measurements(record, sheet, before=data["measure_before"], answers=data["measure_answers"],
                                          revision=data["measure_revision"])
    except SavedTrialMeasurementsChanged as exc:
        before, answers = list(data["measure_before"]), list(data["measure_answers"])
        for index, value in enumerate(exc.current):
            if before[index] == answers[index]:
                before[index] = answers[index] = value
        data = await state.update_data(measure_revision=record.revision, measure_before=before, measure_answers=answers)
        await callback.answer(str(exc), show_alert=True)
        await _show_finance_measurement_draft(message, state, sheet, data, saved=exc.current)
        return
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await session.commit()
    await state.clear()
    await callback.answer("Замеры сохранены.")
    product = await session.get(Product, record.product_id)
    await _show_saved_finance_trial(message, session, record, product, bot_id)


async def send_saved_trials(message: Message, bot_id: int, session: AsyncSession, state: FSMContext) -> None:
    """Показывает личный журнал и недавние финансовые пробы."""
    if is_shared_chat(message):
        await message.answer("Открой личный чат с ботом и отправь /my_trials.")
        return
    if await state.get_state() == FinanceTrialMeasurementStates.editing.state:
        await state.clear()
    rows = []
    if url := miniapp_saved_trials_url(bot_id):
        rows.append([InlineKeyboardButton(text="Открыть мои пробы", web_app=WebAppInfo(url=url))])
    user = await UserRepository(session).get_by_telegram_id(bot_id, message.from_user.id) if message.from_user else None
    if user and not user.is_anonymized and settings.astro_ephemeris_enabled:
        records = await session.scalars(saved_finance_trials(user).order_by(SavedReportTrial.id.desc()).limit(6))
        for record in records:
            label = record.snapshot["trial"]["step"]["title"]
            rows.append([InlineKeyboardButton(text=f"Финансы · {label}", callback_data=ReadFinanceTrialChoice(
                trial_id=record.id,
            ).pack())])
    await message.answer(
        "Здесь твои сохранённые упражнения и наблюдения." if rows else "Сохранённые пробы появятся после /try.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None, protect_content=True,
    )


def build_router() -> Router:
    """Регистрирует команду проб и кнопки выбора анкет."""
    router = Router(name="report_trials")
    router.message.register(send_trial_menu, Command("try"))
    router.message.register(send_saved_trials, Command("my_trials"))
    router.message.register(answer_finance_measurement, FinanceTrialMeasurementStates.editing, is_profile_reply)
    router.callback_query.register(open_trial_menu, F.data == "report_trials")
    router.callback_query.register(select_trial, TrialChoice.filter())
    router.callback_query.register(save_finance_trial, SaveFinanceTrialChoice.filter())
    router.callback_query.register(read_saved_finance_trial, ReadFinanceTrialChoice.filter())
    router.callback_query.register(open_finance_measurements, FinanceTrialMeasureChoice.filter())
    router.callback_query.register(edit_finance_measurements, EditFinanceTrialMeasureChoice.filter())
    router.callback_query.register(unavailable_trial, F.data.startswith("trial:"))
    return router
