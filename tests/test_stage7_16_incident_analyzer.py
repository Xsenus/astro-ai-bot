"""Русский комментарий: тесты локального анализатора инцидентов Stage 7.16."""

from __future__ import annotations

from app.services.analysis.incident_analyzer import IncidentAnalysisRequest, IncidentAnalyzerService


def test_incident_analyzer_detects_docker_missing_without_openai() -> None:
    """Русский комментарий: Docker-блокер должен распознаваться локально и без AI."""

    report = IncidentAnalyzerService().analyze(
        "[preflight] FAIL docker command not found. Install Docker before running Docker validation."
    )
    assert report.status == "critical"
    assert report.severity == "critical"
    assert report.ai_used is False
    assert report.openai_required is False
    assert report.signals[0].code == "docker_command_missing"
    assert "docker" in report.safe_metadata["components"]


def test_incident_analyzer_redacts_secrets_from_evidence_and_command() -> None:
    """Русский комментарий: секреты не должны попадать в evidence или command metadata."""

    text = "OPENAI_API_KEY=sk-testsecret1234567890 ModuleNotFoundError: No module named 'asyncpg' postgres://user:pass@host/db"
    report = IncidentAnalyzerService().analyze(
        IncidentAnalysisRequest(text=text, command="curl postgres://user:pass@host/db", allow_external_ai=True)
    )
    encoded = str(report.to_dict())
    assert "sk-testsecret" not in encoded
    assert "user:pass" not in encoded
    assert "[REDACTED]" in encoded
    assert report.ai_used is False
    assert report.ai_skipped_reason in {
        "external_ai_disabled_by_runtime_settings",
        "external_ai_not_required_for_local_incident_rules",
    }


def test_incident_analyzer_detects_multiple_payment_signals() -> None:
    """Русский комментарий: webhook mismatch и подпись должны давать несколько сигналов."""

    report = IncidentAnalyzerService().analyze(
        {
            "text": "POST webhook -> 403 invalid signature; payment processing failed: amount mismatch currency mismatch bot_id mismatch",
            "context": {"provider": "yookassa", "bot_id": 1, "unsafe": "drop-me"},
        }
    )
    codes = {signal.code for signal in report.signals}
    assert "webhook_invalid_signature" in codes
    assert "payment_amount_currency_mismatch" in codes
    assert report.severity == "error"
    assert report.safe_metadata["context_keys"] == ["bot_id", "provider"]


def test_incident_analyzer_ok_for_unknown_clean_text() -> None:
    """Русский комментарий: если известных проблем нет, отчёт остаётся ok."""

    report = IncidentAnalyzerService().analyze("Local validation passed. All smoke scripts completed successfully.")
    assert report.status == "ok"
    assert report.severity == "info"
    assert report.signals == ()
    assert report.summary.startswith("Локальный анализатор")


def test_incident_analyzer_detects_ai_and_telegram_disabled_as_info() -> None:
    """Русский комментарий: отключённые live-вызовы в staging считаются информационным сигналом."""

    report = IncidentAnalyzerService().analyze("ALLOW_LIVE_AI_CALLS=false and Telegram delivery simulated because ALLOW_LIVE_TELEGRAM_CALLS=false")
    codes = {signal.code for signal in report.signals}
    assert {"openai_live_blocked", "telegram_live_blocked"}.issubset(codes)
    assert report.severity == "info"
    assert report.openai_required is False
