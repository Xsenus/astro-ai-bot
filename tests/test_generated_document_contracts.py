"""Контракты генераторов документации, файловых проверок и API."""

import json
import sys
from importlib import import_module
from inspect import iscoroutinefunction
from unittest.mock import AsyncMock, Mock

import pytest

from scripts import build_api_reference, build_code_reference, documentation_completeness_audit

GENERATORS = (
    "analysis_contract_suite",
    "analysis_readiness_report",
    "analysis_trace_demo",
    "answer_quality_audit",
    "build_ai_mode_matrix",
    "build_ai_redaction_examples",
    "build_ai_toggle_comparison",
    "build_answer_matrix",
    "build_answer_trace_examples",
    "build_api_reference",
    "build_incident_playbook",
    "build_response_database_completeness",
    "build_system_quality_manifest",
    "build_test_coverage_matrix",
    "documentation_audit",
    "documentation_completeness_audit",
    "dynamic_answer_demo",
    "project_qa_manifest",
)


def check_status(script):
    """Поддерживает генераторы, сигнализирующие об ошибке кодом или SystemExit."""
    try:
        return script.main()
    except SystemExit as exc:
        assert exc.code not in (None, 0, 2)
        return 1


@pytest.mark.parametrize("name", GENERATORS)
def test_generator_rejects_drift_without_changing_files(name, tmp_path, monkeypatch):
    """Проверяет каждый файл отдельно и сохраняет оба файла без изменений при ошибке."""
    module = import_module(f"scripts.{name}")
    keys = (
        ("OUTPUT_JSON", "OUTPUT_MD") if hasattr(module, "OUTPUT_JSON") else ("JSON_PATH", "MD_PATH")
    )
    reference = getattr(module, keys[0])
    paths = []
    for key in keys:
        target = tmp_path / getattr(module, key).name
        paths.append(target)
        monkeypatch.setattr(module, key, target)

    # Полный обход каталога для тяжёлых отчётов выполняет validate_local.sh.
    # Здесь проверяем отдельно сериализацию и независимость двух проверок --check.
    generator = {
        "documentation_completeness_audit": "build_audit",
        "build_test_coverage_matrix": "build_matrix",
    }.get(name, "build_payload")
    build = getattr(module, generator)
    mock = AsyncMock if iscoroutinefunction(build) else Mock
    if name in {
        "analysis_contract_suite",
        "analysis_readiness_report",
        "analysis_trace_demo",
        "answer_quality_audit",
        "build_ai_toggle_comparison",
        "build_answer_trace_examples",
        "build_response_database_completeness",
        "build_system_quality_manifest",
        "dynamic_answer_demo",
        "project_qa_manifest",
    }:
        saved = json.loads(reference.read_text(encoding="utf-8"))
        monkeypatch.setattr(module, generator, mock(return_value=saved))
    monkeypatch.setattr(sys, "argv", [name])
    assert module.main() == 0
    payload = json.loads(paths[0].read_text(encoding="utf-8"))
    assert payload and paths[1].read_text(encoding="utf-8").strip().startswith("#")
    assert payload.get("passed", True)
    monkeypatch.setattr(module, generator, mock(return_value=payload))
    monkeypatch.setattr(sys, "argv", [name, "--check"])
    assert module.main() == 0
    for target in paths:
        pristine = target.read_bytes()
        target.write_bytes(pristine + b"\nchanged")
        before = [p.read_bytes() for p in paths]
        assert check_status(module) == 1
        assert [p.read_bytes() for p in paths] == before
        target.write_bytes(pristine)
    assert module.main() == 0


def test_bad_documentation_lists_missing_invalid_and_unindexed_files(tmp_path, monkeypatch):
    """Различает испорченный обязательный JSON, забытый документ и отсутствующие файлы."""
    audit = documentation_completeness_audit
    monkeypatch.setattr(audit, "DOCS", tmp_path)
    required, missing = audit.CRITICAL_JSON[:2]
    (tmp_path / required).write_text("{", encoding="utf-8")
    (tmp_path / "empty.md").touch()
    (tmp_path / "forgotten.md").write_text("Пример", encoding="utf-8")
    result = audit.build_audit()
    failures = {item["path"] for item in result["findings"] if item["severity"] == "error"}
    assert {f"docs/{required}", f"docs/{missing}", "docs/empty.md"} <= failures
    assert any(item["path"] == "docs/forgotten.md" for item in result["findings"])


def test_generated_reference_is_reproducible(tmp_path, monkeypatch):
    """Сравнивает номера строк, имена и описания после изменения маленького модуля."""
    source = tmp_path / "feature.py"
    source.write_text(
        '"""Пример модуля."""\n\ndef cost():\n    """Цена | тариф."""\n    return 1\n',
        encoding="utf-8",
    )
    target = tmp_path / "index.md"
    monkeypatch.setattr(build_code_reference, "ROOT", tmp_path)
    monkeypatch.setattr(build_code_reference, "SOURCE_ROOTS", (tmp_path,))
    args = ["index", "--path", str(target)]
    monkeypatch.setattr(sys, "argv", args)
    assert build_code_reference.main() == 0
    assert "cost" in target.read_text(encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [*args, "--check"])
    assert build_code_reference.main() == 0
    source.write_text('"""Пример."""', encoding="utf-8")
    assert check_status(build_code_reference) == 1


def test_split_routes_are_unique_and_documented():
    """Сверяет реальные маршруты трёх интерфейсов со статическим индексом, включая скрытые."""
    from app.main import create_app

    routes = create_app().routes
    records = build_api_reference.build_payload()["routes"]
    for prefix, fragment in (
        ("/admin", "app/admin_panel/routes"),
        ("/shop", "app/api/routes/web_shop"),
        ("/miniapp", "app/api/routes/miniapp"),
    ):
        entries = [
            (method, route.path[len(prefix) :], route.name)
            for route in routes
            if route.path == prefix or route.path.startswith(prefix + "/")
            for method in route.methods
        ]
        assert entries
        assert len({row[:2] for row in entries}) == len(entries)
        indexed = [
            (r["method"], r["path"], r["function"])
            for r in records
            if r["file"].startswith(fragment)
        ]
        assert sorted(indexed) == sorted(entries)
