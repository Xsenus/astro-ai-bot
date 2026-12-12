"""Оформление Telegram, Mini App и сайта для одного бота."""

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bot import BotSetting

SETTING = "interface_theme"
DEFAULT_THEME = "planets"
ART = Path(__file__).resolve().parents[3] / "templates/assets/telegram"


@dataclass(frozen=True)
class Appearance:
    """Изображение и подписи для предпросмотра в панели управления."""

    title: str
    description: str
    banner: str


THEMES = {
    "planets": Appearance("Планеты", "Яркий Сатурн и цветные иллюстрации", "sky-planets.jpg"),
    "lunar": Appearance("Лунное озеро", "Спокойные оттенки бирюзы и лунный свет", "sky-lunar.jpg"),
    "atlas": Appearance(
        "Звёздный атлас", "Золотые орбиты и созвездия на сливовом фоне", "sky-atlas.jpg"
    ),
    "classic": Appearance("Классика", "Прежняя палитра и знакомые значки", "miniapp-hero.jpg"),
}


async def interface_theme(session: AsyncSession, bot_id: int) -> str:
    """Возвращает разрешённую тему, включая случай повреждённой настройки."""
    key = await session.scalar(
        select(BotSetting.value).where(
            BotSetting.bot_id == bot_id,
            BotSetting.key == SETTING,
        )
    )
    return key if key in THEMES else DEFAULT_THEME


async def save_theme(session: AsyncSession, bot_id: int, key: str) -> None:
    """Сохраняет только выбор оформления в транзакции администратора."""
    if key not in THEMES:
        raise ValueError("Неизвестное оформление")
    setting = await session.scalar(
        select(BotSetting).where(
            BotSetting.bot_id == bot_id,
            BotSetting.key == SETTING,
        )
    )
    if setting is None:
        session.add(BotSetting(bot_id=bot_id, key=SETTING, value=key))
    else:
        setting.value = key


def welcome_art(key: str) -> Path:
    """Сохраняет исходную открытку для классической темы и при отсутствии файла."""
    path = ART / THEMES.get(key, THEMES[DEFAULT_THEME]).banner
    return path if key != "classic" and path.is_file() else ART / "welcome.jpg"
