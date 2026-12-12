"""Русский комментарий: Stage 7.8 проверяет мягкий knowledge-search и автодокументацию кода."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.analysis.base import AnalysisContext
from app.services.analysis.knowledge_base import LocalKnowledgeBaseService
from app.services.analysis.message_analyzer import MessageAnalysisService
from app.services.content.local_intent import LocalIntent
from app.services.content.response_catalog import DEFAULT_UNKNOWN_RESPONSE_KEY, ResponseCatalog


class AlwaysUnknownRouter:
    """Русский комментарий: fake-router нужен, чтобы изолированно проверить token-search ветку."""

    def __init__(self, catalog: ResponseCatalog) -> None:
        """Русский комментарий: сохраняет каталог для unknown fallback ответа."""

        self.catalog = catalog

    def classify(self, text: str | None) -> LocalIntent:
        """Русский комментарий: всегда возвращает unknown, не используя regex."""

        return LocalIntent(
            intent="unknown",
            response_key=DEFAULT_UNKNOWN_RESPONSE_KEY,
            text=self.catalog.get(DEFAULT_UNKNOWN_RESPONSE_KEY),
        )


@pytest.mark.asyncio
async def test_message_analyzer_uses_local_knowledge_base_before_unknown_fallback() -> None:
    """Русский комментарий: если regex не сработал, анализатор должен попробовать локальный поиск."""

    catalog = ResponseCatalog(
        messages={
            DEFAULT_UNKNOWN_RESPONSE_KEY: "Локальный fallback без OpenAI.",
            "kb_pdf_archive_restore": "PDF архив заказа можно восстановить через /my_reports без повторной AI-генерации.",
        },
        intents=[],
    )
    router = AlwaysUnknownRouter(catalog)
    knowledge_base = LocalKnowledgeBaseService(catalog=catalog, router=router)  # type: ignore[arg-type]
    service = MessageAnalysisService(router=router, knowledge_base=knowledge_base)  # type: ignore[arg-type]

    result = await service.analyze_text(
        "как восстановить pdf архив заказа",
        context=AnalysisContext(bot_id=7, user_id=11, conversation_stage="support"),
        allow_external_ai=False,
    )

    assert result.source == "local_knowledge_base"
    assert result.ai_used is False
    assert result.response_key == "kb_pdf_archive_restore"
    assert "повторной AI-генерации" in result.answer_text
    assert result.safe_metadata["bot_id"] == 7
    assert result.safe_metadata["hit_count"] >= 1


@pytest.mark.asyncio
async def test_message_analyzer_keeps_unknown_when_knowledge_hits_are_absent() -> None:
    """Русский комментарий: без сильного совпадения бот остаётся в безопасном offline fallback."""

    catalog = ResponseCatalog(
        messages={
            DEFAULT_UNKNOWN_RESPONSE_KEY: "Локальный fallback без OpenAI.",
            "kb_payment": "Оплата проверяется по order_id, bot_id, сумме и валюте.",
        },
        intents=[],
    )
    router = AlwaysUnknownRouter(catalog)
    knowledge_base = LocalKnowledgeBaseService(catalog=catalog, router=router)  # type: ignore[arg-type]
    service = MessageAnalysisService(router=router, knowledge_base=knowledge_base)  # type: ignore[arg-type]

    result = await service.analyze_text("совсем посторонний вопрос про сад", allow_external_ai=False)

    assert result.source == "local_unknown_fallback"
    assert result.intent == "unknown"
    assert result.ai_used is False
    assert result.ai_skipped_reason == "external_ai_not_requested"
    assert result.safe_metadata["weak_hit_count"] == 0


def test_stage78_response_catalog_has_new_operational_and_astrology_answers() -> None:
    """Русский комментарий: фиксирует рост базы ответов и наличие новых Stage 7.8 тематик."""

    catalog = ResponseCatalog.load(Path("docs/response_catalog.json"))
    payload = catalog.export_payload()

    assert payload["message_count"] >= 4400
    assert payload["intent_count"] >= 4300
    assert payload["pattern_count"] >= 8500
    assert "Runbook для «Docker build failed»" in catalog.get("ops_docker_build_failed_runbook")
    assert "Совместимость Овен и Рыбы" in catalog.get("compat_aries_pisces")
    assert "Ретроградный Меркурий" in catalog.get("retrograde_mercury_finance_report")
    assert "Луна без курса" in catalog.get("phase_void_moon_vip_all_reports")


def test_build_code_reference_cli_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: проверяет лёгкую запись справочника без полного сканирования проекта."""

    from scripts import build_code_reference

    module_path = tmp_path / "mini.py"
    module_path.write_text(
        '"""Русский комментарий: мини-модуль."""\n\n'
        'def hello():\n    """Русский комментарий: функция hello."""\n    return 1\n',
        encoding="utf-8",
    )
    reference = build_code_reference.collect_module(module_path)
    content = build_code_reference.render_reference([reference])
    output_path = tmp_path / "CODE_REFERENCE.md"
    output_path.write_text(content, encoding="utf-8")

    assert "# Справочник по коду ASTRO AI" in output_path.read_text(encoding="utf-8")
    assert "mini.py" in content
    assert "hello" in content


def test_build_code_reference_helpers_on_tiny_module(tmp_path: Path) -> None:
    """Русский комментарий: покрывает чистые helper-функции справочника без зависимости от всего проекта."""

    from scripts import build_code_reference

    module_path = tmp_path / "tiny.py"
    module_path.write_text(
        '"""Русский комментарий: тестовый модуль."""\n\n'
        'class Demo:\n    """Русский комментарий: тестовый класс."""\n\n'
        '    def method(self):\n        """Русский комментарий: тестовый метод."""\n        return 1\n\n'
        'async def async_demo():\n    """Русский комментарий: async demo."""\n    return 2\n',
        encoding="utf-8",
    )

    reference = build_code_reference.collect_module(module_path)
    rendered = build_code_reference.render_reference([reference])

    assert build_code_reference.first_sentence("\n Русский комментарий: первая строка.\n вторая") == "Русский комментарий: первая строка."
    assert reference.module_summary == "Русский комментарий: тестовый модуль."
    assert {symbol.kind for symbol in reference.symbols} == {"class", "def", "async def"}
    assert "tiny.py" in rendered
    assert "async_demo" in rendered
