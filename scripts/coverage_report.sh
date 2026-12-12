#!/usr/bin/env bash
# Русский комментарий: строит строгий coverage-отчёт через chunked pytest-cov.
# Русский комментарий: чанки не меняют смысл проверки — выполняются все тесты,
# но память очищается между процессами, что важно для большой локальной БД ответов.
set -euo pipefail
cd "$(dirname "$0")/.."

FAIL_UNDER="${COVERAGE_FAIL_UNDER:-90}"
# При сборе покрытия проверка каталога может занять почти 240 с на один тест.
# Для группы из шести файлов выделяем по 240 с на файл. Явный таймаут приоритетен.
if [[ "${PYTEST_CHUNK_MODE:-files}" == files && -z "${PYTEST_CHUNK_TIMEOUT:-}" ]]; then
  files="${PYTEST_CHUNK_SIZE:-6}"
  if [[ "$files" =~ ^[1-9][0-9]*$ ]]; then
    export PYTEST_CHUNK_TIMEOUT=$((240 * files))
  fi
fi
python scripts/run_tests_chunked.py --coverage
python -m coverage json -o coverage.json >/dev/null
python -m coverage report -m --fail-under="$FAIL_UNDER"
python - "$FAIL_UNDER" <<'PYCODE'
"""Русский комментарий: печатает итоговый процент coverage в компактном виде."""
from __future__ import annotations

import json
import sys
from pathlib import Path

payload = json.loads(Path("coverage.json").read_text(encoding="utf-8"))
total = payload["totals"]["percent_covered"]
print(f"[coverage] total={total:.2f}% fail-under={sys.argv[1]}")
PYCODE
