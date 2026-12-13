"""Язык Telegram выбирается в личном чате, отдельно для каждого бота."""

from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.main import main_menu_keyboard
from app.localization import LANGUAGES, NOTICE, language, locale, translate
from app.repositories.users import UserRepository


def language_button() -> InlineKeyboardButton:
    """Добавляет всегда узнаваемую кнопку выбора языка."""
    return InlineKeyboardButton(
        text="🌐 " + LANGUAGES[language.get()] + " · Language", callback_data="locale:menu"
    )


def picker() -> InlineKeyboardMarkup:
    """Помечает текущий язык и оставляет названия языков на родном языке."""
    buttons = [
        InlineKeyboardButton(
            text=("✓ " if key == language.get() else "") + title, callback_data="locale:" + key
        )
        for key, title in LANGUAGES.items()
    ]
    buttons.append(InlineKeyboardButton(text="🌐 Auto", callback_data="locale:auto"))
    return InlineKeyboardMarkup(
        inline_keyboard=[buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    )


async def choose_language(message: Message) -> None:
    """Не прерывает незавершённую анкету при открытии меню."""
    if message.chat.type == "private":
        await message.answer("🌐 " + translate("Выбери язык"), reply_markup=picker())


async def set_language(
    callback: CallbackQuery, session: AsyncSession, bot_id: int, current_bot=None
) -> None:
    """Сохраняет только язык отправителя кнопки в личном чате."""
    from app.bot.handlers.common import ensure_telegram_user

    message = callback.message
    code = (callback.data or "").removeprefix("locale:")
    if (
        not message
        or message.chat.type != "private"
        or message.chat.id != callback.from_user.id
        or code not in (*LANGUAGES, "auto", "menu")
    ):
        await callback.answer()
        return
    await callback.answer()
    if code == "menu":
        await choose_language(message)
        return
    user = await ensure_telegram_user(session, bot_id, callback.from_user)
    user.interface_language = None if code == "auto" else code
    await session.flush()
    selected = user.interface_language or locale(
        callback.from_user.language_code, getattr(current_bot, "default_language", "ru")
    )
    language.set(selected)
    body = (
        "✓ "
        + LANGUAGES[selected]
        + "\n"
        + translate("Продолжи анкету или открой меню командой /start.")
    )
    if selected != "ru":
        body += "\n\n" + translate(NOTICE)
    await message.answer(body, reply_markup=main_menu_keyboard(), parse_mode=None)


@lru_cache(maxsize=1)
def menu_actions() -> dict[str, str]:
    """Старые клавиатуры остаются рабочими после смены языка."""
    from app.bot.keyboards import main

    return {
        translate(value, code): value
        for key, value in vars(main).items()
        if key.startswith("BTN_") and isinstance(value, str)
        for code in LANGUAGES
    }


async def localize_update(handler, event, data):
    """Устанавливает язык лишь на время одного обновления, включая вложенные ответы."""
    sender = data.get("event_from_user")
    default = locale(getattr(data.get("current_bot"), "default_language", None))
    code = locale(getattr(sender, "language_code", None), default)
    if sender and data.get("session") is not None:
        user = await UserRepository(data["session"]).get_by_telegram_id(
            bot_id=data["bot_id"], telegram_id=sender.id
        )
        if user and user.interface_language:
            code = locale(user.interface_language, code)
    token = language.set(code)
    try:
        message = getattr(event, "message", None)
        if (
            message
            and message.text
            and message.text.startswith(("✨", "🪐", "📄", "🌙", "🧭", "🗓", "💬"))
        ):
            action = menu_actions().get(message.text)
            if action and action != message.text:
                event = event.model_copy(
                    update={"message": message.model_copy(update={"text": action})}
                )
        return await handler(event, data)
    finally:
        language.reset(token)


def translated_button(button, code: str):
    """Обновляет текст, сохраняя служебные данные и передавая язык в Mini App."""
    text = button.text
    changes = {"text": translate(text, code)}
    if len(changes["text"]) > 64:
        changes["text"] = text
    if app := getattr(button, "web_app", None):
        parts = urlsplit(app.url)
        if parts.path.startswith("/miniapp/"):
            pairs = [
                (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "lang"
            ]
            query = urlencode([*pairs, ("lang", code)])
            changes["web_app"] = app.model_copy(
                update={"url": urlunsplit(parts._replace(query=query))}
            )
    return button.model_copy(update=changes)


async def localize_request(make_request, bot, method):
    """Меняет только отображаемый текст исходящего сообщения, не касаясь параметров оплаты."""
    code = language.get()
    if code == "ru":
        return await make_request(bot, method)
    changes = {}
    for key, limit in (
        ("text", 200 if method.__class__.__name__ == "AnswerCallbackQuery" else 4096),
        ("caption", 1024),
        ("title", 32),
        ("description", 255),
    ):
        text = getattr(method, key, None)
        if (
            not isinstance(text, str)
            or getattr(method, key + "_entities", None)
            or (key == "text" and getattr(method, "entities", None))
        ):
            continue
        result = translate(text, code)
        if result != text and len(result.encode("utf-16-le")) <= 2 * limit:
            changes[key] = result
    markup = getattr(method, "reply_markup", None)
    for key in ("keyboard", "inline_keyboard"):
        if rows := getattr(markup, key, None):
            translated = [[translated_button(button, code) for button in row] for row in rows]
            edits = {key: translated}
            if placeholder := getattr(markup, "input_field_placeholder", None):
                edits["input_field_placeholder"] = translate(placeholder, code)[:64]
            changes["reply_markup"] = markup.model_copy(update=edits)
    return await make_request(bot, method.model_copy(update=changes) if changes else method)
