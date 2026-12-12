"""Русский комментарий: безопасная редакция текста перед внешним AI.

Модуль нужен для режима, когда внешний OpenAI-compatible provider включён явно.
Он не решает, можно ли делать сетевой вызов, а только подготавливает текст: убирает
секреты, токены, пароли, contact data и точные birth/time маркеры из prompt-а. Так
система умеет работать с AI подключённым, но не отправляет наружу лишние PII/secret
значения, а в offline-режиме этот слой остаётся обычной локальной проверкой.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Pattern


@dataclass(frozen=True)
class RedactionFinding:
    """Русский комментарий: один найденный чувствительный фрагмент без самого секрета."""

    kind: str
    placeholder: str
    start: int
    end: int

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть безопасные metadata для логов и тестов."""

        return {"kind": self.kind, "placeholder": self.placeholder, "start": self.start, "end": self.end}


@dataclass(frozen=True)
class RedactionResult:
    """Русский комментарий: результат редакции текста перед prompt-ом AI."""

    original_length: int
    redacted_text: str
    findings: tuple[RedactionFinding, ...] = field(default_factory=tuple)

    @property
    def changed(self) -> bool:
        """Русский комментарий: показывает, были ли заменены чувствительные данные."""

        return bool(self.findings)

    @property
    def redaction_counts(self) -> dict[str, int]:
        """Русский комментарий: посчитать замены по типу без раскрытия значений."""

        counts: dict[str, int] = {}
        for finding in self.findings:
            counts[finding.kind] = counts.get(finding.kind, 0) + 1
        return counts

    def to_metadata(self) -> dict[str, Any]:
        """Русский комментарий: компактные безопасные metadata для AI raw payload."""

        return {
            "original_length": self.original_length,
            "redacted_length": len(self.redacted_text),
            "changed": self.changed,
            "redaction_counts": self.redaction_counts,
        }


@dataclass(frozen=True)
class RedactionRule:
    """Русский комментарий: одно regex-правило безопасной замены."""

    kind: str
    placeholder: str
    pattern: Pattern[str]


class AITextRedactor:
    """Русский комментарий: удаляет PII/секреты из текста перед внешним AI.

    Правила намеренно консервативные: лучше заменить подозрительный токен на
    placeholder, чем отправить его наружу. Для астрологического отчёта точное время
    и дата рождения могут понадобиться локальному расчёту, но не нужны support-AI
    классификатору; поэтому в message-analysis prompt они заменяются.
    """

    DEFAULT_MAX_LENGTH = 1800

    def __init__(self, *, max_length: int | None = None) -> None:
        """Русский комментарий: подготовить правила и лимит prompt-текста."""

        self.max_length = max_length or self.DEFAULT_MAX_LENGTH
        self.rules = self._build_rules()

    def redact_text(self, value: str | None) -> RedactionResult:
        """Русский комментарий: заменить чувствительные фрагменты в одной строке."""

        text = (value or "")[: self.max_length]
        findings: list[RedactionFinding] = []
        for rule in self.rules:
            text, rule_findings = self._apply_rule(text, rule)
            findings.extend(rule_findings)
        return RedactionResult(original_length=len(value or ""), redacted_text=text, findings=tuple(findings))

    def redact_payload(self, payload: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        """Русский комментарий: безопасно отредактировать JSON-like payload.

        Возвращает пару `(redacted_payload, metadata)`. Значения dict/list проходят
        рекурсивно, но ключи сохраняются: это помогает AI понять структуру запроса,
        не видя самих секретов.
        """

        findings: list[RedactionFinding] = []

        def walk(item: Any) -> Any:
            """Русский комментарий: рекурсивно обработать строки внутри payload."""

            if isinstance(item, str):
                result = self.redact_text(item)
                findings.extend(result.findings)
                return result.redacted_text
            if isinstance(item, Mapping):
                return {str(key): walk(value) for key, value in item.items()}
            if isinstance(item, list | tuple):
                return [walk(value) for value in item]
            return item

        redacted = walk(dict(payload))
        metadata = {
            "changed": bool(findings),
            "redaction_counts": self._count_findings(findings),
            "json_length": len(json.dumps(redacted, ensure_ascii=False, sort_keys=True)),
        }
        return redacted, metadata

    def safe_for_external_ai(self, value: str | None) -> bool:
        """Русский комментарий: проверить, что текст не содержит известных секретов."""

        return not self.redact_text(value).changed

    @staticmethod
    def _count_findings(findings: Iterable[RedactionFinding]) -> dict[str, int]:
        """Русский комментарий: посчитать finding-и по типам без раскрытия текста."""

        counts: dict[str, int] = {}
        for finding in findings:
            counts[finding.kind] = counts.get(finding.kind, 0) + 1
        return counts

    def _apply_rule(self, text: str, rule: RedactionRule) -> tuple[str, list[RedactionFinding]]:
        """Русский комментарий: применить одно правило и сохранить безопасные позиции."""

        findings: list[RedactionFinding] = []

        def replace(match: re.Match[str]) -> str:
            """Русский комментарий: callback замены без сохранения исходного секрета."""

            findings.append(RedactionFinding(rule.kind, rule.placeholder, match.start(), match.end()))
            return rule.placeholder

        return rule.pattern.sub(replace, text), findings

    @staticmethod
    def _build_rules() -> tuple[RedactionRule, ...]:
        """Русский комментарий: собрать regex-правила для PII и секретов."""

        flags = re.IGNORECASE | re.UNICODE
        definitions: tuple[tuple[str, str, str], ...] = (
            ("openai_api_key", "[REDACTED_OPENAI_KEY]", r"\bsk-[A-Za-z0-9_\-]{16,}\b"),
            ("telegram_bot_token", "[REDACTED_TELEGRAM_TOKEN]", r"\b\d{6,12}:[A-Za-z0-9_\-]{24,}\b"),
            ("fernet_key", "[REDACTED_FERNET_KEY]", r"\b[A-Za-z0-9_\-]{43}=\b"),
            ("database_url", "[REDACTED_DATABASE_URL]", r"\b(?:postgresql|postgres|mysql|sqlite|redis)(?:\+\w+)?://[^\s]+"),
            ("env_secret", "[REDACTED_SECRET_ASSIGNMENT]", r"\b(?:SECRET_KEY|ADMIN_PASSWORD|TOKEN_ENCRYPTION_KEY|ADMIN_SESSION_SECRET|OPENAI_API_KEY)\s*=\s*[^\s]+"),
            ("email", "[REDACTED_EMAIL]", r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b"),
            ("birth_date", "[REDACTED_DATE]", r"\b(?:\d{1,2}[./\-]\d{1,2}[./\-]\d{2,4}|\d{4}[./\-]\d{1,2}[./\-]\d{1,2})\b"),
            ("birth_time", "[REDACTED_TIME]", r"\b(?:[01]?\d|2[0-3])[:.]\d{2}\b"),
            ("phone", "[REDACTED_PHONE]", r"(?<!\w)(?:\+?\d[\d\s().\-]{8,}\d)(?!\w)"),
            ("coordinates", "[REDACTED_COORDINATES]", r"\b[-+]?\d{1,2}\.\d{4,}\s*,\s*[-+]?\d{1,3}\.\d{4,}\b"),
            ("url_secret", "[REDACTED_URL_WITH_QUERY]", r"https?://[^\s?]+\?[^\s]*(?:token|secret|key|password|signature)=[^\s]+"),
        )
        return tuple(RedactionRule(kind, placeholder, re.compile(pattern, flags)) for kind, placeholder, pattern in definitions)
