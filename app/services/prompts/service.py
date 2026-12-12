"""Русский комментарий: модуль `app/services/prompts/service.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.prompt import Prompt
from app.repositories.prompts import PromptRepository
from app.services.reports.career import CAREER_PRODUCT

PRODUCT_CODES = [
    "free_mini_report",
    "finance_report",
    CAREER_PRODUCT,
    "relationship_report",
    "child_report",
    "solar_year_report",
    "vip_all_reports",
]

SYSTEM_PROMPT = """Ты — бережный русскоязычный астрологический аналитик ASTRO AI.
Пиши мягко, персонально и структурно. Не давай медицинских диагнозов, юридических советов, финансовых гарантий, фатальных предсказаний и запугивания. Всегда добавляй дисклеймер в конце."""

SAFETY_RULES = """- без медицинских диагнозов;
- без финансовых гарантий;
- без категоричных предсказаний;
- без фатализма, страха и давления;
- для детского отчёта не использовать ярлыки и диагнозы;
- писать на русском, по имени пользователя, с мягким уверенным тоном."""

OUTPUT_STRUCTURES = {
    "free_mini_report": "Короткое приветствие; 3 персональных инсайта; 2 сильные стороны; 1 зона роста; мягкий CTA купить полный отчёт; дисклеймер.",
    "finance_report": "Денежный стиль; сильные стороны в заработке; риски в деньгах; подходящие форматы работы; рекомендации; ближайший фокус; дисклеймер.",
    CAREER_PRODUCT: (
        "Назови главы «Роли, которые хочется проверить», «Навык, который можно показать», «Условия, в которых удобно работать», "
        "«Разговор о реальной работе», «Как решить, что проверять дальше» и «Дисклеймер». "
        "Предлагай типы задач для проверки. Воздержись от назначения профессии по карте, "
        "прогноза зарплаты и утверждений о доступных вакансиях. План и рабочий лист сервер приложит отдельно."
    ),
    "relationship_report": "Стиль близости; потребности в отношениях; сильные стороны; повторяющиеся сценарии; рекомендации; что важно обсудить с партнёром; дисклеймер.",
    "child_report": "Темперамент; сильные стороны ребёнка; обучение и мотивация; как родителю поддерживать; чего избегать; дисклеймер.",
    "solar_year_report": "Главная тема года; возможности; зоны осторожности; отношения; деньги/работа; личный рост; рекомендации по кварталам; дисклеймер.",
    "vip_all_reports": "Общая персональная карта; финансы; отношения; соляр; общий план действий; итоговые рекомендации; дисклеймер.",
}

USER_PROMPT_TEMPLATE = """Создай качественный персональный отчёт.

Пользователь: {name}
Профиль рождения: {birth_profile}
Продукт: {product_title} ({product_code})
Язык: {language}
Стиль и branding: {report_style}
Дисклеймер: {disclaimers}

Структура вывода:
{output_structure}

Правила безопасности:
{safety_rules}

Astro JSON:
{astro_json}

Пиши готовый текст отчёта markdown/plain-text разделами. Каждый обязательный раздел должен быть явно назван."""


@dataclass(frozen=True)
class ResolvedPrompt:
    """Русский комментарий: класс `ResolvedPrompt` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    prompt_id: int | None
    bot_id: int | None
    code: str
    version: str
    system_prompt: str
    user_prompt_template: str
    safety_rules: str
    output_structure: str
    source: str


class SafeFormatDict(dict):
    """Русский комментарий: класс `SafeFormatDict` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __missing__(self, key: str) -> str:
        """Русский комментарий: функция `__missing__` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return "{" + key + "}"


class PromptService:
    """Русский комментарий: класс `PromptService` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def create_version(
        self,
        *,
        code: str,
        version: str,
        system_prompt: str,
        user_prompt_template: str,
        bot_id: int | None = None,
        is_active: bool = False,
        safety_rules: str | None = None,
        output_structure: str | None = None,
    ) -> Prompt:
        """Русский комментарий: функция `create_version` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        prompt = Prompt(
            bot_id=bot_id,
            code=code,
            version=version,
            system_prompt=system_prompt,
            user_prompt_template=user_prompt_template,
            safety_rules=safety_rules,
            output_structure=output_structure,
            is_active=False,
        )
        self.session.add(prompt)
        await self.session.flush()
        if is_active:
            await self.activate(prompt.id)
        else:
            await self.session.flush()
        return prompt

    async def update_prompt(
        self,
        prompt_id: int,
        *,
        code: str,
        version: str,
        system_prompt: str,
        user_prompt_template: str,
        bot_id: int | None = None,
        is_active: bool = False,
        safety_rules: str | None = None,
        output_structure: str | None = None,
    ) -> Prompt:
        """Русский комментарий: функция `update_prompt` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        prompt = await self.session.get(Prompt, prompt_id)
        if prompt is None:
            raise ValueError("Prompt not found")
        prompt.bot_id = bot_id
        prompt.code = code
        prompt.version = version
        prompt.system_prompt = system_prompt
        prompt.user_prompt_template = user_prompt_template
        prompt.safety_rules = safety_rules
        prompt.output_structure = output_structure
        if is_active:
            await self.activate(prompt.id)
        else:
            prompt.is_active = False
            await self.session.flush()
        return prompt

    async def activate(self, prompt_id: int) -> Prompt:
        """Русский комментарий: функция `activate` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        prompt = await self.session.get(Prompt, prompt_id)
        if prompt is None:
            raise ValueError("Prompt not found")
        stmt = select(Prompt).where(Prompt.code == prompt.code)
        if prompt.bot_id is None:
            stmt = stmt.where(Prompt.bot_id.is_(None))
        else:
            stmt = stmt.where(Prompt.bot_id == prompt.bot_id)
        prompts = list((await self.session.execute(stmt)).scalars())
        for item in prompts:
            item.is_active = item.id == prompt.id
        await self.session.flush()
        return prompt

    async def deactivate(self, prompt_id: int) -> Prompt:
        """Русский комментарий: функция `deactivate` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        prompt = await self.session.get(Prompt, prompt_id)
        if prompt is None:
            raise ValueError("Prompt not found")
        prompt.is_active = False
        await self.session.flush()
        return prompt

    async def copy_global_to_bot(self, *, prompt_id: int, target_bot_id: int, version_suffix: str = "bot") -> Prompt:
        """Русский комментарий: функция `copy_global_to_bot` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        source = await self.session.get(Prompt, prompt_id)
        if source is None:
            raise ValueError("Prompt not found")
        version = source.version if source.version.endswith(f"-{version_suffix}") else f"{source.version}-{version_suffix}"
        return await self.create_version(
            bot_id=target_bot_id,
            code=source.code,
            version=version,
            system_prompt=source.system_prompt,
            user_prompt_template=source.user_prompt_template,
            safety_rules=source.safety_rules,
            output_structure=source.output_structure,
            is_active=False,
        )

    async def resolve_active(self, *, code: str, bot_id: int | None) -> Prompt | None:
        """Русский комментарий: функция `resolve_active` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await PromptRepository(self.session).get_active(code=code, bot_id=bot_id)

    async def resolve_prompt(self, *, code: str, bot_id: int | None) -> ResolvedPrompt:
        """Русский комментарий: функция `resolve_prompt` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        prompt = await self.resolve_active(code=code, bot_id=bot_id)
        if prompt is None:
            return self.builtin_prompt(code)
        return ResolvedPrompt(
            prompt_id=prompt.id,
            bot_id=prompt.bot_id,
            code=prompt.code,
            version=prompt.version,
            system_prompt=prompt.system_prompt or SYSTEM_PROMPT,
            user_prompt_template=prompt.user_prompt_template or USER_PROMPT_TEMPLATE,
            safety_rules=prompt.safety_rules or SAFETY_RULES,
            output_structure=prompt.output_structure or OUTPUT_STRUCTURES.get(prompt.code, OUTPUT_STRUCTURES["free_mini_report"]),
            source="bot_specific" if prompt.bot_id else "global",
        )

    def builtin_prompt(self, code: str) -> ResolvedPrompt:
        """Русский комментарий: функция `builtin_prompt` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return ResolvedPrompt(
            prompt_id=None,
            bot_id=None,
            code=code,
            version="builtin-safe-v1",
            system_prompt=SYSTEM_PROMPT,
            user_prompt_template=USER_PROMPT_TEMPLATE,
            safety_rules=SAFETY_RULES,
            output_structure=OUTPUT_STRUCTURES.get(code, OUTPUT_STRUCTURES["free_mini_report"]),
            source="builtin_safe_fallback",
        )

    def render_user_prompt(self, template: str, values: dict[str, Any]) -> str:
        """Русский комментарий: функция `render_user_prompt` в `app/services/prompts/service.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return template.format_map(SafeFormatDict(values))
