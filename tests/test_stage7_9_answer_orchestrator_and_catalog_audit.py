"""Русский комментарий: тесты Stage 7.9 для оркестратора ответов и аудита каталога."""

from __future__ import annotations

import re

import pytest

from app.services.analysis import AnswerOrchestrator, AnswerRequest, ResponseCatalogAuditService
from app.services.analysis.catalog_audit import CatalogTopicRequirement
from app.services.content.response_catalog import IntentRuleExport, ResponseCatalog, get_catalog, invalid_catalog_patterns


@pytest.mark.asyncio
async def test_stage79_orchestrator_returns_local_payment_plan_without_ai() -> None:
    """Русский комментарий: проверяет, что известная проблема оплаты решается локально."""

    plan = await AnswerOrchestrator().build_plan(
        AnswerRequest(
            text="Я оплатил два раза, что делать?",
            context={"bot_id": 1, "user_id": 2, "secret": "must_not_leak"},
            allow_external_ai=True,
        )
    )

    assert plan.should_send is True
    assert plan.ai_used is False
    assert "open_my_orders" in plan.ui_actions or "contact_support" in plan.ui_actions
    assert "secret" not in plan.safe_metadata
    assert "ai:not_used" in plan.audit_tags


@pytest.mark.asyncio
async def test_stage79_orchestrator_escalates_domain_payment_errors() -> None:
    """Русский комментарий: доменные ошибки платежа превращаются в план с поддержкой."""

    plan = await AnswerOrchestrator().build_plan(
        {
            "kind": "domain",
            "entity_type": "payment",
            "payload": {
                "bot_id": 1,
                "status": "succeeded",
                "amount": "990",
                "expected_amount": "1290",
                "currency": "RUB",
                "expected_currency": "USD",
                "provider": "mock",
            },
            "channel": "admin",
        }
    )

    assert plan.channel == "admin"
    assert plan.needs_human_support is True
    assert "contact_support" in plan.ui_actions
    assert any(tag.startswith("kind:domain") for tag in plan.audit_tags)


@pytest.mark.asyncio
async def test_stage79_orchestrator_unknown_message_stays_fail_closed() -> None:
    """Русский комментарий: неизвестный текст не уходит во внешний AI без разрешения runtime."""

    plan = await AnswerOrchestrator().build_plan(AnswerRequest(text="абракадабра без смысла 12345"))

    assert plan.ai_used is False
    assert plan.needs_human_support is True
    assert plan.response_key == "unknown_command"
    assert plan.safe_metadata["analysis_status"] == "unknown"


def test_stage79_catalog_audit_passes_for_large_catalog() -> None:
    """Русский комментарий: большая база ответов покрывает обязательные MVP-темы."""

    report = ResponseCatalogAuditService().audit()

    assert report.is_ready is True
    assert report.message_count >= 7800
    assert report.intent_count >= 7800
    assert report.pattern_count >= 15000
    assert not report.missing_topics
    assert not report.invalid_patterns


def test_stage79_catalog_audit_detects_invalid_regex_and_missing_topic() -> None:
    """Русский комментарий: аудит сообщает о сломанном regex и недостатке темы."""

    catalog = ResponseCatalog(
        messages={"unknown_command": "Неизвестная команда", "only": "Только тест оплаты"},
        intents=[IntentRuleExport(intent="broken", response_key="only", patterns=["("])],
    )
    report = ResponseCatalogAuditService(catalog).audit(
        requirements=(CatalogTopicRequirement("need_openai", "OpenAI", ("openai",), 1),)
    )

    assert report.is_ready is False
    assert report.missing_topics == ("need_openai",)
    assert report.invalid_patterns and "broken" in report.invalid_patterns[0]
    assert any(finding.code == "invalid_regex_patterns" for finding in report.findings)


def test_stage79_catalog_regex_examples_compile_after_mass_expansion() -> None:
    """Русский комментарий: выборочные новые regex из Stage 7.9 компилируются."""

    catalog = get_catalog()
    examples = [rule for rule in catalog.intents if rule.intent.startswith("stage79_")][:30]
    assert examples
    for rule in examples:
        for pattern in rule.patterns:
            re.compile(pattern, flags=re.IGNORECASE | re.UNICODE)


def test_catalog_validates_repeated_regex_once_and_preserves_all_findings(monkeypatch) -> None:
    """Сохраняет обе ошибки общего шаблона в исходном порядке правил."""
    compiler = re.compile
    calls = []

    def count_compile(pattern, flags=0):
        """Считает проверки шаблонов в одном проходе аудита."""
        calls.append(pattern)
        return compiler(pattern, flags)

    invalid, valid = "(тест повтора проверки", "тест повтора проверки"
    entries = [("first", invalid), ("second", valid), ("third", invalid), ("fourth", valid)]
    with monkeypatch.context() as patch:
        patch.setattr(re, "compile", count_compile)
        errors = list(invalid_catalog_patterns(entries))
        assert list(invalid_catalog_patterns(reversed(entries))) == list(reversed(errors))
    assert calls == [invalid, valid]
    assert [(intent, pattern) for intent, pattern, error in errors] == [("first", invalid), ("third", invalid)]
    assert errors[0][2] == errors[1][2]
