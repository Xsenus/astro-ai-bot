"""Жизненный цикл Chromium при параллельной сборке PDF и отмене."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.reports.pdf_generator import _ChromiumRenderer, pdf_rendering_runtime


async def test_rendering_runtime_is_shared_by_tasks_and_closed_after_last_owner(monkeypatch):
    """Проверяет один браузерный пул между задачами и очистку после последнего использования."""

    async def worker(expected):
        """Проверяет, что дочерняя задача получает общий пул."""
        async with pdf_rendering_runtime() as runtime:
            assert runtime is expected

    close = AsyncMock()
    async with pdf_rendering_runtime() as runtime:
        monkeypatch.setattr(runtime, "close", close)
        await asyncio.gather(worker(runtime), worker(runtime))
        close.assert_not_awaited()
    close.assert_awaited_once()
    async with pdf_rendering_runtime() as next_runtime:
        assert next_runtime is not runtime


async def test_cancelled_render_closes_a_context_created_after_cancellation():
    """Проверяет закрытие контекста, который Chromium создал после отмены запроса."""
    started = asyncio.Event()
    allow_creation = asyncio.Event()
    context_closed = asyncio.Event()

    async def new_context():
        """Задерживает создание контекста до отмены сборки."""
        started.set()
        await allow_creation.wait()
        return SimpleNamespace(close=close_context)

    async def close_context():
        """Фиксирует закрытие тестового контекста."""
        context_closed.set()

    renderer = _ChromiumRenderer()
    browser = SimpleNamespace(new_context=new_context)
    render = asyncio.create_task(renderer._print(browser, "<p>Отчёт</p>", 1000))
    await started.wait()
    try:
        render.cancel()
        with pytest.raises(asyncio.CancelledError):
            await render
        assert not context_closed.is_set()
    finally:
        allow_creation.set()
        await renderer.close()
    assert context_closed.is_set()
