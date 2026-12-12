#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export APP_ENV=test
export DEBUG=true
export AI_PROVIDER=mock
export ALLOW_LIVE_AI_CALLS=false
export ALLOW_LIVE_PAYMENT_CALLS=false
export ALLOW_LIVE_TELEGRAM_CALLS=false
export TELEGRAM_STARS_LIVE_PILOT=null
export BOT_POLLING_ENABLED=false
export BOT_WEBHOOK_ENABLED=false
export BOT_TEST_MODE=true
export PDF_RENDER_ENGINE=fallback
export PDF_ENGINE=fallback
export PDF_RENDERER=fallback
export DATABASE_URL=sqlite+aiosqlite:///:memory:

python - <<'PYCODE'
import asyncio
import importlib.util
import os
import sys
import tempfile

storage = tempfile.TemporaryDirectory(prefix="astro-smoke-")
os.environ.update(
    STORAGE_PATH=storage.name, FILE_STORAGE_PATH=storage.name,
    REPORTS_STORAGE_PATH=os.path.join(storage.name, "reports"),
    LOGOS_STORAGE_PATH=os.path.join(storage.name, "logos"),
)

if importlib.util.find_spec("aiosqlite") is None:
    from tests._compat import aiosqlite_stub as _aiosqlite_stub

    sys.modules.setdefault("aiosqlite", _aiosqlite_stub)

if importlib.util.find_spec("aiogram") is None:
    from tests._compat.aiogram_stub import install as _install_aiogram_stub

    _install_aiogram_stub()

from datetime import date, time
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
import app.models  # noqa: F401
from app.models.report import AIGeneration, Report
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.repositories.users import UserRepository
from app.seed import seed_session
from app.services.reports.generation import ReportGenerationService
from app.config import settings

async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        bot = await seed_session(session)
        user = await UserRepository(session).get_or_create_telegram_user(
            bot_id=bot.id,
            telegram_id=990000001,
            username="smoke_ai",
            first_name="Анна",
            last_name="AI",
        )
        profile = await BirthProfileRepository(session).create(
            bot_id=bot.id,
            user_id=user.id,
            name="Анна",
            birth_date=date(1992, 8, 14),
            birth_time=time(8, 45),
            birth_city="Москва",
            timezone="Europe/Moscow",
        )
        product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=bot.id)
        order = await OrderRepository(session).create(
            bot_id=bot.id,
            user_id=user.id,
            birth_profile_id=profile.id,
            product_id=product.id,
            amount=Decimal(product.price),
            currency=product.currency,
            status="paid",
        )
        report = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=True, send_to_telegram=False)
        generation_count = await session.scalar(select(func.count()).select_from(AIGeneration).where(AIGeneration.report_id == report.id))
        generation = await session.scalar(select(AIGeneration).where(AIGeneration.report_id == report.id))
        report_count = await session.scalar(select(func.count()).select_from(Report).where(Report.order_id == order.id))
        pdf_path = Path(report.pdf_file_path or "")
        if not pdf_path.is_absolute():
            pdf_path = Path.cwd() / pdf_path
        checks = {
            "report ready": report.status == "ready",
            "quality passed": report.quality_status == "passed" and (report.quality_score or 0) >= 70,
            "ai generation row": generation_count == 1,
            "single report": report_count == 1,
            "token usage": generation is not None and (generation.input_tokens or 0) > 0 and (generation.output_tokens or 0) > 0,
            "pdf exists": pdf_path.is_file() and pdf_path.read_bytes().startswith(b"%PDF-"),
            "live AI disabled": settings.allow_live_ai_calls is False,
        }
        failed = [name for name, ok in checks.items() if not ok]
        if failed:
            raise SystemExit("AI report smoke failed: " + ", ".join(failed) + f" status={report.status} quality={report.quality_status} pdf={report.pdf_file_path}")
        print({
            "report_id": report.id,
            "status": report.status,
            "quality_status": report.quality_status,
            "quality_score": report.quality_score,
            "ai_generation_count": generation_count,
            "pdf_file_path": report.pdf_file_path,
            "pdf_file_exists": pdf_path.exists(),
            "live_ai_calls": settings.allow_live_ai_calls,
        })
    await engine.dispose()

with storage:
    asyncio.run(main())
PYCODE

echo "[smoke-ai-report] completed successfully"
