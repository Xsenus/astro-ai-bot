"""Русский комментарий: итоговый quality-manifest проекта ASTRO AI.

Модуль собирает машинно-читаемую картину готовности: какие quality gates есть,
какая документация создана, сколько локальных ответов доступно, включены ли live
интеграции и какие требования пользователя закрыты локальными проверками. Это не
заменяет Docker staging_check, но даёт единый отчёт для README, CI и поддержки.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import settings
from app.services.analysis.readiness import AnalysisReadinessService
from app.services.content.response_catalog import ResponseCatalog

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class QualityGateStatus:
    """Русский комментарий: описание одной обязательной проверки качества."""

    code: str
    command: str
    purpose: str
    required_for_local: bool = True
    required_for_staging: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализовать quality gate для JSON/Markdown."""

        return {
            "code": self.code,
            "command": self.command,
            "purpose": self.purpose,
            "required_for_local": self.required_for_local,
            "required_for_staging": self.required_for_staging,
        }


@dataclass(frozen=True)
class RequirementTrace:
    """Русский комментарий: трассировка требования пользователя к файлам и проверкам."""

    requirement: str
    status: str
    evidence: tuple[str, ...]
    limitations: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть trace без секретов и runtime-объектов."""

        return {
            "requirement": self.requirement,
            "status": self.status,
            "evidence": list(self.evidence),
            "limitations": list(self.limitations),
        }


@dataclass(frozen=True)
class SystemQualityManifest:
    """Русский комментарий: итоговый отчёт о качестве проекта без live API-вызовов."""

    stage: str
    python_files: int
    test_files: int
    docs_files: int
    catalog_messages: int
    catalog_intents: int
    catalog_patterns: int
    analysis_readiness_passed: bool
    openai_required_for_core_flows: bool
    live_telegram_enabled: bool
    live_payments_enabled: bool
    live_openai_enabled: bool
    docker_validation_passed: bool
    staging_ready: bool
    production_ready: bool
    quality_gates: tuple[QualityGateStatus, ...]
    requirement_traces: tuple[RequirementTrace, ...]
    docs_index: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализовать manifest для docs/system_quality_manifest.json."""

        return {
            "stage": self.stage,
            "python_files": self.python_files,
            "test_files": self.test_files,
            "docs_files": self.docs_files,
            "catalog_messages": self.catalog_messages,
            "catalog_intents": self.catalog_intents,
            "catalog_patterns": self.catalog_patterns,
            "analysis_readiness_passed": self.analysis_readiness_passed,
            "openai_required_for_core_flows": self.openai_required_for_core_flows,
            "live_telegram_enabled": self.live_telegram_enabled,
            "live_payments_enabled": self.live_payments_enabled,
            "live_openai_enabled": self.live_openai_enabled,
            "docker_validation_passed": self.docker_validation_passed,
            "staging_ready": self.staging_ready,
            "production_ready": self.production_ready,
            "quality_gates": [gate.to_dict() for gate in self.quality_gates],
            "requirement_traces": [trace.to_dict() for trace in self.requirement_traces],
            "docs_index": list(self.docs_index),
        }


class SystemQualityManifestService:
    """Русский комментарий: строит self-contained manifest без Docker и live API.

    Сервис intentionally консервативен: Docker/staging/production статусы не ставятся
    зелёными из локального анализа. Они могут стать `yes` только после реального
    `./scripts/staging_check.sh` на Docker-хосте.
    """

    def __init__(self, root: Path | None = None):
        """Русский комментарий: принимает корень проекта, чтобы тесты могли использовать tmp fixtures."""

        self.root = root or ROOT

    async def build_manifest(self) -> SystemQualityManifest:
        """Русский комментарий: собрать manifest из файловой системы, настроек и readiness-check."""

        catalog = ResponseCatalog.load(self.root / "docs" / "response_catalog.json")
        # Русский комментарий: manifest не должен повторно прогонять тяжёлый readiness pipeline
        # на огромном каталоге. Отдельный quality gate `analysis_readiness_report.py --check`
        # уже проверяет этот отчёт; здесь мы читаем сгенерированный JSON и при отсутствии
        # файла используем медленный fallback для dev-среды.
        readiness_payload = self._readiness_payload(catalog)
        return SystemQualityManifest(
            stage="7.16",
            python_files=self._count_files(("app", "scripts", "tests", "migrations"), "*.py"),
            test_files=self._count_files(("tests",), "test_*.py"),
            docs_files=self._count_files(("docs",), "*.md"),
            catalog_messages=len(catalog.messages),
            catalog_intents=len(catalog.intents),
            catalog_patterns=sum(len(item.patterns) for item in catalog.intents),
            analysis_readiness_passed=bool(readiness_payload.get("passed")),
            openai_required_for_core_flows=bool(readiness_payload.get("openai_required_for_core_flows")),
            live_telegram_enabled=bool(settings.allow_live_telegram_calls),
            live_payments_enabled=bool(settings.allow_live_payment_calls),
            live_openai_enabled=bool(settings.allow_live_ai_calls),
            docker_validation_passed=False,
            staging_ready=False,
            production_ready=False,
            quality_gates=self._quality_gates(),
            requirement_traces=self._requirement_traces(catalog_messages=len(catalog.messages)),
            docs_index=self._docs_index(),
        )

    def _count_files(self, folders: tuple[str, ...], pattern: str) -> int:
        """Русский комментарий: посчитать файлы в нескольких папках, если они существуют."""

        total = 0
        for folder in folders:
            path = self.root / folder
            if path.exists():
                total += sum(1 for item in path.rglob(pattern) if item.is_file())
        return total

    def _docs_index(self) -> tuple[str, ...]:
        """Русский комментарий: вернуть список ключевых документов, которые должны быть в релизе."""

        important = (
            "README.md",
            "docs/DOCUMENTATION_INDEX.md",
            "docs/AI_COST_MINIMIZATION.md",
            "docs/AI_DECISION_ENGINE.md",
            "docs/ANSWER_QUALITY_AND_SAFETY.md",
            "docs/LOCAL_RESPONSE_DATABASE_EXPANSION.md",
            "docs/TESTING_AND_QUALITY_GATES.md",
            "docs/SYSTEM_QUALITY_MANIFEST.md",
            "docs/PRODUCTION_READINESS_CHECKLIST.md",
            "docs/STAGING_DEPLOYMENT.md",
        )
        return tuple(path for path in important if (self.root / path).exists())

    def _quality_gates(self) -> tuple[QualityGateStatus, ...]:
        """Русский комментарий: описать команды, которые должны проходить перед релизом."""

        return (
            QualityGateStatus("compileall", "python -m compileall -q app migrations tests scripts", "синтаксис Python"),
            QualityGateStatus("catalog_sync", "python scripts/export_response_catalog.py --check", "JSON-каталог ответов синхронизирован"),
            QualityGateStatus("catalog_quality", "python scripts/catalog_quality_audit.py --min-messages 70000 --min-intents 70000", "минимальный объём локальной базы Stage 7.16+"),
            QualityGateStatus("answer_quality", "python scripts/answer_quality_audit.py --check", "ответы не содержат секретов и опасных обещаний"),
            QualityGateStatus("incident_playbook", "python scripts/build_incident_playbook.py --check", "локальный playbook диагностики инцидентов синхронизирован"),
            QualityGateStatus("comments", "python scripts/comment_audit.py", "русские docstrings у модулей, классов и функций"),
            QualityGateStatus("code_reference", "python scripts/build_code_reference.py --check", "документация по коду синхронизирована"),
            QualityGateStatus("manifest", "python scripts/build_system_quality_manifest.py --check", "итоговый quality-manifest синхронизирован"),
            QualityGateStatus("tests", "python scripts/run_tests_chunked.py", "полный набор pytest чанками"),
            QualityGateStatus("coverage", "./scripts/coverage_report.sh", "измеримое покрытие, fail-under=90"),
            QualityGateStatus("staging", "./scripts/staging_check.sh", "реальная Docker/staging validation", required_for_local=False, required_for_staging=True),
        )

    def _requirement_traces(self, *, catalog_messages: int) -> tuple[RequirementTrace, ...]:
        """Русский комментарий: связать повторяющиеся требования пользователя с проверяемыми артефактами."""

        return (
            RequirementTrace(
                requirement="код покрыт тестами",
                status="measurable_gate_present",
                evidence=("tests/", "scripts/run_tests_chunked.py", "scripts/coverage_report.sh", "docs/TESTING_AND_QUALITY_GATES.md"),
                limitations=("100% line/branch coverage честно не заявляется без отдельного coverage-аудита",),
            ),
            RequirementTrace(
                requirement="русские комментарии",
                status="gate_present",
                evidence=("scripts/comment_audit.py", "docs/CODE_COMMENTS_AND_COVERAGE.md", "docs/CODE_REFERENCE.md"),
            ),
            RequirementTrace(
                requirement="полная документация",
                status="expanded",
                evidence=("README.md", "docs/DOCUMENTATION_INDEX.md", "docs/SYSTEM_QUALITY_MANIFEST.md"),
            ),
            RequirementTrace(
                requirement="анализ с ИИ и без ИИ",
                status="implemented_offline_first",
                evidence=("app/services/analysis/", "app/services/ai/decision.py", "docs/AI_MODE_ANALYSIS_MATRIX.md"),
            ),
            RequirementTrace(
                requirement="максимальная локальная база ответов",
                status="expanded",
                evidence=(f"prepared_messages={catalog_messages}", "docs/response_catalog.json", "scripts/expand_response_database_stage7_16.py"),
            ),
            RequirementTrace(
                requirement="не называть staging-ready без Docker",
                status="enforced_by_manifest",
                evidence=("scripts/staging_check.sh", "docs/STAGING_DEPLOYMENT.md"),
                limitations=("Docker недоступен в текущей sandbox-среде",),
            ),
        )

    def _readiness_payload(self, catalog: ResponseCatalog) -> dict[str, Any]:
        """Русский комментарий: прочитать готовый readiness JSON или построить fallback.

        Manifest должен быть быстрым даже при огромном каталоге. Поэтому в обычном
        режиме он читает `docs/analysis_readiness_report.json`, который проверяется
        отдельным quality gate. Если файла нет в dev-среде, используется сервисный
        fallback без live API.
        """

        path = self.root / "docs" / "analysis_readiness_report.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {"passed": False, "openai_required_for_core_flows": True}
        try:
            report = AnalysisReadinessService().build_report()
            if hasattr(report, "to_dict"):
                return report.to_dict()  # type: ignore[no-any-return]
        except Exception:
            return {"passed": False, "openai_required_for_core_flows": True}
        return {"passed": False, "openai_required_for_core_flows": True}
