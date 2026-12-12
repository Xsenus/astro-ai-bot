"""Русский комментарий: локальный анализатор инцидентов ASTRO AI.

Модуль разбирает stderr/stdout, фрагменты логов и результаты validation-скриптов,
чтобы без OpenAI определить вероятный компонент сбоя, уровень серьёзности и
безопасные следующие действия. Он не читает реальные секреты, не делает сетевых
вызовов и не исправляет файлы сам: задача сервиса — объяснить проблему оператору,
тестам или админке в формате, который можно логировать без PII.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from app.config import settings


_SEVERITY_ORDER = {"info": 0, "warning": 1, "error": 2, "critical": 3}
_SECRET_PATTERNS = (
    re.compile(r"(?i)(sk-[a-z0-9_\-]{10,})"),
    re.compile(r"(?i)(bot\d+:[a-z0-9_\-]{20,})"),
    re.compile(r"(?i)(postgres(?:ql)?://[^\s]+)"),
    re.compile(r"(?i)(redis://[^\s]+)"),
    re.compile(r"(?i)(SECRET_KEY|ADMIN_PASSWORD|TOKEN_ENCRYPTION_KEY|OPENAI_API_KEY|TELEGRAM_WEBHOOK_SECRET)\s*=\s*[^\s]+"),
    re.compile(r"(?i)([A-Za-z0-9_-]{43}=)"),
)


@dataclass(frozen=True)
class IncidentRule:
    """Русский комментарий: одно локальное правило распознавания инцидента."""

    code: str
    component: str
    severity: str
    patterns: tuple[str, ...]
    summary: str
    recommendations: tuple[str, ...]
    docs: tuple[str, ...] = ()


@dataclass(frozen=True)
class IncidentSignal:
    """Русский комментарий: один найденный сигнал в логах или output команды."""

    code: str
    component: str
    severity: str
    summary: str
    evidence: tuple[str, ...] = ()
    recommendations: tuple[str, ...] = ()
    docs: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализовать сигнал без секретов и сырых payloads."""

        return {
            "code": self.code,
            "component": self.component,
            "severity": self.severity,
            "summary": self.summary,
            "evidence": list(self.evidence),
            "recommendations": list(self.recommendations),
            "docs": list(self.docs),
        }


@dataclass(frozen=True)
class IncidentAnalysisRequest:
    """Русский комментарий: вход для диагностики одной команды, лога или validation output."""

    text: str | None = None
    command: str | None = None
    context: dict[str, Any] = field(default_factory=dict)
    allow_external_ai: bool = False


@dataclass(frozen=True)
class IncidentAnalysisReport:
    """Русский комментарий: итог диагностики инцидента в безопасном JSON-ready формате."""

    status: str
    severity: str
    summary: str
    signals: tuple[IncidentSignal, ...]
    command: str | None = None
    ai_used: bool = False
    ai_skipped_reason: str | None = None
    openai_required: bool = False
    safe_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть словарь для docs, tests, API и admin diagnostics."""

        return {
            "status": self.status,
            "severity": self.severity,
            "summary": self.summary,
            "signals": [signal.to_dict() for signal in self.signals],
            "command": self.command,
            "ai_used": self.ai_used,
            "ai_skipped_reason": self.ai_skipped_reason,
            "openai_required": self.openai_required,
            "safe_metadata": dict(self.safe_metadata),
        }


class IncidentAnalyzerService:
    """Русский комментарий: диагностирует runtime/CI/Docker ошибки offline-first правилами.

    Сервис нужен для Stage 7.16: система должна уметь объяснять проблемы как без AI,
    так и при подключённом AI. Критическое решение всегда локальное; внешний AI может
    быть только дополнительным резюме в будущем, но для этих правил `openai_required`
    всегда `False`.
    """

    RULES: tuple[IncidentRule, ...] = (
        IncidentRule(
            code="docker_command_missing",
            component="docker",
            severity="critical",
            patterns=(r"docker:\s*command not found", r"docker command not found", r"Cannot connect to the Docker daemon"),
            summary="Docker недоступен, поэтому server/staging validation невозможна.",
            recommendations=("Установите Docker Engine и Compose plugin на VPS/CI.", "Повторите ./scripts/staging_check.sh только после успешных docker --version и docker compose version."),
            docs=("docs/STAGING_DEPLOYMENT.md", "docs/SERVER_VALIDATION.md"),
        ),
        IncidentRule(
            code="compose_config_failed",
            component="docker-compose",
            severity="error",
            patterns=(r"docker compose config.*(error|failed)", r"services\..*Additional property", r"yaml.*(could not|error)"),
            summary="Docker Compose config не проходит статическую проверку.",
            recommendations=("Запустите docker compose config и исправьте только указанную YAML/env ошибку.", "Не меняйте бизнес-логику до зелёного compose config."),
            docs=("docs/SERVER_VALIDATION.md",),
        ),
        IncidentRule(
            code="docker_build_failed",
            component="docker-build",
            severity="error",
            patterns=(r"failed to solve", r"ERROR: failed to build", r"pip.*(No matching distribution|Could not find)", r"playwright install.*failed"),
            summary="Docker image не собирается из-за зависимости, системного пакета или Playwright/Chromium.",
            recommendations=("Проверьте Dockerfile и requirements.txt.", "Если падает Playwright, проверьте установку chromium через python -m playwright install --with-deps chromium."),
            docs=("docs/TESTING_AND_QUALITY_GATES.md",),
        ),
        IncidentRule(
            code="python_dependency_missing",
            component="python-runtime",
            severity="error",
            patterns=(r"ModuleNotFoundError: No module named '([^']+)'", r"ImportError: No module named"),
            summary="Python-зависимость отсутствует в текущем окружении.",
            recommendations=("Для host validation установите python -m pip install -r requirements.txt.", "Для Docker validation проверяйте зависимость внутри image, а не на host."),
            docs=("docs/TESTING_AND_QUALITY_GATES.md",),
        ),
        IncidentRule(
            code="postgres_connection_failed",
            component="postgres",
            severity="error",
            patterns=(r"asyncpg.*(ConnectionRefusedError|could not connect|Name or service not known)", r"psycopg.*could not connect", r"database.*connection.*failed"),
            summary="Приложение или Alembic не подключились к PostgreSQL.",
            recommendations=("Проверьте DATABASE_URL, hostname postgres внутри Docker Compose и healthcheck сервиса postgres.", "Не публикуйте production DB наружу; используйте service hostname postgres внутри compose."),
            docs=("docs/SERVER_VALIDATION.md", "docs/BACKUP_RESTORE.md"),
        ),
        IncidentRule(
            code="alembic_migration_failed",
            component="alembic",
            severity="error",
            patterns=(r"alembic.*(FAILED|Traceback|Can't locate revision)", r"Target database is not up to date", r"sqlalchemy.exc.*(ProgrammingError|OperationalError)"),
            summary="Миграции Alembic не прошли.",
            recommendations=("Зафиксируйте точный revision и SQLAlchemy error.", "Исправляйте только миграцию/schema mismatch, затем повторите alembic upgrade head дважды."),
            docs=("docs/TESTING_AND_QUALITY_GATES.md",),
        ),
        IncidentRule(
            code="health_db_failed",
            component="healthcheck",
            severity="error",
            patterns=(r"/health/db.*(500|failed|unhealthy)", r"curl.*health/db.*(22|500)", r"healthcheck.*unhealthy"),
            summary="DB healthcheck не проходит после запуска приложения.",
            recommendations=("Проверьте docker compose logs app postgres.", "Убедитесь, что миграции и seed завершились до healthcheck."),
            docs=("docs/STAGING_DEPLOYMENT.md",),
        ),
        IncidentRule(
            code="pdf_browser_missing",
            component="pdf-renderer",
            severity="warning",
            patterns=(r"Executable doesn't exist.*chromium", r"playwright.*browser", r"PDF.*fallback", r"Chromium.*not found"),
            summary="PDF renderer не нашёл браузер или ушёл в fallback.",
            recommendations=("В Docker проверьте playwright install --with-deps chromium.", "Если fallback PDF создан и flow не упал, это warning для качества, а не блокер платежа."),
            docs=("docs/AI_OPERATING_RUNBOOK.md",),
        ),
        IncidentRule(
            code="storage_permission_denied",
            component="storage",
            severity="error",
            patterns=(r"Permission denied.*storage", r"storage/reports.*Permission", r"No such file or directory.*storage/reports"),
            summary="Приложение не может записать отчёт или файл в storage.",
            recommendations=("Проверьте bind volume и права на storage/reports и storage/logos.", "Не отдавайте storage публичным static mount без admin auth."),
            docs=("docs/SECURITY_NOTES.md",),
        ),
        IncidentRule(
            code="webhook_invalid_signature",
            component="payment-webhook",
            severity="warning",
            patterns=(r"invalid signature", r"signature.*invalid", r"webhook.*403", r"invalid webhook secret"),
            summary="Webhook отклонён из-за неверной подписи или секрета.",
            recommendations=("Проверьте webhook_secret для конкретного bot_id/provider.", "Сравнение должно оставаться constant-time, секрет не выводить в лог."),
            docs=("docs/SECURITY_NOTES.md", "docs/AI_COST_MINIMIZATION.md"),
        ),
        IncidentRule(
            code="payment_amount_currency_mismatch",
            component="payment-processing",
            severity="error",
            patterns=(r"amount.*mismatch", r"currency.*mismatch", r"bot_id.*mismatch", r"order_id.*mismatch"),
            summary="Платёжное событие не совпало с заказом по сумме, валюте, order_id или bot_id.",
            recommendations=("Отклоните webhook и проверьте provider payload.", "Не создавайте отчёт до успешной сверки суммы, валюты и multi-bot принадлежности."),
            docs=("docs/SECURITY_NOTES.md",),
        ),
        IncidentRule(
            code="duplicate_webhook_or_payment",
            component="payment-processing",
            severity="info",
            patterns=(r"duplicate webhook", r"already succeeded", r"idempotent", r"report_count.*1"),
            summary="Повторный webhook/платёж обработан идемпотентно.",
            recommendations=("Проверьте, что report_count не растёт.", "Логируйте duplicate как info, если state не меняется."),
            docs=("docs/ANSWER_SCENARIO_MATRIX.md",),
        ),
        IncidentRule(
            code="openai_live_blocked",
            component="ai-provider",
            severity="info",
            patterns=(r"ALLOW_LIVE_AI_CALLS=false", r"live_ai_calls=false", r"OpenAI.*disabled", r"external_ai_disabled"),
            summary="Live OpenAI отключён штатно; система должна использовать локальный каталог, шаблоны и кэш.",
            recommendations=("Оставьте AI_PROVIDER=mock для staging smoke.", "Для live AI нужен отдельный production/sandbox этап и явный allowlist продуктов."),
            docs=("docs/AI_DECISION_ENGINE.md", "docs/AI_COST_MINIMIZATION.md"),
        ),
        IncidentRule(
            code="telegram_live_blocked",
            component="telegram-runtime",
            severity="info",
            patterns=(r"ALLOW_LIVE_TELEGRAM_CALLS=false", r"Telegram delivery simulated", r"live Telegram.*disabled"),
            summary="Live Telegram calls отключены, доставка симулируется безопасно.",
            recommendations=("Для staging smoke это ожидаемое поведение.", "Live token/webhook validation выполнять отдельным этапом."),
            docs=("docs/STAGE5_TELEGRAM_RUNTIME_CHECKLIST.md",),
        ),
        IncidentRule(
            code="production_secret_invalid",
            component="configuration",
            severity="critical",
            patterns=(r"Production configuration.*(secret|placeholder|validation)", r"placeholder secret", r"ADMIN_PASSWORD.*too short", r"Fernet key"),
            summary="Production-конфигурация содержит placeholder, короткий секрет или неверный Fernet key.",
            recommendations=("Сгенерируйте реальные секреты и не логируйте значения.", "SEED_DEMO_DATA=false и STAGING_SMOKE_ENABLED=false обязательны для production."),
            docs=("docs/PRODUCTION_READINESS_CHECKLIST.md", "docs/SECURITY_NOTES.md"),
        ),
        IncidentRule(
            code="pytest_or_coverage_failed",
            component="tests",
            severity="error",
            patterns=(r"FAILED tests/", r"coverage.*fail-under", r"failed required test coverage", r"pytest.*(failed|KeyboardInterrupt|SIGTERM)"),
            summary="Тесты или coverage gate не прошли.",
            recommendations=("Зафиксируйте первый failing test и исправляйте только его причину.", "Не снижайте порог coverage без отдельного решения."),
            docs=("docs/TESTING_AND_QUALITY_GATES.md", "docs/TEST_COVERAGE_MATRIX.md"),
        ),
    )

    def analyze(self, request: IncidentAnalysisRequest | str | dict[str, Any]) -> IncidentAnalysisReport:
        """Русский комментарий: выполнить локальную диагностику текста, команды или словаря."""

        normalized = self._normalize_request(request)
        safe_text = self._sanitize(normalized.text or "")
        signals = tuple(self._match_rules(safe_text))
        severity = self._max_severity(signals)
        status = "ok" if not signals else ("critical" if severity == "critical" else "needs_attention")
        summary = self._summary(status, severity, signals)
        ai_skipped = self._ai_skipped_reason(normalized.allow_external_ai)
        return IncidentAnalysisReport(
            status=status,
            severity=severity,
            summary=summary,
            signals=signals,
            command=self._sanitize(normalized.command) if normalized.command else None,
            ai_used=False,
            ai_skipped_reason=ai_skipped,
            openai_required=False,
            safe_metadata={
                "signal_count": len(signals),
                "components": sorted({signal.component for signal in signals}),
                "context_keys": sorted(self._safe_context(normalized.context).keys()),
            },
        )

    def _normalize_request(self, request: IncidentAnalysisRequest | str | dict[str, Any]) -> IncidentAnalysisRequest:
        """Русский комментарий: привести вход из CLI/API/test к dataclass без доверия к данным."""

        if isinstance(request, IncidentAnalysisRequest):
            return request
        if isinstance(request, str):
            return IncidentAnalysisRequest(text=request)
        return IncidentAnalysisRequest(
            text=str(request.get("text") or request.get("logs") or request.get("output") or ""),
            command=request.get("command"),
            context=dict(request.get("context") or {}),
            allow_external_ai=bool(request.get("allow_external_ai") or False),
        )

    def _match_rules(self, safe_text: str) -> list[IncidentSignal]:
        """Русский комментарий: применить правила и собрать уникальные сигналы."""

        normalized = safe_text.strip()
        if not normalized:
            return []
        signals: list[IncidentSignal] = []
        seen: set[str] = set()
        for rule in self.RULES:
            evidence = self._evidence_for_rule(rule, normalized)
            if evidence and rule.code not in seen:
                signals.append(
                    IncidentSignal(
                        code=rule.code,
                        component=rule.component,
                        severity=rule.severity,
                        summary=rule.summary,
                        evidence=evidence,
                        recommendations=rule.recommendations,
                        docs=rule.docs,
                    )
                )
                seen.add(rule.code)
        return signals

    def _evidence_for_rule(self, rule: IncidentRule, text: str) -> tuple[str, ...]:
        """Русский комментарий: найти короткие безопасные строки evidence для одного правила."""

        evidence: list[str] = []
        lines = self._candidate_lines(text)
        for pattern in rule.patterns:
            compiled = re.compile(pattern, flags=re.IGNORECASE | re.UNICODE)
            for line in lines:
                if compiled.search(line):
                    evidence.append(self._shorten(line))
                    break
            if len(evidence) >= 3:
                break
        return tuple(dict.fromkeys(evidence))

    @staticmethod
    def _candidate_lines(text: str) -> list[str]:
        """Русский комментарий: разбить output на компактные строки для evidence."""

        chunks: list[str] = []
        for line in text.splitlines() or [text]:
            normalized = re.sub(r"\s+", " ", line).strip()
            if normalized:
                chunks.append(normalized)
        return chunks[:500]

    @staticmethod
    def _shorten(value: str, limit: int = 220) -> str:
        """Русский комментарий: ограничить длину evidence, чтобы не хранить длинные payloads."""

        if len(value) <= limit:
            return value
        return value[: limit - 1].rstrip() + "…"

    @staticmethod
    def _sanitize(value: str | None) -> str:
        """Русский комментарий: удалить секреты из логов до анализа и сериализации."""

        sanitized = value or ""
        for pattern in _SECRET_PATTERNS:
            sanitized = pattern.sub("[REDACTED]", sanitized)
        return sanitized

    @staticmethod
    def _safe_context(context: dict[str, Any]) -> dict[str, Any]:
        """Русский комментарий: оставить только безопасные context-поля для metadata."""

        allowed = {"stage", "component", "command", "bot_id", "provider", "app_env"}
        return {key: context[key] for key in allowed if key in context}

    @staticmethod
    def _max_severity(signals: Iterable[IncidentSignal]) -> str:
        """Русский комментарий: вычислить максимальную серьёзность найденных сигналов."""

        result = "info"
        for signal in signals:
            if _SEVERITY_ORDER.get(signal.severity, 0) > _SEVERITY_ORDER[result]:
                result = signal.severity
        return result

    @staticmethod
    def _summary(status: str, severity: str, signals: tuple[IncidentSignal, ...]) -> str:
        """Русский комментарий: собрать человекочитаемое summary диагностики."""

        if not signals:
            return "Локальный анализатор инцидентов не нашёл известных проблем в переданном output."
        components = ", ".join(sorted({signal.component for signal in signals}))
        return f"Найдено сигналов: {len(signals)}; максимальная серьёзность: {severity}; компоненты: {components}."

    @staticmethod
    def _ai_skipped_reason(allow_external_ai: bool) -> str:
        """Русский комментарий: объяснить, почему OpenAI не нужен для диагностики."""

        if not allow_external_ai:
            return "external_ai_not_requested"
        if not settings.allow_live_ai_calls or settings.ai_provider != "openai":
            return "external_ai_disabled_by_runtime_settings"
        return "external_ai_not_required_for_local_incident_rules"
