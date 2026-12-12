"""Русский комментарий: модуль `app/bot/handlers/common.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.main import (
    BTN_APP,
    BTN_FREE,
    BTN_MINI_REPORT,
    BTN_MY_REPORTS,
    BTN_PERSONAL_MONTH,
    BTN_PRODUCTS,
    BTN_REVIEWS,
    BTN_SKY,
    BTN_SUPPORT,
)
from app.models.bot import Bot
from app.models.birth_profile import BirthProfile
from app.models.user import User
from app.repositories.bots import BotRepository
from app.repositories.users import UserRepository
from app.services.astro.local_birth_time import format_utc_offset


def is_shared_chat(message) -> bool:
    """Определяет чат, в котором ответы могут видеть другие участники."""
    return getattr(getattr(message, "chat", None), "type", None) in {"group", "supergroup", "channel"}


def private_chat_telegram_id(message: Message) -> int | None:
    """Читает ID покупателя из личного чата, в том числе при нажатии кнопки бота."""
    chat = getattr(message, "chat", None)
    return getattr(chat, "id", None) if getattr(chat, "type", None) == "private" else None


def birth_profile_label(profile: BirthProfile, *, compact: bool = False) -> str:
    """Различает анкеты по имени, дате, времени и месту рождения."""
    day = profile.birth_date.strftime("%d.%m.%Y")
    clock = profile.birth_time.strftime("%H:%M") if profile.birth_time else "без времени"
    name = profile.name[:16] if compact else profile.name
    label = f"{name} · {day} · {clock}"
    if profile.birth_utc_offset_seconds is not None:
        label += f" · {format_utc_offset(profile.birth_utc_offset_seconds)}"
    if profile.birth_city:
        label += f" · {profile.birth_city}"
    return label[:64] if compact else label


def is_profile_reply(message: Message) -> bool:
    """Оставляет глобальные команды и кнопки меню их обработчикам."""
    text = (message.text or "").strip()
    return bool(text) and not text.startswith("/") and text not in {
        BTN_APP, BTN_FREE, BTN_MINI_REPORT, BTN_PRODUCTS, BTN_MY_REPORTS, BTN_PERSONAL_MONTH, BTN_REVIEWS, BTN_SKY, BTN_SUPPORT,
    }


async def get_bot(session: AsyncSession, bot_id: int) -> Bot:
    """Русский комментарий: функция `get_bot` в `app/bot/handlers/common.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = await BotRepository(session).get(bot_id)
    if bot is None:
        raise RuntimeError(f"Bot {bot_id} not found")
    return bot


async def ensure_telegram_user(session: AsyncSession, bot_id: int, tg_user) -> User:
    """Русский комментарий: функция `ensure_telegram_user` в `app/bot/handlers/common.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if tg_user is None:
        raise RuntimeError("Telegram user is missing")
    return await UserRepository(session).get_or_create_telegram_user(
        bot_id=bot_id,
        telegram_id=tg_user.id,
        username=getattr(tg_user, "username", None),
        first_name=getattr(tg_user, "first_name", None),
        last_name=getattr(tg_user, "last_name", None),
    )


async def active_telegram_user(
    session: AsyncSession, bot_id: int, telegram_id: int, *, for_update: bool = False,
) -> User | None:
    """Читает владельца личного дневника и защищает запись от одновременной анонимизации."""
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=telegram_id)
    if for_update and user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    return user if user is not None and not user.is_anonymized else None


def product_menu_intro() -> str:
    """Русский комментарий: функция `product_menu_intro` в `app/bot/handlers/common.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return "Готово ✨ Это короткий фрагмент. Если хочешь получить полный персональный отчёт, выбери один из вариантов ниже."
