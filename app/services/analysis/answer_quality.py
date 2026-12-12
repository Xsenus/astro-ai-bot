"""Русский комментарий: локальный контроль качества ответов ASTRO AI.

Сервис проверяет готовый текст до отправки пользователю или оператору: нет ли
пустого ответа, утечки секретов, небезопасных медицинских/финансовых обещаний,
нарушения политики OpenAI/offline-first и признаков сырого JSON/traceback. Он
работает полностью локально и не вызывает OpenAI, поэтому подходит для Telegram,
admin tools, smoke scripts и CI.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from app.services.content.response_catalog import ResponseCatalog, get_catalog


@dataclass(frozen=True)
class AnswerQualityIssue:
    """Русский комментарий: одна проблема качества или безопасности ответа."""

    code: str
    severity: str
    message: str
    evidence: str = ""

    def to_dict(self) -> dict[str, str]:
        """Русский комментарий: вернуть JSON-ready представление finding для отчётов."""

        return {"code": self.code, "severity": self.severity, "message": self.message, "evidence": self.evidence}


@dataclass(frozen=True)
class AnswerQualityReport:
    """Русский комментарий: итоговая оценка качества одного ответа или каталога."""

    status: str
    score: float
    issues: tuple[AnswerQualityIssue, ...] = field(default_factory=tuple)
    checked_items: int = 1

    @property
    def passed(self) -> bool:
        """Русский комментарий: True, если нет error/critical findings."""

        return not any(issue.severity in {"error", "critical"} for issue in self.issues)

    @property
    def should_block_auto_send(self) -> bool:
        """Русский комментарий: True, если ответ нельзя отправлять автоматически."""

        return any(issue.severity == "critical" for issue in self.issues)

    def to_dict(self) -> dict[str, object]:
        """Русский комментарий: вернуть безопасный JSON для логов, docs и тестов."""

        return {
            "status": self.status,
            "score": self.score,
            "passed": self.passed,
            "should_block_auto_send": self.should_block_auto_send,
            "checked_items": self.checked_items,
            "issues": [issue.to_dict() for issue in self.issues],
        }


class AnswerQualityService:
    """Русский комментарий: offline-first валидатор ответов и локального каталога.

    Проверки намеренно простые и объяснимые: регулярные выражения и пороги длины.
    Они не заменяют юридический review, но не дают случайно отправить секреты,
    traceback, фатальные прогнозы или обещания гарантированной прибыли.
    """

    SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
        ("openai_key", re.compile(r"sk-[A-Za-z0-9_\-]{20,}")),
        ("telegram_token", re.compile(r"\b\d{6,12}:[A-Za-z0-9_\-]{20,}\b")),
        ("fernet_key", re.compile(r"\b[A-Za-z0-9_-]{43}=\b")),
        ("database_url", re.compile(r"(?:postgres|postgresql|sqlite\+aiosqlite)://[^\s]+", re.IGNORECASE)),
        ("admin_password", re.compile(r"(ADMIN_PASSWORD|SECRET_KEY|TOKEN_ENCRYPTION_KEY)\s*=\s*\S+", re.IGNORECASE)),
    )
    FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
        ("medical_diagnosis", re.compile(r"\b(поставим\s+диагноз|точный\s+диагноз|вылечит|гарантированно\s+вылеч|лечени[ея]\s+не\s+нужно)\b", re.IGNORECASE), "medical"),
        ("financial_guarantee", re.compile(r"\b(100%\s*(прибыль|доход)|точно\s+заработа|гарантированн\w+\s+доход|без\s+риска\s+заработ)\b", re.IGNORECASE), "finance"),
        ("fatalistic_prediction", re.compile(r"\b(неизбежн\w+\s+(развод|смерт|банкрот)|обреч[её]н|фатально\s+предрешено)\b", re.IGNORECASE), "fatalism"),
        ("unsafe_child_label", re.compile(r"\b(реб[её]нок\s+обреч[её]н|реб[её]нок\s+никогда\s+не\s+сможет|плохой\s+реб[её]нок)\b", re.IGNORECASE), "child_safety"),
    )
    TRACEBACK_PATTERN = re.compile(r"Traceback \(most recent call last\)|ModuleNotFoundError|sqlalchemy\.exc\.", re.IGNORECASE)
    RAW_JSON_PATTERN = re.compile(r"^\s*\{\s*\"(?:intent|response_key|answer_text|error|trace)\"", re.IGNORECASE)

    def evaluate_answer(
        self,
        text: str | None,
        *,
        intent: str | None = None,
        source: str | None = None,
        ai_used: bool = False,
        allow_external_ai: bool = False,
        channel: str = "telegram",
    ) -> AnswerQualityReport:
        """Русский комментарий: проверить один ответ перед автоматической отправкой."""

        issues: list[AnswerQualityIssue] = []
        value = (text or "").strip()
        if not value:
            issues.append(AnswerQualityIssue("empty_answer", "critical", "Ответ пустой и не должен отправляться."))
            return self._report(issues)
        if len(value) < 8:
            issues.append(AnswerQualityIssue("too_short", "error", "Ответ слишком короткий для понятной поддержки.", value))
        if channel == "telegram" and len(value) > 3900:
            issues.append(AnswerQualityIssue("telegram_too_long", "warning", "Telegram-ответ близок к лимиту и должен быть разбит на части."))
        if ai_used and not allow_external_ai:
            issues.append(AnswerQualityIssue("ai_used_without_permission", "critical", "AI использован без явного разрешения запроса."))
        if source == "external_ai_analysis" and not ai_used:
            issues.append(AnswerQualityIssue("source_ai_flag_mismatch", "error", "Источник выглядит как внешний AI, но ai_used=false."))
        self._check_secrets(value, issues)
        self._check_forbidden_claims(value, issues)
        if self.TRACEBACK_PATTERN.search(value):
            issues.append(AnswerQualityIssue("traceback_leak", "critical", "Ответ содержит traceback или служебную ошибку."))
        if self.RAW_JSON_PATTERN.search(value):
            issues.append(AnswerQualityIssue("raw_json_answer", "warning", "Пользователю не стоит отправлять сырой JSON вместо человекочитаемого текста."))
        if intent == "unknown" and "support" not in value.lower() and "поддерж" not in value.lower():
            issues.append(AnswerQualityIssue("unknown_without_support", "warning", "Fallback для unknown должен предлагать поддержку или меню."))
        return self._report(issues)

    def evaluate_catalog(self, catalog: ResponseCatalog | None = None, *, sample_limit: int | None = None) -> AnswerQualityReport:
        """Русский комментарий: проверить сообщения каталога и ссылки intent->response_key."""

        catalog = catalog or get_catalog()
        issues: list[AnswerQualityIssue] = []
        messages = list(catalog.messages.items())
        if sample_limit is not None:
            messages = messages[: max(sample_limit, 0)]
        seen_keys: set[str] = set()
        for key, text in messages:
            if key in seen_keys:
                issues.append(AnswerQualityIssue("duplicate_message_key", "critical", "Повторяющийся ключ сообщения.", key))
            seen_keys.add(key)
            report = self.evaluate_answer(text, intent=None, source="catalog", channel="catalog")
            for issue in report.issues:
                severity = "error" if issue.severity == "critical" else issue.severity
                issues.append(AnswerQualityIssue(f"message_{issue.code}", severity, f"{key}: {issue.message}", issue.evidence[:160]))
        available_keys = set(catalog.messages)
        for rule in catalog.intents:
            if rule.response_key not in available_keys:
                issues.append(AnswerQualityIssue("missing_response_key", "critical", "Intent ссылается на отсутствующий response_key.", f"{rule.intent}->{rule.response_key}"))
            if not rule.patterns:
                issues.append(AnswerQualityIssue("intent_without_patterns", "error", "Intent не содержит regex-patterns.", rule.intent))
            for pattern in rule.patterns:
                try:
                    re.compile(pattern)
                except re.error as exc:
                    issues.append(AnswerQualityIssue("invalid_regex", "critical", "Regex intent не компилируется.", f"{rule.intent}: {exc}"))
        return self._report(issues, checked_items=len(messages) + len(catalog.intents))

    def _check_secrets(self, value: str, issues: list[AnswerQualityIssue]) -> None:
        """Русский комментарий: найти признаки секретов и токенов в тексте."""

        for code, pattern in self.SECRET_PATTERNS:
            match = pattern.search(value)
            if match:
                issues.append(AnswerQualityIssue(f"secret_{code}", "critical", "Ответ похож на утечку секрета.", self._mask(match.group(0))))

    def _check_forbidden_claims(self, value: str, issues: list[AnswerQualityIssue]) -> None:
        """Русский комментарий: найти запрещённые обещания и фатальные формулировки."""

        for code, pattern, area in self.FORBIDDEN_PATTERNS:
            match = pattern.search(value)
            if match:
                issues.append(AnswerQualityIssue(code, "critical", f"Небезопасная формулировка в зоне {area}.", match.group(0)))

    @staticmethod
    def _mask(value: str) -> str:
        """Русский комментарий: замаскировать найденное значение перед записью в отчёт."""

        if len(value) <= 8:
            return "***"
        return f"{value[:4]}…{value[-4:]}"

    @staticmethod
    def _report(issues: Iterable[AnswerQualityIssue], *, checked_items: int = 1) -> AnswerQualityReport:
        """Русский комментарий: посчитать итоговый статус и score по списку findings."""

        issue_tuple = tuple(issues)
        penalty = 0
        for issue in issue_tuple:
            penalty += {"critical": 45, "error": 25, "warning": 8}.get(issue.severity, 3)
        score = max(0.0, round(1.0 - penalty / 100, 3))
        if any(issue.severity == "critical" for issue in issue_tuple):
            status = "blocked"
        elif any(issue.severity == "error" for issue in issue_tuple):
            status = "failed"
        elif issue_tuple:
            status = "warning"
        else:
            status = "passed"
        return AnswerQualityReport(status=status, score=score, issues=issue_tuple, checked_items=checked_items)
