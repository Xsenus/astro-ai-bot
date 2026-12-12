#!/usr/bin/env python
"""Русский комментарий: CLI quality gate для полноты локального каталога ответов."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.analysis.catalog_audit import ResponseCatalogAuditService


def main() -> int:
    """Русский комментарий: запускает аудит каталога и печатает машинно-читаемый отчёт."""

    report = ResponseCatalogAuditService().audit()
    payload = report.to_dict()
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    if not report.is_ready:
        return 1
    print("[response-catalog-audit] passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
