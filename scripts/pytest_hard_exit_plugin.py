"""Русский комментарий: pytest-плагин для быстрого завершения chunked test process.

В ограниченной sandbox/CI среде pytest иногда печатает `passed`, но процесс ещё
долго висит на cleanup тяжёлых event-loop/cache объектов и попадает под SIGKILL.
Этот плагин используется только `scripts/run_tests_chunked.py` без coverage: после
terminal summary он аккуратно flush-ит stdout/stderr и завершает дочерний pytest
процесс с тем же exit code. Для обычного `pytest` и coverage gate плагин не нужен.
"""

from __future__ import annotations

import os
import sys
from typing import Any


def pytest_terminal_summary(terminalreporter: Any, exitstatus: int, config: Any) -> None:
    """Русский комментарий: завершить дочерний pytest-процесс сразу после summary."""

    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(int(exitstatus))
