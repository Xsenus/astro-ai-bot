"""Русский комментарий: модуль `app/api/routes/bots.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.services.admin.auth import require_admin
from app.models.bot import Bot
from app.repositories.bots import BotRepository
from app.schemas.bots import BotCreate, BotRead, BotUpdate
from app.services.bots.token_crypto import TokenCrypto

router = APIRouter(prefix="/bots", tags=["bots"], dependencies=[Depends(require_admin)])


@router.get("", response_model=list[BotRead])
async def list_bots(session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `list_bots` в `app/api/routes/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return await BotRepository(session).list()


@router.post("", response_model=BotRead, status_code=status.HTTP_201_CREATED)
async def create_bot(payload: BotCreate, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `create_bot` в `app/api/routes/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    repo = BotRepository(session)
    if await repo.get_by_slug(payload.slug):
        raise HTTPException(status_code=409, detail="Bot slug already exists")
    bot = Bot(
        name=payload.name,
        slug=payload.slug,
        telegram_token_encrypted=TokenCrypto().encrypt(payload.telegram_token),
        telegram_username=payload.telegram_username,
        status=payload.status,
        default_language=payload.default_language,
        brand_name=payload.brand_name,
        brand_primary_color=payload.brand_primary_color,
        brand_secondary_color=payload.brand_secondary_color,
        logo_file_path=payload.logo_file_path,
        support_url=payload.support_url,
        welcome_text=payload.welcome_text,
        privacy_url=payload.privacy_url,
        terms_url=payload.terms_url,
    )
    await repo.create(bot)
    await session.commit()
    return bot


@router.get("/{bot_id}", response_model=BotRead)
async def get_bot(bot_id: int, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `get_bot` в `app/api/routes/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = await BotRepository(session).get(bot_id)
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    return bot


@router.patch("/{bot_id}", response_model=BotRead)
async def update_bot(bot_id: int, payload: BotUpdate, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `update_bot` в `app/api/routes/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = await BotRepository(session).get(bot_id)
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    data = payload.model_dump(exclude_unset=True)
    telegram_token = data.pop("telegram_token", None)
    if telegram_token:
        bot.telegram_token_encrypted = TokenCrypto().encrypt(telegram_token)
    for key, value in data.items():
        setattr(bot, key, value)
    await session.commit()
    await session.refresh(bot)
    return bot
