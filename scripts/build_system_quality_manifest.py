#!/usr/bin/env python
"""Русский комментарий: генерирует Stage 7.14 system quality manifest.

Скрипт создаёт JSON и Markdown-отчёт, связывающий тесты, комментарии,
документацию, локальную базу ответов и offline/online analysis readiness. Он не
выполняет Docker validation и не вызывает live API.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.analysis.system_quality_manifest import SystemQualityManifestService

JSON_PATH = ROOT / "docs" / "system_quality_manifest.json"
MD_PATH = ROOT / "docs" / "SYSTEM_QUALITY_MANIFEST.md"


async def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать manifest payload через сервис приложения."""

    return (await SystemQualityManifestService(root=ROOT).build_manifest()).to_dict()


def build_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: превратить manifest в читаемый Markdown без секретов."""

    lines = [
        "# System Quality Manifest",
        "",
        "Русский комментарий: этот документ фиксирует проверяемое состояние качества ASTRO AI без live API-вызовов.",
        "",
        "## Сводка",
        "",
        f"- stage: `{payload['stage']}`",
        f"- python_files: `{payload['python_files']}`",
        f"- test_files: `{payload['test_files']}`",
        f"- docs_files: `{payload['docs_files']}`",
        f"- catalog_messages: `{payload['catalog_messages']}`",
        f"- catalog_intents: `{payload['catalog_intents']}`",
        f"- catalog_patterns: `{payload['catalog_patterns']}`",
        f"- analysis_readiness_passed: `{payload['analysis_readiness_passed']}`",
        f"- openai_required_for_core_flows: `{payload['openai_required_for_core_flows']}`",
        f"- live_telegram_enabled: `{payload['live_telegram_enabled']}`",
        f"- live_payments_enabled: `{payload['live_payments_enabled']}`",
        f"- live_openai_enabled: `{payload['live_openai_enabled']}`",
        f"- docker_validation_passed: `{payload['docker_validation_passed']}`",
        f"- staging_ready: `{payload['staging_ready']}`",
        f"- production_ready: `{payload['production_ready']}`",
        "",
        "## Quality gates",
        "",
    ]
    for gate in payload["quality_gates"]:
        scope = "staging" if gate["required_for_staging"] else "local"
        lines.append(f"- `{gate['code']}` ({scope}): `{gate['command']}` — {gate['purpose']}")
    lines.extend(["", "## Traceability", ""])
    for trace in payload["requirement_traces"]:
        lines.append(f"### {trace['requirement']}")
        lines.append(f"- status: `{trace['status']}`")
        lines.append("- evidence: " + ", ".join(f"`{item}`" for item in trace["evidence"]))
        if trace["limitations"]:
            lines.append("- limitations: " + "; ".join(trace["limitations"]))
        lines.append("")
    lines.extend(["## Ключевые документы", ""])
    for doc in payload["docs_index"]:
        lines.append(f"- `{doc}`")
    lines.append("")
    return "\n".join(lines)


async def main_async() -> int:
    """Русский комментарий: CLI entrypoint с режимом генерации и check."""

    parser = argparse.ArgumentParser(description="Build/check system quality manifest docs.")
    parser.add_argument("--check", action="store_true", help="fail if generated docs are out of sync")
    args = parser.parse_args()

    payload = await build_payload()
    encoded_json = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    markdown = build_markdown(payload)
    if args.check:
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded_json:
            raise SystemExit("docs/system_quality_manifest.json is out of sync. Run: python scripts/build_system_quality_manifest.py")
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            raise SystemExit("docs/SYSTEM_QUALITY_MANIFEST.md is out of sync. Run: python scripts/build_system_quality_manifest.py")
        print("[system-quality-manifest] in sync")
        return 0
    JSON_PATH.write_text(encoded_json, encoding="utf-8")
    MD_PATH.write_text(markdown, encoding="utf-8")
    print(f"[system-quality-manifest] written stage={payload['stage']} catalog_messages={payload['catalog_messages']}")
    return 0


def main() -> int:
    """Русский комментарий: синхронная обёртка для asyncio CLI."""

    return asyncio.run(main_async())


if __name__ == "__main__":
    raise SystemExit(main())
