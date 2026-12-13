"""Проверяет последовательную смену владельца Telegram и сохранение диалогов без сетевых вызовов."""

import asyncio
import sys
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from app.rolling import pause, restore_dialogs, rolling_workers, save_dialogs
from app.services.bots.bot_manager import BotManager
from app.services.reports import paid_recovery


async def test_dialog_handover(tmp_path):
    """Восстанавливает состояние и данные анкеты только один раз без открытого текста."""
    source = MemoryStorage()
    key = StorageKey(bot_id=1, chat_id=2, user_id=3)
    await source.set_state(key, "form:date")
    await source.set_data(key, {"answer": "private-marker", "choices": [1, 2]})
    path = tmp_path / "dialogs.enc"
    save_dialogs(source, path)
    assert "private-marker" not in path.read_text("ascii")
    target = MemoryStorage()
    await restore_dialogs(target, path)
    assert not path.exists()
    assert await target.get_state(key) == "form:date"
    assert await target.get_data(key) == await source.get_data(key)
    await restore_dialogs(target, path)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux flock и systemd")
async def test_handover_waits_for_drain(tmp_path):
    """Пока старая версия завершает обработчики, только она получает сообщения."""
    first, second, current = (tmp_path / name for name in ("old", "new", "current"))
    first.mkdir()
    second.mkdir()
    current.symlink_to(first)
    timeline = []
    entered = asyncio.Event()
    activated = asyncio.Event()
    old = SimpleNamespace(state=SimpleNamespace())
    new = SimpleNamespace(state=SimpleNamespace())

    def make_manager():
        """Подменяет только обращения к Telegram."""
        return SimpleNamespace(fsm_storage=MemoryStorage(), refresh=AsyncMock(), shutdown=AsyncMock(),
                               telegram_bots={1: SimpleNamespace(me=AsyncMock())}, polling_active=lambda _: True)

    @asynccontextmanager
    async def workers(app, manager):
        """Отмечает вход и выход каждой версии из критической секции."""
        timeline.append("old" if app is old else "new")
        (entered if app is old else activated).set()
        yield
        timeline.append("stop")

    async with asyncio.timeout(5):
        async with rolling_workers(new, workers, make_manager(), second, current, tmp_path):
            async with rolling_workers(old, workers, make_manager(), first, current, tmp_path):
                await entered.wait()
                (tmp_path / "next").symlink_to(second)
                (tmp_path / "next").replace(current)
                await asyncio.sleep(0.25)
                assert timeline == ["old"]
            await activated.wait()
    assert timeline == ["old", "stop", "new", "stop"]
    assert not list(tmp_path.glob("*.active"))


async def test_stop_polling_waits_for_handler():
    """Доказывает, что менеджер дожидается диспетчера и не отменяет обработчик."""
    manager = BotManager(AsyncMock())
    drained = asyncio.Event()
    manager.dispatchers[1] = SimpleNamespace(stop_polling=AsyncMock(side_effect=drained.set))
    task = asyncio.create_task(drained.wait())
    manager._polling_tasks[1] = task
    async with asyncio.timeout(2):
        await manager.shutdown()
    assert task.result() and not manager.polling_active(1)


async def test_shutdown_finishes_paid_job(monkeypatch):
    """При остановке завершает начатую работу и пропускает ожидание следующего цикла."""
    stop = asyncio.Event()
    started = asyncio.Event()
    done = asyncio.Event()

    async def recover(_):
        """Имитирует длительную выдачу при запросе остановки."""
        started.set()
        await stop.wait()
        done.set()

    monkeypatch.setattr(paid_recovery, "recover_queued_paid_reports", recover)
    async with asyncio.timeout(2):
        task = asyncio.create_task(paid_recovery.run_paid_report_recovery(None, stop))
        await started.wait()
        stop.set()
        await task
        await pause(0, None)
    assert done.is_set()
