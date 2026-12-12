"""Русский комментарий: модуль `app/services/settings/report_settings.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bot import Bot, BotReportSetting


class ReportSettingsService:
    """Русский комментарий: класс `ReportSettingsService` в `app/services/settings/report_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/settings/report_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def get_or_create(self, bot_id: int) -> BotReportSetting:
        """Русский комментарий: функция `get_or_create` в `app/services/settings/report_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        setting = (await self.session.execute(select(BotReportSetting).where(BotReportSetting.bot_id == bot_id))).scalar_one_or_none()
        if setting is not None:
            return setting
        bot = await self.session.get(Bot, bot_id)
        if bot is None:
            raise ValueError("Bot not found")
        setting = BotReportSetting(
            bot_id=bot.id,
            pdf_theme="cosmic_luxury",
            primary_color=bot.brand_primary_color,
            secondary_color=bot.brand_secondary_color,
            logo_file_path=bot.logo_file_path,
            footer_text=f"© {bot.brand_name}. Персональный отчёт.",
            disclaimer_text="Отчёт носит информационно-развлекательный характер и не заменяет консультации специалистов.",
            cover_title="Персональный астрологический отчёт",
            cover_subtitle="Индивидуальная карта смыслов, фокусов и практических рекомендаций.",
            contact_text=bot.support_url or "Поддержка доступна в Telegram-боте.",
            support_url=bot.support_url,
        )
        self.session.add(setting)
        await self.session.flush()
        return setting
