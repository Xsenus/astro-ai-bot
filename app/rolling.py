"""Последовательная передача фоновых задач между двумя версиями на одном Linux-хосте."""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from time import time

from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from app.services.admin.secrets import decrypt_json, encrypt_json

logger = logging.getLogger(__name__)


async def pause(seconds: float, stop: asyncio.Event | None) -> None:
    """Позволяет завершить текущую рассылку без ожидания следующего интервала."""
    if stop is None:
        await asyncio.sleep(seconds)
        return
    try:
        async with asyncio.timeout(seconds):
            await stop.wait()
    except TimeoutError:
        pass


def save_dialogs(storage: MemoryStorage, path: Path) -> None:
    """Передаёт незавершённые диалоги через зашифрованный файл в закрытом /run."""
    dialogs = [
        [asdict(key), item.state, item.data]
        for key, item in storage.storage.items() if item.state is not None or item.data
    ]
    if not dialogs:
        path.unlink(missing_ok=True)
        return
    encrypted = encrypt_json({"expires": time() + 300, "dialogs": dialogs})
    tmp = path.with_suffix(".tmp")
    tmp.write_text(encrypted, encoding="ascii")
    tmp.replace(path)


async def restore_dialogs(storage: MemoryStorage, path: Path) -> None:
    """Забирает снимок ровно один раз под блокировкой владельца polling."""
    if not path.exists():
        return
    snapshot = decrypt_json(path.read_text(encoding="ascii"))
    if snapshot["expires"] > time():
        for key, state, data in snapshot["dialogs"]:
            target = StorageKey(**key)
            await storage.set_state(target, state)
            await storage.set_data(target, data)
    path.unlink()


async def wait_lease(current: Path, release: Path, lock, stop: asyncio.Event) -> bool:
    """Разрешает запуск только выбранной версии после освобождения файловой блокировки."""
    import fcntl

    while not stop.is_set():
        if current.resolve() == release:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                return current.resolve() == release and not stop.is_set()
        await pause(0.1, stop)
    return False


@asynccontextmanager
async def rolling_workers(app, workers, manager, release: Path, current: Path, runtime: Path):
    """Готовит HTTP и подключение к Telegram до передачи единственного обработчика."""
    stop = asyncio.Event()
    marker = runtime / (release.name + ".active")
    snapshot = runtime / "dialogs.enc"
    storage = manager.fsm_storage

    async def run() -> None:
        """Удерживает блокировку до завершения всех обработчиков и сохранения анкет."""
        with (runtime / "workers.lock").open("a") as lock:
            if not await wait_lease(current, release, lock, stop):
                return
            await restore_dialogs(storage, snapshot)
            async with workers(app, manager):
                await asyncio.sleep(0)
                if not all(manager.polling_active(i) for i in manager.telegram_bots):
                    raise RuntimeError("Polling did not start")
                marker.write_text(str(os.getpid()), encoding="ascii")
                logger.info("Release workers active: %s", release.name)
                try:
                    await stop.wait()
                finally:
                    marker.unlink(missing_ok=True)
            save_dialogs(storage, snapshot)
            logger.info("Release workers drained: %s", release.name)

    app.state.delivery_workers = {}
    app.state.bot_manager = None
    marker.unlink(missing_ok=True)
    try:
        await manager.refresh()
        if not manager.telegram_bots:
            raise RuntimeError("No Telegram bots available for handover")
        # При обычном перезапуске недоступность Telegram не должна блокировать сайт.
        if current.resolve() != release:
            async with asyncio.timeout(15):
                await asyncio.gather(*(bot.me() for bot in manager.telegram_bots.values()))
        async with asyncio.TaskGroup() as group:
            group.create_task(run(), name="release-workers")
            try:
                yield
            finally:
                stop.set()
    finally:
        await manager.shutdown()
