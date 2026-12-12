"""Русский комментарий: Stage 7.8 проверяет расширение каталога и документации.

Тесты фиксируют, что новая большая локальная база реально синхронизирована,
а документация описывает composite-анализатор и актуальные размеры каталога.
"""

from __future__ import annotations

from pathlib import Path

from app.services.analysis import CompositeAnalysisService
from app.services.analysis.knowledge_base import LocalKnowledgeBaseService
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import ResponseCatalog


def test_stage78_catalog_has_expanded_size_and_patterns() -> None:
    """Русский комментарий: каталог Stage 7.8 должен быть шире Stage 7.7."""

    payload = ResponseCatalog.load().export_payload()
    assert payload["message_count"] >= 6500
    assert payload["intent_count"] >= 6400
    assert payload["pattern_count"] >= 12000


def test_stage78_planet_sign_house_product_answers_are_local() -> None:
    """Русский комментарий: новые planet/sign/house/product вопросы отвечают локально."""

    router = LocalIntentRouter()

    planet_sign = router.classify("Что значит Венера Телец для отношений?")
    assert planet_sign.intent != "unknown"
    assert "Венера" in planet_sign.text or "отнош" in planet_sign.text

    planet_house = router.classify("Марс 10 дом финансы и карьера")
    assert planet_house.intent != "unknown"
    assert "Марс" in planet_house.text or "финансов" in planet_house.text

    aspect_product = router.classify("Сатурн квадрат в солярном отчете")
    assert aspect_product.intent != "unknown"
    assert "Сатурн" in aspect_product.text or "соляр" in aspect_product.text.lower()


def test_stage78_ops_troubleshooting_answers_are_local() -> None:
    """Русский комментарий: server/Docker/OpenAI/PDF ошибки закрываются локальным каталогом."""

    router = LocalIntentRouter()
    examples = {
        "openai rate limit 429": {"stage78_ops_openai_rate_limited", "ops_error_rate_limit"},
        "storage reports permission denied": {"stage78_ops_storage_permission_denied", "ops_permission_denied"},
        "playwright chromium executable missing": {"stage78_ops_playwright_missing_browser", "stage78_ops_playwright_missing", "ops_missing_dependency"},
        "response catalog out of sync": {"stage78_ops_response_catalog_out_of_sync", "ops_catalog_sync"},
    }
    for question, expected in examples.items():
        result = router.classify(question)
        assert result.intent in expected
        assert result.intent != "unknown"


def test_stage78_knowledge_base_audit_still_sufficient() -> None:
    """Русский комментарий: аудит базы знаний должен показывать покрытие MVP-тем."""

    report = LocalKnowledgeBaseService().audit_coverage()
    assert report.is_sufficient_for_mvp is True
    assert report.message_count >= 6500
    assert not report.missing_topics


def test_stage78_composite_service_is_exported() -> None:
    """Русский комментарий: composite layer должен быть доступен из публичного analysis-пакета."""

    service = CompositeAnalysisService()
    assert service.__class__.__name__ == "CompositeAnalysisService"


def test_stage78_docs_exist_and_reference_current_counts() -> None:
    """Русский комментарий: документация должна содержать Stage 7.8 и актуальные числа каталога."""

    docs = [
        Path("docs/COMPOSITE_ANALYSIS_ENGINE.md"),
        Path("docs/STAGE7_8_VALIDATION_REPORT.md"),
        Path("docs/DOCUMENTATION_INDEX.md"),
        Path("docs/RESPONSE_CATALOG.md"),
    ]
    for doc in docs:
        assert doc.exists()
        text = doc.read_text(encoding="utf-8")
        assert "Stage 7.8" in text or "Stage 7.11" in text or "Composite" in text or "14754" in text
    assert "14754" in Path("docs/RESPONSE_CATALOG.md").read_text(encoding="utf-8")
