#!/usr/bin/env python
"""Русский комментарий: собирает статический QA-манифест проекта ASTRO AI.

Манифест не заменяет pytest или Docker staging-check. Он быстро фиксирует, какие
артефакты качества присутствуют: количество тестов, docs, Python-файлов с русскими
описаниями, размер локальной базы ответов и наличие матриц анализа.
Доступность Docker проверяет preflight. Скрипт не вызывает внешние API.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DOCS = ROOT / "docs"
JSON_PATH = DOCS / "project_qa_manifest.json"
MD_PATH = DOCS / "PROJECT_QA_MANIFEST.md"
REQUIRED_DOCS = (
    "AI_COST_MINIMIZATION.md",
    "AI_DECISION_ENGINE.md",
    "ANSWER_QUALITY_AND_SAFETY.md",
    "ANSWER_TRACE_EXAMPLES.md",
    "DOCUMENTATION_INDEX.md",
    "LOCAL_RESPONSE_DATABASE_EXPANSION.md",
    "PROJECT_QA_MANIFEST.md",
    "RESPONSE_CATALOG.md",
    "TESTING_AND_QUALITY_GATES.md",
)


def _load_json(path: Path) -> dict[str, Any]:
    """Русский комментарий: безопасно загрузить JSON или вернуть пустой dict."""

    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _count_tests() -> dict[str, int]:
    """Русский комментарий: посчитать тестовые функции через AST без запуска pytest."""

    from scripts.run_tests_chunked import discover_test_files

    files = [ROOT / name for name in discover_test_files(ROOT)]
    count = 0
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                count += 1
    return {"test_files": len(files), "test_functions": count}


def _count_python_files() -> int:
    """Русский комментарий: посчитать Python-файлы, которые входят в comment audit."""

    roots = [ROOT / "app", ROOT / "scripts", ROOT / "tests", ROOT / "migrations"]
    return sum(1 for root in roots for _path in root.rglob("*.py"))


def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать QA-метрики из локальных файлов проекта."""

    catalog = _load_json(DOCS / "response_catalog.json")
    answer_matrix = _load_json(DOCS / "answer_scenario_matrix.json")
    ai_mode = _load_json(DOCS / "ai_mode_matrix.json")
    readiness = _load_json(DOCS / "analysis_readiness_report.json")
    answer_quality = _load_json(DOCS / "answer_quality_audit.json")
    trace_examples = _load_json(DOCS / "answer_trace_examples.json")
    docs_files = sorted(path.name for path in DOCS.glob("*.md"))
    missing_docs = [name for name in REQUIRED_DOCS if not (DOCS / name).exists()]
    tests = _count_tests()
    payload = {
        "schema_version": 1,
        "stage": "7.16",
        "python_files": _count_python_files(),
        "docs_markdown_files": len(docs_files),
        "required_docs_missing": missing_docs,
        "tests": tests,
        "response_catalog": {
            "messages": int(catalog.get("message_count") or 0),
            "intents": int(catalog.get("intent_count") or 0),
            "patterns": int(catalog.get("pattern_count") or 0),
        },
        "answer_scenario_matrix": {
            "scenarios": int(answer_matrix.get("scenario_count") or answer_matrix.get("total_scenarios") or 0),
        },
        "ai_mode_matrix": {
            "cases": int(ai_mode.get("case_count") or len(ai_mode.get("cases") or [])),
            "passed": bool(ai_mode.get("passed", True)),
        },
        "analysis_readiness": {
            "passed": bool(readiness.get("passed")),
            "openai_required_for_core_flows": bool(readiness.get("openai_required_for_core_flows")),
        },
        "answer_quality": {
            "passed": bool(answer_quality.get("passed", True)),
            "issues": int(answer_quality.get("issue_count") or len(answer_quality.get("issues") or [])),
        },
        "answer_trace_examples": {
            "examples": int(trace_examples.get("example_count") or 0),
            "all_ai_free": bool(trace_examples.get("all_ai_free")),
        },
        "status": {
            "local_quality_artifacts_present": not missing_docs,
            "docker_validation_passed": False,
            "staging_ready": False,
            "production_ready": False,
        },
        "docs_files": docs_files,
    }
    payload["passed"] = bool(
        not missing_docs
        and payload["response_catalog"]["messages"] >= 50000
        and payload["response_catalog"]["intents"] >= 50000
        and tests["test_functions"] >= 360
        and payload["answer_trace_examples"]["all_ai_free"]
        and payload["analysis_readiness"]["openai_required_for_core_flows"] is False
    )
    return payload


def build_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: собрать человекочитаемый QA-манифест."""

    catalog = payload["response_catalog"]
    tests = payload["tests"]
    lines = [
        "# Project QA manifest",
        "",
        "Этот документ фиксирует статические метрики качества проекта. Он не присваивает staging-ready: Docker validation остаётся отдельным обязательным шагом.",
        "",
        f"- Stage: `{payload.get('stage')}`",
        f"- Python files: `{payload.get('python_files')}`",
        f"- Markdown docs: `{payload.get('docs_markdown_files')}`",
        f"- Test files: `{tests.get('test_files')}`",
        f"- Test functions: `{tests.get('test_functions')}`",
        f"- Response messages: `{catalog.get('messages')}`",
        f"- Intent rules: `{catalog.get('intents')}`",
        f"- Regex patterns: `{catalog.get('patterns')}`",
        "- Доступность Docker проверяет `scripts/preflight.sh --docker` в целевой среде.",
        f"- Manifest passed: `{str(payload.get('passed')).lower()}`",
        "",
        "## Status",
        "",
    ]
    for key, value in payload.get("status", {}).items():
        lines.append(f"- `{key}`: `{str(value).lower()}`")
    lines.extend(["", "## Required docs", ""])
    missing = payload.get("required_docs_missing") or []
    if missing:
        for name in missing:
            lines.append(f"- missing: `{name}`")
    else:
        lines.append("Все обязательные документы присутствуют.")
    lines.extend(["", "## Проверка", "", "```bash", "python scripts/project_qa_manifest.py --check", "```", ""])
    return "\n".join(lines)


def write_outputs(payload: dict[str, Any]) -> None:
    """Русский комментарий: записать JSON и Markdown QA-манифест."""

    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    MD_PATH.write_text(build_markdown(payload), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Русский комментарий: CLI entrypoint для генерации/проверки QA-манифеста."""

    parser = argparse.ArgumentParser(description="Build/check ASTRO AI QA manifest.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    payload = build_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    markdown = build_markdown(payload)
    if args.check:
        if not payload.get("passed"):
            print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded:
            print(f"[qa-manifest] {JSON_PATH} is out of sync", file=sys.stderr)
            return 1
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            print(f"[qa-manifest] {MD_PATH} is out of sync", file=sys.stderr)
            return 1
        print(f"[qa-manifest] in sync: tests={payload['tests']['test_functions']} messages={payload['response_catalog']['messages']}")
        return 0
    write_outputs(payload)
    print(f"[qa-manifest] generated: passed={payload['passed']} messages={payload['response_catalog']['messages']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
