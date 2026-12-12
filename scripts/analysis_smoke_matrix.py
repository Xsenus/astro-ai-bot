#!/usr/bin/env python
"""Русский комментарий: smoke-matrix для offline-first анализа ASTRO AI.

Скрипт прогоняет типовые пользовательские фразы через AnswerOrchestrator и
ScenarioPlanner. Он нужен, чтобы быстро подтвердить: известные обращения
закрываются локальной базой, неизвестные не уходят в OpenAI, а пользователь
получает безопасный следующий шаг.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.analysis.answer_orchestrator import AnswerRequest
from app.services.analysis.scenario_planner import ScenarioPlanner


@dataclass(frozen=True)
class MatrixCase:
    """Русский комментарий: один проверочный сценарий для локального анализа."""

    code: str
    text: str
    expected_intent_part: str | None = None
    must_not_use_ai: bool = True
    expect_support: bool | None = None


DEFAULT_CASES: tuple[MatrixCase, ...] = (
    MatrixCase("payment_pending", "Оплатил, но отчёт не пришёл", "payment"),
    MatrixCase("payment_duplicate", "Деньги списали два раза", "payment"),
    MatrixCase("report_resend", "Пришли мой PDF ещё раз", "report"),
    MatrixCase("privacy_delete", "Удалите мои персональные данные", "privacy"),
    MatrixCase("ai_cost", "Как минимизировать расходы OpenAI?", "ai"),
    MatrixCase("astro_ascendant", "Что такое асцендент?", None),
    MatrixCase("unknown_safe", "абракадабра без смысла 12345", "unknown", expect_support=True),
)


async def run_matrix(cases: tuple[MatrixCase, ...] = DEFAULT_CASES) -> list[dict[str, Any]]:
    """Русский комментарий: выполнить матрицу и вернуть результаты без секретов."""

    planner = ScenarioPlanner()
    results: list[dict[str, Any]] = []
    for case in cases:
        plan = await planner.plan_for_request(
            AnswerRequest(
                text=case.text,
                context={"conversation_stage": "analysis_smoke_matrix"},
                allow_external_ai=False,
            )
        )
        payload = plan.to_dict()
        payload["case"] = asdict(case)
        payload["ok"] = _case_ok(case, payload)
        results.append(payload)
    return results


def _case_ok(case: MatrixCase, payload: dict[str, Any]) -> bool:
    """Русский комментарий: проверить результат кейса без обращения к сети."""

    metadata = payload.get("safe_metadata") or {}
    intent = str(metadata.get("intent") or "") or str(payload.get("next_step", {}).get("safe_metadata", {}).get("intent") or "")
    audit_text = " ".join(str(item) for item in payload.get("audit_tags") or [])
    if case.must_not_use_ai and payload.get("ai_used"):
        return False
    if case.expected_intent_part and case.expected_intent_part not in intent and case.expected_intent_part not in audit_text:
        return False
    if case.expect_support is not None and bool(payload.get("needs_human_support")) != case.expect_support:
        return False
    return bool(str(payload.get("primary_text") or "").strip())


def main() -> int:
    """Русский комментарий: CLI entrypoint для локальной matrix-проверки."""

    parser = argparse.ArgumentParser(description="Run offline-first analysis smoke matrix")
    parser.add_argument("--check", action="store_true", help="fail if any matrix case is not ok")
    parser.add_argument("--json", action="store_true", help="print JSON instead of compact text")
    args = parser.parse_args()
    results = asyncio.run(run_matrix())
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for item in results:
            status = "OK" if item["ok"] else "FAIL"
            print(f"[{status}] {item['case']['code']}: source={item['source']} ai_used={item['ai_used']} next={item['next_step']['code']}")
    if args.check and not all(item["ok"] for item in results):
        raise SystemExit(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
