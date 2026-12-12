#!/usr/bin/env python
"""Русский комментарий: проверяет полноту и техническую пригодность локального каталога ответов.

Скрипт не вызывает OpenAI и не меняет бизнес-логику. Он нужен как quality gate:
проверяет JSON-схему, дубликаты ключей сообщений, компилируемость regex-правил,
наличие обязательных тем MVP и минимальные размеры базы знаний.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.analysis.knowledge_base import REQUIRED_RESPONSE_TOPICS
from app.services.content.response_catalog import DEFAULT_UNKNOWN_RESPONSE_KEY, invalid_catalog_patterns


@dataclass(frozen=True)
class CatalogAuditResult:
    """Русский комментарий: итог аудита локальной базы ответов без секретов и PII."""

    message_count: int
    intent_count: int
    pattern_count: int
    duplicate_message_keys: tuple[str, ...]
    missing_response_keys: tuple[str, ...]
    invalid_patterns: tuple[str, ...]
    missing_topics: tuple[str, ...]
    passed: bool

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализует результат для CI, README и админской диагностики."""

        return {
            "message_count": self.message_count,
            "intent_count": self.intent_count,
            "pattern_count": self.pattern_count,
            "duplicate_message_keys": list(self.duplicate_message_keys),
            "missing_response_keys": list(self.missing_response_keys),
            "invalid_patterns": list(self.invalid_patterns),
            "missing_topics": list(self.missing_topics),
            "passed": self.passed,
        }


def _duplicates(values: list[str]) -> tuple[str, ...]:
    """Русский комментарий: возвращает отсортированные повторяющиеся значения списка."""

    seen: set[str] = set()
    repeated: set[str] = set()
    for value in values:
        if value in seen:
            repeated.add(value)
        seen.add(value)
    return tuple(sorted(repeated))


def _normalize_for_topic_audit(value: str | None) -> str:
    """Русский комментарий: нормализует большой текстовый индекс без сборки runtime token-index."""

    text = (value or "").lower().replace("ё", "е")
    text = re.sub(r"[^0-9a-zа-я_\-\s]+", " ", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()


def audit_catalog(path: Path = Path("docs/response_catalog.json"), *, min_messages: int = 9500, min_intents: int = 9500) -> CatalogAuditResult:
    """Русский комментарий: выполнить полный audit JSON-каталога и regex-правил."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    message_items = list(payload.get("messages", []))
    intent_items = list(payload.get("intents", []))
    message_keys = [str(item.get("key", "")) for item in message_items]
    messages = {str(item.get("key", "")): str(item.get("text", "")) for item in message_items}

    duplicate_message_keys = _duplicates(message_keys)
    response_keys = (str(item.get("response_key", "")) for item in intent_items)
    missing_response_keys = [key for key in response_keys if key not in messages]
    pattern_count = sum(len(item.get("patterns", [])) for item in intent_items)
    entries = (
        (str(item.get("intent")), str(pattern))
        for item in intent_items
        for pattern in item.get("patterns", [])
    )
    invalid_patterns = tuple(f"{intent}::{pattern}::{error}" for intent, pattern, error in invalid_catalog_patterns(entries))

    if DEFAULT_UNKNOWN_RESPONSE_KEY not in messages:
        missing_response_keys.append(DEFAULT_UNKNOWN_RESPONSE_KEY)

    searchable_blob = _normalize_for_topic_audit(
        " ".join(
            [
                *messages.keys(),
                *messages.values(),
                *(str(item.get("intent", "")) for item in intent_items),
            ]
        )
    )
    missing_topics = tuple(
        topic for topic in REQUIRED_RESPONSE_TOPICS if _normalize_for_topic_audit(topic) not in searchable_blob
    )
    passed = (
        len(message_items) >= min_messages
        and len(intent_items) >= min_intents
        and not duplicate_message_keys
        and not missing_response_keys
        and not invalid_patterns
        and not missing_topics
    )
    return CatalogAuditResult(
        message_count=len(message_items),
        intent_count=len(intent_items),
        pattern_count=pattern_count,
        duplicate_message_keys=duplicate_message_keys,
        missing_response_keys=tuple(sorted(set(missing_response_keys))),
        invalid_patterns=invalid_patterns,
        missing_topics=missing_topics,
        passed=passed,
    )


def main() -> int:
    """Русский комментарий: CLI-точка входа для local validation и CI."""

    parser = argparse.ArgumentParser(description="Audit local ASTRO response catalog quality.")
    parser.add_argument("--path", default="docs/response_catalog.json")
    parser.add_argument("--min-messages", type=int, default=9500)
    parser.add_argument("--min-intents", type=int, default=9500)
    parser.add_argument("--json", action="store_true", help="print machine-readable audit result")
    args = parser.parse_args()

    result = audit_catalog(Path(args.path), min_messages=args.min_messages, min_intents=args.min_intents)
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        status = "passed" if result.passed else "failed"
        print(
            "[catalog-quality] "
            f"{status}: messages={result.message_count} intents={result.intent_count} "
            f"patterns={result.pattern_count} missing_topics={len(result.missing_topics)} "
            f"invalid_patterns={len(result.invalid_patterns)}"
        )
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
