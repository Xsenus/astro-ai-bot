"""Русский комментарий: быстрые quality gates Stage 7.11 без subprocess.

Полные CLI-gates запускаются из `validate_local.sh`. Этот тест проверяет
импортируемость и компактные smoke-функции, чтобы pytest не оставлял дочерние
процессы в ограниченной sandbox-среде.
"""

from __future__ import annotations

import asyncio

from app.services.analysis.answer_matrix import AnswerMatrixService, DEFAULT_ANSWER_MATRIX_CASES
from scripts.analysis_eval_suite import EvalCase, run_eval
from scripts.build_answer_matrix import build_payload
from scripts.catalog_quality_audit import audit_catalog


def test_stage711_quality_gates_smoke_without_live_api() -> None:
    """Русский комментарий: компактная проверка gates подтверждает offline-first контур."""

    matrix_summary = asyncio.run(AnswerMatrixService().run(DEFAULT_ANSWER_MATRIX_CASES[:3]))
    eval_results = asyncio.run(run_eval([EvalCase("payment", "Оплатил, но отчёт не пришёл", ("payment", "оплат"))]))
    scenario_payload = build_payload(sample_limit=2)
    catalog_result = audit_catalog(min_messages=14000, min_intents=14000)

    assert matrix_summary.ok
    assert all(item["ok"] for item in eval_results)
    assert scenario_payload["passed"] is True
    assert catalog_result.passed is True
