#!/usr/bin/env python
"""Русский комментарий: модуль `scripts/export_response_catalog.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.content.response_catalog import ResponseCatalog


def main() -> int:
    """Русский комментарий: функция `main` в `scripts/export_response_catalog.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    parser = argparse.ArgumentParser(description="Export/check the local response catalog JSON.")
    parser.add_argument("--check", action="store_true", help="fail if docs/response_catalog.json is not in sync")
    parser.add_argument("--path", default="docs/response_catalog.json")
    args = parser.parse_args()

    path = Path(args.path)
    catalog = ResponseCatalog.load(path if path.exists() else None)
    payload = catalog.export_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
    if args.check:
        if not path.exists():
            raise SystemExit(f"{path} does not exist")
        current = path.read_text(encoding="utf-8")
        if current != encoded:
            raise SystemExit(f"{path} is out of sync. Run: python scripts/export_response_catalog.py")
        print(f"[response-catalog] {path} is in sync")
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(encoded, encoding="utf-8")
    print(f"[response-catalog] exported {payload['message_count']} messages, {payload['intent_count']} intents to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
