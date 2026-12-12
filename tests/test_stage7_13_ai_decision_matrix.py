"""Русский комментарий: Stage 7.13 тестирует единый decision layer для AI/offline режимов."""

from __future__ import annotations

import copy
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.config import settings
from app.services.ai.decision import AIExecutionContext, AIExecutionDecisionService
from app.services.ai.mock_provider import MockAIProvider
from app.services.ai.openai_provider import OpenAIProvider
from app.services.ai.report_generator import ReportGenerator
from app.services.analysis.ai_mode_matrix import AIModeMatrixService
from scripts.build_ai_mode_matrix import build_markdown, build_payload


def test_ai_decision_blocks_live_ai_when_disabled() -> None:
    """Русский комментарий: live=false всегда переводит OpenAI provider в локальный шаблон."""

    decision = AIExecutionDecisionService().decide(
        AIExecutionContext(
            product_code="vip_all_reports",
            provider_name="openai",
            call_policy="openai_only",
            allow_live_ai_calls=False,
            external_product_codes=frozenset({"vip_all_reports"}),
        )
    )

    assert decision.should_call_external_ai is False
    assert decision.generation_source == "local_template"
    assert "live_ai_disabled" in decision.reason_codes
    assert decision.cost_risk == "zero_external_cost"


def test_ai_decision_allows_only_hybrid_allowlisted_product() -> None:
    """Русский комментарий: hybrid не пускает обычные продукты во внешний AI."""

    service = AIExecutionDecisionService()
    finance = service.decide(
        AIExecutionContext(
            product_code="finance_report",
            provider_name="openai",
            call_policy="hybrid",
            allow_live_ai_calls=True,
            external_product_codes=frozenset({"vip_all_reports"}),
        )
    )
    vip = service.decide(
        AIExecutionContext(
            product_code="vip_all_reports",
            provider_name="openai",
            call_policy="hybrid",
            allow_live_ai_calls=True,
            external_product_codes=frozenset({"vip_all_reports"}),
        )
    )

    assert finance.should_call_external_ai is False
    assert finance.generation_source == "local_template"
    assert "hybrid_product_not_allowlisted" in finance.reason_codes
    assert vip.should_call_external_ai is True
    assert vip.generation_source == "external_provider"
    assert vip.provider_kind == "openai"


@pytest.mark.parametrize(
    ("context", "source", "reason"),
    [
        (AIExecutionContext(product_code="vip_all_reports", cache_hit=True, provider_name="openai", call_policy="openai_only", allow_live_ai_calls=True), "application_cache", "cache_hit"),
        (AIExecutionContext(product_code="finance_report", operation="resend", provider_name="openai", call_policy="openai_only", allow_live_ai_calls=True), "local_status_flow", "resend_or_status_check"),
        (AIExecutionContext(product_code="child_report", operation="pdf_rerender", provider_name="openai", call_policy="openai_only", allow_live_ai_calls=True), "pdf_rerender", "pdf_rerender_only"),
        (AIExecutionContext(product_code="finance_report", existing_report_status="failed_quality_check", provider_name="openai", call_policy="openai_only", allow_live_ai_calls=True), "blocked", "quality_failed_no_auto_retry"),
    ],
)
def test_ai_decision_zero_cost_terminal_paths(context: AIExecutionContext, source: str, reason: str) -> None:
    """Русский комментарий: terminal-path сценарии не запускают новый OpenAI запрос."""

    decision = AIExecutionDecisionService().decide(context)

    assert decision.should_call_external_ai is False
    assert decision.generation_source == source
    assert reason in decision.reason_codes


def test_ai_decision_matrix_all_cases_pass() -> None:
    """Русский комментарий: документационная матрица AI режимов остаётся зелёной."""

    rows = AIModeMatrixService().assert_all_passed()

    assert len(rows) >= 8
    assert any(row["actual_external_ai"] is True for row in rows)
    assert all(row["passed"] for row in rows)


def test_ai_mode_matrix_docs_payload_and_markdown_are_safe() -> None:
    """Русский комментарий: генератор docs не содержит секретов и фиксирует expected/actual."""

    payload = build_payload()
    markdown = build_markdown(payload)

    assert payload["all_passed"] is True
    assert "sk-" not in markdown
    assert "ALLOW_LIVE_AI_CALLS=false" in markdown
    assert "hybrid_vip_allowlisted" in markdown


def test_report_generator_uses_ai_decision_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: ReportGenerator выбирает provider через общий decision service."""

    generator = ReportGenerator(session=None)  # type: ignore[arg-type]
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "ai_call_policy", "hybrid")
    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_external_product_codes", "vip_all_reports")

    local_provider, local_decision = generator.get_provider_decision("finance_report")
    vip_provider, vip_decision = generator.get_provider_decision("vip_all_reports")

    assert isinstance(local_provider, MockAIProvider)
    assert local_decision.should_call_external_ai is False
    assert isinstance(vip_provider, OpenAIProvider)
    assert vip_decision.should_call_external_ai is True


def test_decision_to_dict_has_only_safe_explainable_fields() -> None:
    """Русский комментарий: metadata решения можно писать в admin logs без секретов."""

    decision = AIExecutionDecisionService().decide(
        AIExecutionContext(
            product_code="vip_all_reports",
            provider_name="openai",
            call_policy="hybrid",
            allow_live_ai_calls=True,
            external_product_codes=frozenset({"vip_all_reports"}),
        )
    )
    payload = decision.to_dict()

    assert payload["should_call_external_ai"] is True
    assert "reason_codes" in payload
    assert "api_key" not in str(payload).lower()
    assert "prompt" not in str(payload).lower()


def test_ai_mode_matrix_can_be_evaluated_from_custom_cases() -> None:
    """Русский комментарий: matrix service принимает custom cases без изменения defaults."""

    service = AIModeMatrixService()
    cases = service.default_cases()
    copied = copy.deepcopy(cases[:1])
    rows = service.evaluate_cases(copied)

    assert len(rows) == 1
    assert rows[0]["case_id"] == cases[0].case_id
    assert rows[0]["passed"] is True


def test_chunked_pytest_retries_transient_sigterm(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: chunked runner повторяет transient SIGTERM и не скрывает стабильные ошибки."""

    from scripts import run_tests_chunked

    calls: list[int] = []
    monkeypatch.setattr(run_tests_chunked, "discover_test_files", lambda root=run_tests_chunked.ROOT: ["tests/fake_test.py"])

    def fake_run_one_chunk(*args, **kwargs):
        """Русский комментарий: первый запуск имитирует SIGTERM, второй проходит."""

        calls.append(1)
        return -15 if len(calls) == 1 else 0

    monkeypatch.setattr(run_tests_chunked, "run_one_chunk", fake_run_one_chunk)
    assert run_tests_chunked.run_chunks(chunk_size=1, retries=1, timeout_seconds=1) == 0
    assert len(calls) == 2


def test_chunked_pytest_propagates_failure_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: retry не маскирует настоящую ошибку теста."""

    from scripts import run_tests_chunked

    monkeypatch.setattr(run_tests_chunked, "discover_test_files", lambda root=run_tests_chunked.ROOT: ["tests/fake_test.py"])
    run = Mock(return_value=7)
    monkeypatch.setattr(run_tests_chunked, "run_one_chunk", run)
    assert run_tests_chunked.run_chunks(chunk_size=1, retries=1, timeout_seconds=1) == 7
    run.assert_called_once()


def test_chunked_files_and_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Собирает оба стандартных шаблона pytest и блокирует внешние вызовы."""
    from scripts import run_tests_chunked

    nested = tmp_path / "tests" / "nested"
    nested.mkdir(parents=True)
    for name in ("order_test.py", "test_pdf_test.py", "helpers.py"):
        (nested / name).touch()
    assert run_tests_chunked.discover_test_files(tmp_path) == [
        "tests/nested/order_test.py", "tests/nested/test_pdf_test.py"
    ]
    monkeypatch.setenv("DATABASE_URL", "unexpected")
    monkeypatch.setenv("ALLOW_LIVE_PAYMENT_CALLS", "true")
    monkeypatch.setenv("TELEGRAM_STARS_LIVE_PILOT", "[1,2]")
    env = run_tests_chunked._base_env()
    assert env["DATABASE_URL"] == "sqlite+aiosqlite:///:memory:"
    assert env["ALLOW_LIVE_PAYMENT_CALLS"] == "false"
    assert env["TELEGRAM_STARS_LIVE_PILOT"] == "null"
