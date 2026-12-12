#!/usr/bin/env python
"""Русский комментарий: генерирует документацию по режимам AI/offline анализа.

Скрипт не вызывает OpenAI. Он только прогоняет локальный decision engine по
обязательным сценариям и сохраняет JSON/Markdown, чтобы оператор видел, где
система обязана работать без внешнего AI.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.analysis.ai_mode_matrix import AIModeMatrixService

JSON_PATH = ROOT / "docs" / "ai_mode_matrix.json"
MD_PATH = ROOT / "docs" / "AI_MODE_ANALYSIS_MATRIX.md"


def build_payload() -> dict[str, object]:
    """Русский комментарий: собрать payload матрицы из локального сервиса."""

    rows = AIModeMatrixService().assert_all_passed()
    return {
        "schema_version": 1,
        "case_count": len(rows),
        "all_passed": all(row["passed"] for row in rows),
        "rows": rows,
    }


def build_markdown(payload: dict[str, object]) -> str:
    """Русский комментарий: сделать человекочитаемый Markdown для docs."""

    rows = payload["rows"]
    lines = [
        "# Матрица режимов AI / offline анализа",
        "",
        "Документ генерируется командой `python scripts/build_ai_mode_matrix.py`.",
        "Матрица не делает сетевых вызовов и проверяет, что OpenAI нужен только в явно разрешённых случаях.",
        "",
        f"Всего сценариев: {payload['case_count']}.",
        f"Все сценарии пройдены: {payload['all_passed']}.",
        "",
        "| case | продукт | операция | provider | policy | live AI | внешний AI | источник | причины |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:  # type: ignore[assignment]
        decision = row["decision"]
        reasons = ", ".join(decision["reason_codes"])
        lines.append(
            "| {case_id} | {product_code} | {operation} | {provider_name} | {call_policy} | {allow_live_ai_calls} | {actual_external_ai} | {actual_source} | {reasons} |".format(
                **row,
                reasons=reasons,
            )
        )
    lines.extend(
        [
            "",
            "## Контракт",
            "",
            "- `cache_hit`, `resend`, `status_check` и `pdf_rerender` никогда не запускают внешний AI.",
            "- `hybrid` разрешает внешний AI только для allowlist-продуктов, сейчас это `vip_all_reports`.",
            "- `ALLOW_LIVE_AI_CALLS=false` всегда переводит генерацию в локальный шаблон.",
            "- `failed_quality_check` не повторяется автоматически; нужен admin regenerate или поддержка.",
        ]
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Русский комментарий: CLI entrypoint для генерации или проверки матрицы."""

    parser = argparse.ArgumentParser(description="Build/check AI mode matrix docs.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    payload = build_payload()
    json_text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    markdown_text = build_markdown(payload)
    if args.check:
        if JSON_PATH.read_text(encoding="utf-8") != json_text or MD_PATH.read_text(encoding="utf-8") != markdown_text:
            raise SystemExit("AI mode matrix docs are out of sync. Run: python scripts/build_ai_mode_matrix.py")
        print(f"[ai-mode-matrix] in sync: cases={payload['case_count']}")
        return 0
    JSON_PATH.write_text(json_text, encoding="utf-8")
    MD_PATH.write_text(markdown_text, encoding="utf-8")
    print(f"[ai-mode-matrix] generated: cases={payload['case_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
