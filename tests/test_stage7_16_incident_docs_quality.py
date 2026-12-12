"""Русский комментарий: тесты документации, CLI и каталога Stage 7.16."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.build_incident_playbook import build_payload, render_markdown
from scripts.expand_response_database_stage7_16 import expand_payload


def test_incident_playbook_payload_is_openai_free() -> None:
    """Русский комментарий: playbook должен явно подтверждать отсутствие требования OpenAI."""

    payload = build_payload()
    assert payload["rule_count"] >= 16
    assert payload["example_count"] >= 8
    assert payload["openai_required"] is False
    assert all(example["ai_used"] is False for example in payload["examples"])
    assert any(rule["code"] == "docker_command_missing" for rule in payload["rules"])


def test_incident_playbook_markdown_contains_runbook_sections() -> None:
    """Русский комментарий: Markdown playbook должен быть пригоден для оператора."""

    rendered = render_markdown(build_payload())
    assert "Incident analysis playbook" in rendered
    assert "docker_command_missing" in rendered
    assert "openai_required: false" in rendered


def test_stage7_16_catalog_expansion_is_idempotent() -> None:
    """Русский комментарий: повторное расширение каталога не создаёт дубликаты."""

    payload = json.loads(Path("docs/response_catalog.json").read_text(encoding="utf-8"))
    once = expand_payload(payload)
    twice = expand_payload(once)
    assert once == twice
    assert once["message_count"] >= 58000
    assert once["intent_count"] >= 58000
    assert once["pattern_count"] >= 119000


def test_stage7_16_catalog_answers_incident_questions_locally() -> None:
    """Русский комментарий: новые incident-вопросы должны находиться в локальном каталоге."""

    payload = json.loads(Path("docs/response_catalog.json").read_text(encoding="utf-8"))
    messages_blob = "\n".join(item["text"] for item in payload["messages"] if item["key"].startswith("stage716_incident_"))
    assert "OpenAI не требуется" in messages_blob
    assert "webhook" in messages_blob
    assert "storage/reports" in messages_blob
    assert "идемпотент" in messages_blob
