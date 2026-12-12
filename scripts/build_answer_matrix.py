#!/usr/bin/env python
"""Русский комментарий: генерирует документацию сценарной матрицы ответов.

Скрипт не вызывает внешние API. Он строит локальную матрицу из
`AnswerScenarioMatrixService`, сохраняет машинно-читаемый JSON и человекочитаемый
Markdown, а в режиме `--check` падает, если документы не синхронизированы.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.analysis.scenario_matrix import AnswerScenarioMatrixService

JSON_PATH = Path("docs/answer_scenario_matrix.json")
MD_PATH = Path("docs/ANSWER_SCENARIO_MATRIX.md")


def build_payload(sample_limit: int = 48) -> dict[str, object]:
    """Русский комментарий: собрать payload с полным счётчиком и компактными примерами."""

    service = AnswerScenarioMatrixService()
    report = service.audit_matrix()
    sample = service.build_matrix(limit=sample_limit)
    payload = report.to_dict()
    payload["sample_limit"] = sample_limit
    payload["sample_scenarios"] = [scenario.to_dict() for scenario in sample]
    return payload


def render_markdown(payload: dict[str, object]) -> str:
    """Русский комментарий: превратить payload матрицы в обзорный Markdown."""

    lines = [
        "# Матрица готовых сценариев ответа ASTRO AI",
        "",
        "Документ генерируется командой `python scripts/build_answer_matrix.py`.",
        "Матрица не использует OpenAI, Telegram API или платёжные API; она описывает локальные сценарии ответа.",
        "",
        "## Сводка",
        "",
        f"- Сценариев в полной матрице: `{payload['scenario_count']}`",
        f"- Продуктов: `{payload['product_count']}`",
        f"- Каналов: `{payload['channel_count']}`",
        f"- Семейств intent: `{payload['intent_family_count']}`",
        f"- AI-политик: `{payload['ai_policy_count']}`",
        f"- Проверка осей: `{'passed' if payload['passed'] else 'failed'}`",
        "",
        "## Как читать матрицу",
        "",
        "Каждый сценарий содержит `scenario_id`, канал, продукт, семейство intent, статусы заказа/платежа/отчёта, AI-политику, ключ ответа и безопасные действия UI. Даже если `hybrid_allowed`, сценарий не требует OpenAI сам по себе: `openai_required=false`.",
        "",
        "## Примеры сценариев",
        "",
    ]
    for item in payload.get("sample_scenarios", [])[:20]:
        assert isinstance(item, dict)
        lines.extend(
            [
                f"### `{item['scenario_id']}`",
                "",
                f"- response_key: `{item['response_key']}`",
                f"- actions: `{', '.join(item['ui_actions'])}`",
                f"- human_required: `{item['human_required']}`",
                "- ai_used: `false`",
                "",
                str(item["text"]),
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    """Русский комментарий: CLI entrypoint для генерации и проверки матрицы."""

    parser = argparse.ArgumentParser(description="Build/check local answer scenario matrix docs.")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--sample-limit", type=int, default=48)
    args = parser.parse_args()

    payload = build_payload(sample_limit=args.sample_limit)
    encoded_json = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    encoded_md = render_markdown(payload)

    if args.check:
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded_json:
            raise SystemExit("docs/answer_scenario_matrix.json is out of sync. Run: python scripts/build_answer_matrix.py")
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != encoded_md:
            raise SystemExit("docs/ANSWER_SCENARIO_MATRIX.md is out of sync. Run: python scripts/build_answer_matrix.py")
        print(f"[answer-matrix] in sync: scenarios={payload['scenario_count']}")
        return 0

    JSON_PATH.write_text(encoded_json, encoding="utf-8")
    MD_PATH.write_text(encoded_md, encoding="utf-8")
    print(f"[answer-matrix] generated scenarios={payload['scenario_count']} sample={args.sample_limit}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
