"""Русский комментарий: модуль `app/services/reports/pdf_generator.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING

from app.config import settings

if TYPE_CHECKING:
    from playwright.async_api import Browser, BrowserContext, Playwright

logger = logging.getLogger(__name__)


def _publish_pdf(path: Path, document: bytes) -> None:
    """Публикует файл только после записи всех байтов в том же каталоге."""
    staged = None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as temp:
            staged = Path(temp.name)
            temp.write(document)
        staged.replace(path)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


class _ChromiumRenderer:
    """Переиспользует Chromium и ограничивает число одновременно открытых контекстов."""

    def __init__(self) -> None:
        """Готовит состояние пула для ленивого запуска браузера."""
        self._browser: Browser | None = None
        self._playwright: Playwright | None = None
        self._launch: asyncio.Task[Browser] | None = None
        self._context_cleanups: set[asyncio.Task[None]] = set()
        self._slots = asyncio.Semaphore(2)

    async def render(self, html: str, timeout_ms: int) -> bytes:
        """Печатает документ и повторяет печать при разрыве соединения с Chromium."""
        from playwright.async_api import Error

        async with self._slots:
            browser = await self._get_browser(timeout_ms)
            try:
                return await self._print(browser, html, timeout_ms)
            except Error:
                if browser.is_connected():
                    raise
                logger.warning("Chromium disconnected during PDF render. Retrying with a fresh browser.")
                browser = await self._get_browser(timeout_ms)
                return await self._print(browser, html, timeout_ms)

    async def _get_browser(self, timeout_ms: int) -> Browser:
        """Возвращает работающий браузер или ждёт общий запуск."""
        if self._browser is not None and self._browser.is_connected():
            return self._browser
        if self._launch is None or self._launch.done():
            if self._launch is not None and not self._launch.cancelled():
                self._launch.exception()
            self._launch = asyncio.create_task(self._start_browser(timeout_ms), name="pdf-chromium-launch")
        return await asyncio.shield(self._launch)

    async def _start_browser(self, timeout_ms: int) -> Browser:
        """Запускает браузер и драйвер после освобождения предыдущего экземпляра."""
        from playwright.async_api import async_playwright

        await self._stop_runtime()
        self._playwright = await async_playwright().start()
        try:
            self._browser = await self._playwright.chromium.launch(timeout=timeout_ms)
        except BaseException:
            await self._stop_runtime()
            raise
        return self._browser

    async def _print(self, browser: Browser, html: str, timeout_ms: int) -> bytes:
        """Печатает HTML и планирует закрытие контекста, включая отменённый запрос."""
        creation = asyncio.create_task(browser.new_context())
        try:
            context = await asyncio.shield(creation)
            page = await context.new_page()
            await page.set_content(html, wait_until="load", timeout=timeout_ms)
            return await page.pdf(
                format="A4",
                print_background=True,
                outline=True,
                tagged=True,
                margin={"top": "0", "bottom": "0", "left": "0", "right": "0"},
            )
        finally:
            # Playwright may finish creating a context after a caller times out.
            cleanup = asyncio.create_task(self._close_context(creation))
            self._context_cleanups.add(cleanup)
            cleanup.add_done_callback(self._context_cleanups.discard)
            if creation.done():
                await asyncio.shield(cleanup)

    @staticmethod
    async def _close_context(creation: asyncio.Task[BrowserContext]) -> None:
        """Закрывает контекст после завершения его создания."""
        from playwright.async_api import Error

        with suppress(Error):
            context = await creation
            await context.close()

    async def _stop_runtime(self) -> None:
        """Освобождает браузер и драйвер Playwright."""
        from playwright.async_api import Error

        browser, self._browser = self._browser, None
        playwright, self._playwright = self._playwright, None
        try:
            if browser is not None and browser.is_connected():
                with suppress(Error):
                    await browser.close()
        finally:
            if playwright is not None:
                with suppress(Error):
                    await playwright.stop()

    async def close(self) -> None:
        """Дожидается запуска и освобождает оставшиеся ресурсы."""
        if self._launch is not None:
            await asyncio.gather(self._launch, return_exceptions=True)
            await self._stop_runtime()
        await asyncio.gather(*self._context_cleanups, return_exceptions=True)


_active_renderers: dict[asyncio.AbstractEventLoop, tuple[_ChromiumRenderer, int]] = {}


@asynccontextmanager
async def pdf_rendering_runtime() -> AsyncIterator[_ChromiumRenderer]:
    """Жизненный цикл браузера одного цикла событий сервера или пакетного запуска."""
    loop = asyncio.get_running_loop()
    entry = _active_renderers.get(loop)
    renderer, users = entry if entry is not None else (_ChromiumRenderer(), 0)
    _active_renderers[loop] = renderer, users + 1
    try:
        yield renderer
    finally:
        _, users = _active_renderers[loop]
        if users == 1:
            del _active_renderers[loop]
            await renderer.close()
        else:
            _active_renderers[loop] = renderer, users - 1


class PDFGenerator:
    """Собирает PDF через Chromium и поддерживает явный минимальный режим для тестов."""

    def __init__(self, *, storage_root: str | Path = "storage/reports") -> None:
        """Русский комментарий: функция `__init__` в `app/services/reports/pdf_generator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.storage_root = Path(storage_root)
        self.storage_root.mkdir(parents=True, exist_ok=True)

    async def generate_from_html(self, html: str, output_path: str | Path) -> Path:
        """Русский комментарий: функция `generate_from_html` в `app/services/reports/pdf_generator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        renderer = self._renderer_name()
        if renderer in {"fallback", "minimal", "mock", "test", "disabled", "off"}:
            logger.info("PDF fallback renderer selected for %s", path)
            self._write_minimal_pdf(path)
            return path

        timeout_seconds = self._timeout_seconds()
        await asyncio.wait_for(
            self._generate_with_playwright(html=html, output_path=path, timeout_seconds=timeout_seconds),
            timeout=timeout_seconds + 2,
        )
        return path

    async def _generate_with_playwright(self, *, html: str, output_path: Path, timeout_seconds: float) -> None:
        """Печатает HTML в изолированном контексте и сохраняет готовый PDF."""
        timeout_ms = int(max(timeout_seconds, 1.0) * 1000)
        async with pdf_rendering_runtime() as renderer:
            document = await renderer.render(html, timeout_ms)
        _publish_pdf(output_path, document)

    def _renderer_name(self) -> str:
        # PDF_RENDER_ENGINE is canonical for Stage 2.1. PDF_ENGINE and
        # PDF_RENDERER remain supported aliases for earlier runs.
        """Русский комментарий: функция `_renderer_name` в `app/services/reports/pdf_generator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return (
            os.getenv("PDF_RENDER_ENGINE")
            or os.getenv("PDF_ENGINE")
            or os.getenv("PDF_RENDERER")
            or settings.effective_pdf_engine
            or "playwright"
        ).strip().lower()

    def _timeout_seconds(self) -> float:
        """Русский комментарий: функция `_timeout_seconds` в `app/services/reports/pdf_generator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raw_value = (
            os.getenv("PDF_RENDER_TIMEOUT_SECONDS")
            or os.getenv("PDF_GENERATION_TIMEOUT_SECONDS")
            or os.getenv("PDF_TIMEOUT_SECONDS")
            or str(getattr(settings, "pdf_timeout_seconds", settings.pdf_generation_timeout_seconds))
        )
        try:
            return max(float(raw_value), 1.0)
        except (TypeError, ValueError):
            return 20.0

    def _write_minimal_pdf(self, path: Path) -> None:
        """Русский комментарий: функция `_write_minimal_pdf` в `app/services/reports/pdf_generator.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        text = "ASTRO AI report PDF fallback. Install Playwright Chromium for full HTML rendering."
        safe_text = text.replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({safe_text}) Tj ET".encode()
        objects = [
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
            b"4 0 obj << /Length " + str(len(stream)).encode() + b" >> stream\n" + stream + b"\nendstream endobj\n",
            b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        ]
        pdf = b"%PDF-1.4\n"
        offsets = [0]
        for obj in objects:
            offsets.append(len(pdf))
            pdf += obj
        xref_offset = len(pdf)
        pdf += f"xref\n0 {len(objects) + 1}\n".encode()
        pdf += b"0000000000 65535 f \n"
        for offset in offsets[1:]:
            pdf += f"{offset:010d} 00000 n \n".encode()
        pdf += f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode()
        _publish_pdf(path, pdf)
