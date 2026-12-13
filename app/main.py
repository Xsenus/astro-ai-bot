"""Русский комментарий: модуль `app/main.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from mimetypes import add_type
from pathlib import Path

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware
from app.localization import LanguageMiddleware

from app.admin_panel.routes import router as admin_router
from app.api.report_assets import ReportAssets
from app.api.routes import admin, bots, dev, health, mock_payments, orders, payments, products, reports, telegram, users, webhooks
from app.api.routes.miniapp import router as miniapp_router
from app.api.routes.web_shop import router as web_shop_router
from app.config import settings
from app.database import AsyncSessionLocal
from app.services.analysis.message_analyzer import get_telegram_analyzer
from app.services.astro.locations import warm_birth_place_index
from app.services.reports.paid_recovery import run_paid_report_recovery
from app.services.reports.pdf_generator import pdf_rendering_runtime
from app.services.reports.practice_reminders import run_practice_reminders
from app.services.telegram_delivery import run_telegram_pdf_delivery

logger = logging.getLogger(__name__)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def ensure_runtime_directory(path: Path) -> Path:
    """Русский комментарий: безопасно создаёт runtime-директорию даже если текущая рабочая папка процесса была удалена.

    В Docker и на сервере относительные storage-пути должны вести внутрь корня
    проекта. В тестах отдельные сценарии могут временно менять или удалять cwd;
    поэтому при FileNotFoundError мы повторяем создание через абсолютный путь от
    PROJECT_ROOT, не меняя бизнес-логику хранения файлов.
    """

    target = path if path.is_absolute() else PROJECT_ROOT / path
    try:
        path.mkdir(parents=True, exist_ok=True)
    except FileNotFoundError:
        target.mkdir(parents=True, exist_ok=True)
    return target


def configure_logging() -> None:
    """Русский комментарий: функция `configure_logging` в `app/main.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )



@asynccontextmanager
async def lifespan(app: FastAPI):
    """Хранит браузер до остановки обработчиков и фоновых задач приложения."""
    ensure_runtime_directory(settings.reports_storage_path)
    ensure_runtime_directory(settings.logos_storage_path)
    if settings.astro_ephemeris_enabled:
        await asyncio.to_thread(warm_birth_place_index)
    current = os.getenv("ASTRO_ROLLING_CURRENT")
    if current:
        from aiogram.fsm.storage.memory import MemoryStorage
        from app.rolling import rolling_workers
        from app.services.bots.bot_manager import BotManager

        if not settings.bot_polling_enabled or settings.bot_test_mode or not settings.allow_live_telegram_calls:
            raise RuntimeError("Rolling mode requires live polling")
        manager = BotManager(AsyncSessionLocal, fsm_storage=MemoryStorage())
        runtime = Path(os.environ["RUNTIME_DIRECTORY"])
        workers = rolling_workers(app, _app_workers, manager, PROJECT_ROOT, Path(current), runtime)
    else:
        workers = _app_workers(app)
    async with pdf_rendering_runtime(), workers:
        yield


@asynccontextmanager
async def _app_workers(app: FastAPI, prepared=None):
    """Запускает очереди только у владельца polling и дожидается текущих операций."""
    app.state.bot_manager = None
    if settings.bot_polling_enabled:
        try:
            from app.services.bots.bot_manager import BotManager

            bot_manager = prepared or BotManager(AsyncSessionLocal)
            app.state.bot_manager = bot_manager
            await bot_manager.start_polling()
        except Exception as exc:
            if prepared is not None:
                raise
            logger.warning("Telegram bot runner was not started: %s", exc)
    else:
        logger.info("Telegram bot runner disabled: BOT_POLLING_ENABLED=false")
    tasks = []
    stop = asyncio.Event()
    app.state.delivery_workers = {}
    # На малом VPS второй поисковый индекс во время переключения не помещается.
    if prepared is None and (settings.bot_polling_enabled or settings.bot_webhook_enabled):
        tasks.append(asyncio.create_task(warm_telegram_answers()))
    if settings.paid_report_recovery_enabled and settings.app_env != "test":
        recovery = asyncio.create_task(run_paid_report_recovery(AsyncSessionLocal, stop), name="paid-report-recovery")
        app.state.delivery_workers["recovery"] = recovery
        tasks.append(recovery)
    if settings.allow_live_telegram_calls and settings.telegram_delivery_enabled:
        delivery = asyncio.create_task(run_telegram_pdf_delivery(AsyncSessionLocal, stop), name="telegram-pdf-delivery")
        app.state.delivery_workers["telegram_pdf"] = delivery
        tasks.append(delivery)
        if settings.practice_reminders_enabled:
            tasks.append(asyncio.create_task(run_practice_reminders(AsyncSessionLocal, stop)))
    try:
        yield
    finally:
        stop.set()
        bot_manager = getattr(app.state, "bot_manager", None)
        if bot_manager is not None:
            tasks.append(bot_manager.shutdown())
        for result in await asyncio.gather(*tasks, return_exceptions=True):
            if isinstance(result, Exception):
                logger.error("Background worker failed during shutdown: %s", type(result).__name__)


async def warm_telegram_answers() -> None:
    """Готовит быстрые ответы, пока сервер уже обслуживает запросы."""
    try:
        analyzer = await get_telegram_analyzer()
        await analyzer.knowledge_base.prepare_search()
        logger.info("Локальный каталог ответов Telegram подготовлен")
    except Exception:
        logger.exception("Не удалось подготовить локальные ответы Telegram")


def create_app() -> FastAPI:
    """Русский комментарий: функция `create_app` в `app/main.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    configure_logging()
    settings.validate_runtime()
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    ensure_runtime_directory(settings.reports_storage_path)
    ensure_runtime_directory(settings.logos_storage_path)
    app = FastAPI(title=settings.app_name, debug=settings.debug, lifespan=lifespan)
    app.state.webhook_fsm = {}
    app.state.trial_pdf_slot = asyncio.Lock()
    app.add_middleware(LanguageMiddleware)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.admin_session_secret,
        same_site="lax",
        https_only=settings.session_cookie_secure,
        max_age=60 * 60 * 12,
    )

    add_type("image/webp", ".webp")
    # Do not mount FILE_STORAGE_PATH publicly: reports may contain personal data.
    app.mount("/report-assets", ReportAssets(directory="templates/assets"), name="report_assets")

    app.include_router(health.router)
    app.include_router(health.router, prefix=settings.api_prefix)

    app.include_router(bots.router, prefix=settings.api_prefix)
    app.include_router(users.router, prefix=settings.api_prefix)
    app.include_router(products.router, prefix=settings.api_prefix)
    app.include_router(orders.router, prefix=settings.api_prefix)
    app.include_router(payments.router, prefix=settings.api_prefix)
    app.include_router(reports.router, prefix=settings.api_prefix)
    app.include_router(admin.router, prefix=settings.api_prefix)
    app.include_router(webhooks.router, prefix=settings.api_prefix)
    app.include_router(webhooks.router)
    app.include_router(telegram.router)
    app.include_router(miniapp_router)
    app.include_router(web_shop_router)
    app.include_router(dev.router)
    app.include_router(mock_payments.router)
    app.include_router(admin_router)
    return app


app = create_app()
