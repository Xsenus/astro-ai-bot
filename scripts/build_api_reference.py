#!/usr/bin/env python
"""Русский комментарий: строит статический справочник HTTP routes без импорта приложения.

Скрипт анализирует decorators `router.get/post/...` в `app/api/routes` и
`app/admin_panel/routes*.py`. Такой подход не требует Docker, DB-драйвера или
FastAPI runtime, поэтому подходит для локального quality gate и документации.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
JSON_PATH = DOCS / "api_reference.json"
MD_PATH = DOCS / "API_REFERENCE.md"
ROUTE_FILES = (
    *sorted((ROOT / "app" / "api" / "routes").glob("*.py")),
    *sorted((ROOT / "app" / "admin_panel").glob("routes*.py")),
)
METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}


@dataclass(frozen=True)
class RouteRecord:
    """Русский комментарий: одна найденная route-декорация."""

    file: str
    function: str
    method: str
    path: str
    line: int

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализовать route record для JSON."""

        return {
            "file": self.file,
            "function": self.function,
            "method": self.method,
            "path": self.path,
            "line": self.line,
        }


def _literal_path(call: ast.Call) -> str | None:
    """Русский комментарий: извлечь строковый path из первого аргумента decorator call."""

    if not call.args:
        return None
    first = call.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return None


def _decorator_method(decorator: ast.expr) -> tuple[str, str] | None:
    """Русский комментарий: распознать `router.get('/path')` decorator."""

    if not isinstance(decorator, ast.Call):
        return None
    func = decorator.func
    if not isinstance(func, ast.Attribute) or func.attr.lower() not in METHODS:
        return None
    path = _literal_path(decorator)
    if path is None:
        return None
    return func.attr.upper(), path


def extract_routes_from_file(path: Path) -> list[RouteRecord]:
    """Русский комментарий: извлечь HTTP routes из одного Python-файла."""

    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    records: list[RouteRecord] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            method_path = _decorator_method(decorator)
            if method_path is None:
                continue
            method, route_path = method_path
            records.append(
                RouteRecord(
                    file=path.relative_to(ROOT).as_posix(),
                    function=node.name,
                    method=method,
                    path=route_path,
                    line=node.lineno,
                )
            )
    return sorted(records, key=lambda item: (item.file, item.path, item.method, item.function))


def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать полный payload API-reference."""

    routes: list[RouteRecord] = []
    for path in ROUTE_FILES:
        if path.exists():
            routes.extend(extract_routes_from_file(path))
    return {
        "schema_version": 1,
        "stage": "7.15",
        "route_count": len(routes),
        "files_scanned": [
            path.relative_to(ROOT).as_posix() for path in ROUTE_FILES if path.exists()
        ],
        "routes": [route.to_dict() for route in routes],
    }


def render_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: отрисовать route table в Markdown."""

    lines = [
        "# API reference",
        "",
        "Обработчики из `app/api/routes/*.py` и `app/admin_panel/routes*.py`.",
        "Он не заменяет OpenAPI schema runtime, но помогает ревьюировать endpoints без Docker/DB.",
        "",
        "```text",
        f"routes: {payload['route_count']}",
        "```",
        "",
        "| Method | Path | Function | File |",
        "|---|---|---|---|",
    ]
    for route in payload["routes"]:
        lines.append(f"| `{route['method']}` | `{route['path']}` | `{route['function']}` | `{route['file']}:{route['line']}` |")
    lines.extend(["", "## Проверка", "", "```bash", "python scripts/build_api_reference.py --check", "```", ""])
    return "\n".join(lines)


def write_outputs(payload: dict[str, Any]) -> None:
    """Русский комментарий: записать JSON и Markdown справочник."""

    DOCS.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    MD_PATH.write_text(render_markdown(payload), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Русский комментарий: CLI entrypoint для API reference."""

    parser = argparse.ArgumentParser(description="Build/check static API reference.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    payload = build_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    markdown = render_markdown(payload)
    if args.check:
        if payload["route_count"] <= 0:
            print("[api-reference] no routes found", file=sys.stderr)
            return 1
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded:
            print(f"[api-reference] {JSON_PATH} is out of sync", file=sys.stderr)
            return 1
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            print(f"[api-reference] {MD_PATH} is out of sync", file=sys.stderr)
            return 1
        print(f"[api-reference] in sync: routes={payload['route_count']}")
        return 0
    write_outputs(payload)
    print(f"[api-reference] generated: routes={payload['route_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
