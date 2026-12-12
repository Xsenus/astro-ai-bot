#!/usr/bin/env python
"""Русский комментарий: запускает pytest чанками без накопления памяти.

Проект содержит очень большую локальную базу ответов и много FastAPI/Telegram
тестов. В ограниченной sandbox-среде один длинный pytest-процесс может быть убит
по памяти, хотя отдельные файлы проходят. Этот runner запускает тесты маленькими
группами файлов, а для отладки умеет сохранять прежний node-id режим.
"""

from __future__ import annotations

import argparse
import os
import signal
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _base_env() -> dict[str, str]:
    """Русский комментарий: вернуть безопасные test env defaults без live API."""

    env = os.environ.copy()
    env.update(
        APP_ENV="test", DEBUG="true", DATABASE_URL="sqlite+aiosqlite:///:memory:",
        BOT_TEST_MODE="true", BOT_POLLING_ENABLED="false", BOT_WEBHOOK_ENABLED="false",
        ALLOW_LIVE_TELEGRAM_CALLS="false", ALLOW_LIVE_PAYMENT_CALLS="false",
        TELEGRAM_STARS_LIVE_PILOT="null", TELEGRAM_API_TEST_ENVIRONMENT="false",
        YOOKASSA_TEST_SHOP_CALLS="false", CRYPTO_PAY_TESTNET_CALLS="false",
        ALLOW_LIVE_AI_CALLS="false", AI_PROVIDER="mock",
        PDF_RENDER_ENGINE="fallback", PDF_RENDERER="fallback", PDF_ENGINE="fallback",
        PYTHONUTF8="1",
    )
    env.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    env.setdefault("PYTEST_PLUGINS", "pytest_asyncio.plugin")
    env.setdefault("PYTHONFAULTHANDLER", "1")
    return env


def discover_test_files(root: Path = ROOT) -> list[str]:
    """Русский комментарий: вернуть test-файлы в стабильном порядке."""

    tests = root / "tests"
    files = set(tests.rglob("test_*.py")) | set(tests.rglob("*_test.py"))
    return sorted(path.relative_to(root).as_posix() for path in files if path.is_file())


def collect_tests(env: dict[str, str] | None = None) -> list[str]:
    """Русский комментарий: собрать pytest node-id без выполнения тестов."""

    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q"],
        cwd=ROOT,
        env=env or _base_env(),
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    if result.returncode != 0:
        print(result.stdout, end="")
        raise SystemExit(result.returncode)
    return [line.strip() for line in result.stdout.splitlines() if line.startswith("tests/")]


def _chunks(items: list[str], size: int) -> list[list[str]]:
    """Русский комментарий: разбить список тестов на непустые чанки."""

    return [items[index : index + size] for index in range(0, len(items), max(size, 1))]


def _pytest_command(group: list[str], *, coverage: bool) -> list[str]:
    """Русский комментарий: собрать команду pytest для одного чанка."""

    command = [sys.executable, "-m", "pytest", "-q", *group]
    if os.environ.get("PYTEST_HARD_EXIT") == "1":
        # Русский комментарий: hard-exit plugin включается только вручную для
        # проблемных sandbox-прогонов; обычный CI получает стандартное завершение pytest.
        command = [sys.executable, "-m", "pytest", "-q", "-p", "scripts.pytest_hard_exit_plugin", *group]
    if coverage:
        # Русский комментарий: coverage должен сам записать .coverage data, поэтому
        # hard-exit plugin не подключаем в coverage-режиме.
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--cov=app",
            "--cov=scripts",
            "--cov-append",
            "--cov-report=",
            *group,
        ]
    return command


def run_one_chunk(group: list[str], *, index: int, total: int, coverage: bool, timeout_seconds: int, env: dict[str, str]) -> int:
    """Русский комментарий: выполнить один pytest-чанк и вернуть exit code."""

    print(f"[chunked-tests] chunk {index}/{total} items={len(group)} coverage={coverage}", flush=True)
    command = _pytest_command(group, coverage=coverage)
    # Windows timeout.exe лишь ждёт заданное число секунд и не запускает команду.
    if os.name == "nt":
        try:
            return subprocess.run(command, cwd=ROOT, env=env, timeout=timeout_seconds).returncode
        except subprocess.TimeoutExpired:
            error = f"[chunked-tests] chunk {index} timed out after {timeout_seconds}s"
            print(error, file=sys.stderr)
            return 124
    timeout_bin = shutil.which("timeout") if sys.platform.startswith("linux") else None
    if timeout_bin:
        # Русский комментарий: GNU timeout надёжнее в ограниченных sandbox/CI, где
        # pytest-процесс может зависнуть глубже event-loop cleanup и не вернуть управление.
        wrapped = [timeout_bin, "--kill-after=10", str(timeout_seconds), *command]
        result = subprocess.run(wrapped, cwd=ROOT, env=env, check=False)
        if result.returncode == 124:
            print(f"[chunked-tests] chunk {index} timed out after {timeout_seconds}s", file=sys.stderr)
        return int(result.returncode)

    process = subprocess.Popen(
        command,
        cwd=ROOT,
        env=env,
        start_new_session=True,
    )
    try:
        return int(process.wait(timeout=timeout_seconds))
    except subprocess.TimeoutExpired:
        print(f"[chunked-tests] chunk {index} timed out after {timeout_seconds}s; killing process group", file=sys.stderr)
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=10)
        except Exception:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except Exception:
                process.kill()
            process.wait(timeout=10)
        return 124


def run_chunks(*, chunk_size: int, coverage: bool = False, mode: str = "files", timeout_seconds: int = 240, retries: int | None = None) -> int:
    """Русский комментарий: выполнить все тесты чанками и вернуть общий exit code.

    В некоторых sandbox/CI окружениях тяжёлый pytest-процесс может получить
    SIGTERM без pytest-failure. Один безопасный повтор для того же чанка не
    скрывает реальные ошибки: если тест стабильно падает, второй запуск вернёт
    тот же код и validation остановится на конкретном файле.
    """

    env = _base_env()
    if coverage:
        # Русский комментарий: pytest-cov подключается явно, даже когда autoload выключен.
        env["PYTEST_PLUGINS"] = "pytest_asyncio.plugin,pytest_cov.plugin"
        (ROOT / ".coverage").unlink(missing_ok=True)
        (ROOT / "coverage.json").unlink(missing_ok=True)
    items = discover_test_files() if mode == "files" else collect_tests(env)
    if not items:
        print("[chunked-tests] no tests collected", file=sys.stderr)
        return 1
    groups = _chunks(items, chunk_size)
    retry_count = int(os.environ.get("PYTEST_CHUNK_RETRIES", "1")) if retries is None else max(0, retries)
    print(f"[chunked-tests] mode={mode} discovered={len(items)} chunks={len(groups)} retries={retry_count}", flush=True)
    for index, group in enumerate(groups, start=1):
        code = 1
        for attempt in range(retry_count + 1):
            code = run_one_chunk(group, index=index, total=len(groups), coverage=coverage, timeout_seconds=timeout_seconds, env=env)
            if code not in (-signal.SIGTERM, 128 + signal.SIGTERM):
                break
            if attempt < retry_count:
                print(f"[chunked-tests] retrying chunk {index} after exit code {code}", file=sys.stderr, flush=True)
        if code != 0:
            print(f"[chunked-tests] failed in chunk {index} with exit code {code}", file=sys.stderr)
            return code
    print("[chunked-tests] all chunks passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Русский комментарий: CLI-точка входа для local validation и coverage gate."""

    parser = argparse.ArgumentParser(description="Run pytest in chunks to keep memory bounded.")
    parser.add_argument("--chunk-size", type=int, default=int(os.environ.get("PYTEST_CHUNK_SIZE", "6")))
    parser.add_argument("--coverage", action="store_true")
    parser.add_argument("--mode", choices=("files", "nodes"), default=os.environ.get("PYTEST_CHUNK_MODE", "files"))
    parser.add_argument("--timeout", type=int, default=int(os.environ.get("PYTEST_CHUNK_TIMEOUT", "240")))
    parser.add_argument("--retries", type=int, default=int(os.environ.get("PYTEST_CHUNK_RETRIES", "1")))
    args = parser.parse_args(argv)
    return run_chunks(chunk_size=args.chunk_size, coverage=args.coverage, mode=args.mode, timeout_seconds=args.timeout, retries=args.retries)


if __name__ == "__main__":
    raise SystemExit(main())
