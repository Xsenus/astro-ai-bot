#!/usr/bin/env python
"""Русский комментарий: CLI-проверка golden-matrix локальных ответов ASTRO AI.

Скрипт запускает набор репрезентативных обращений через `AnswerMatrixService` и
падает, если ответ пустой, неожиданно использован AI или отсутствует ожидаемый
операционный шаг. Live API не вызываются.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.analysis.answer_matrix import AnswerMatrixService


async def _run() -> dict[str, object]:
    """Русский комментарий: выполнить матрицу и вернуть JSON-ready payload."""

    return (await AnswerMatrixService().run()).to_dict()


def main() -> int:
    """Русский комментарий: точка входа для validate_local и ручной диагностики."""

    parser = argparse.ArgumentParser(description="Run ASTRO answer golden matrix.")
    parser.add_argument("--check", action="store_true", help="fail if any golden case fails")
    parser.add_argument("--json", action="store_true", help="print full JSON payload")
    args = parser.parse_args()
    payload = asyncio.run(_run())
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"[answer-matrix] total={payload['total']} passed={payload['passed']} failed={payload['failed']}")
        for item in payload["results"]:  # type: ignore[index]
            status = "OK" if item["ok"] else "FAIL"
            print(f"[{status}] {item['case']['code']} source={item['plan']['source']} ai_used={item['plan']['ai_used']} next={item['plan']['next_step']['code']}")
    return 1 if args.check and not payload["ok"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
