#!/usr/bin/env python
"""Русский комментарий: совместимый wrapper для старого имени chunked pytest runner.

Некоторые документы и проверки могут ссылаться на прежнее имя
`run_pytest_chunks.py`. Основная реализация находится в `run_tests_chunked.py`,
а этот файл добавляет корень проекта в `sys.path` и делегирует вызов.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.run_tests_chunked import main


if __name__ == "__main__":
    raise SystemExit(main())
