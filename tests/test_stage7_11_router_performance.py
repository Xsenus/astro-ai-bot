"""Русский комментарий: regression-тесты быстрого локального router/index Stage 7.11.

Каталог ответов большой, поэтому важно проверять не только наличие сообщений, но
и то, что unknown/FAQ запросы не требуют полного линейного прохода по всем regex.
"""

from __future__ import annotations

import asyncio
from threading import Event

import pytest

from app.services.analysis import knowledge_base, message_analyzer
from app.services.analysis.cache_control import clear_analysis_runtime_caches
from app.services.analysis.knowledge_base import LocalKnowledgeBaseService
from app.services.content import local_intent
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import DEFAULT_UNKNOWN_RESPONSE_KEY, IntentRuleExport, ResponseCatalog


def test_stage711_router_uses_index_for_unknown_text() -> None:
    """Русский комментарий: неизвестные токены должны давать пустой candidate set и fallback."""

    clear_analysis_runtime_caches()
    router = LocalIntentRouter()
    normalized = router._normalize("кванторный зефир 987654321 без смысла")
    candidates = router._candidate_indexes(normalized)
    result = router.classify("кванторный зефир 987654321 без смысла")

    assert len(candidates) < len(router._index.intents) * 0.1
    assert result.intent == "unknown"


def test_stage711_router_recognizes_pdf_location_question() -> None:
    """Русский комментарий: вопрос «где мой PDF» закрывается локальным ответом без OpenAI."""

    router = LocalIntentRouter()
    result = router.classify("Где мой PDF?")

    assert result.intent == "stage711_report_pdf_where"
    assert "PDF" in result.text
    assert "/my_reports" in result.text


def test_stage711_router_recognizes_openai_cost_cache_question() -> None:
    """Русский комментарий: формулировка про снижение расходов OpenAI ловится локально."""

    router = LocalIntentRouter()
    result = router.classify("Как снизить расходы OpenAI и пользоваться кэшем?")

    assert result.intent == "stage711_ai_cost_reduce_cache"
    assert "OpenAI" in result.text
    assert "cache" in result.text or "кэш" in result.text


def test_stage711_cache_control_clears_large_indexes() -> None:
    """Русский комментарий: cache reset освобождает индексы и позволяет пересобрать их позже."""

    router = LocalIntentRouter()
    assert router._index.intents

    clear_analysis_runtime_caches()
    rebuilt = LocalIntentRouter()

    assert rebuilt._index.intents
    assert rebuilt.classify("Оплатил, но отчёт не пришёл").intent != "unknown"


async def test_telegram_analyzer_constructs_once_without_blocking_the_loop(monkeypatch):
    """Первый запрос и прогрев используют одну сборку в рабочем потоке."""
    message_analyzer.clear_telegram_analyzer()
    entered, release = Event(), Event()
    service = object()
    constructed = []

    def build():
        """Ждёт сигнал от цикла событий, пока второй запрос ждёт анализатор."""
        constructed.append(service)
        entered.set()
        assert release.wait(4), "Сборка анализатора заблокировала цикл событий."
        return service

    monkeypatch.setattr(message_analyzer, "MessageAnalysisService", build)
    tasks = [asyncio.create_task(message_analyzer.get_telegram_analyzer()) for _ in range(2)]
    try:
        assert await asyncio.to_thread(entered.wait, 3)
        assert all(not task.done() for task in tasks)
        release.set()
        assert await asyncio.gather(*tasks) == [service, service]
        assert await message_analyzer.get_telegram_analyzer() is service
        assert constructed == [service]
    finally:
        release.set()
        await asyncio.gather(*tasks, return_exceptions=True)
        message_analyzer.clear_telegram_analyzer()


async def test_exact_faq_answer_does_not_build_the_soft_search_index(monkeypatch):
    """Обычный вопрос получает ответ, пока мягкий поиск ещё не запущен."""
    catalog = ResponseCatalog(
        messages={DEFAULT_UNKNOWN_RESPONSE_KEY: "Открой меню.", "payment_status": "Проверь статус платежа."},
        intents=[IntentRuleExport("payment_status", "payment_status", ["оплата"])],
    )
    monkeypatch.setattr(local_intent, "get_catalog", lambda: catalog)
    router = LocalIntentRouter()
    knowledge = LocalKnowledgeBaseService(catalog=catalog, router=router)
    analyzer = message_analyzer.MessageAnalysisService(router=router, knowledge_base=knowledge)

    answer = await analyzer.analyze_text("оплата")

    assert answer.answer_text == catalog.get("payment_status")
    assert knowledge._index is None
    await knowledge.prepare_search()
    assert knowledge._index is not None


@pytest.mark.parametrize("phase", ["classify", "search"])
async def test_warm_catalog_lookup_leaves_the_event_loop_available(monkeypatch, phase):
    """Запросы Telegram могут продолжаться, пока поиск ответа занят в рабочем потоке."""
    catalog = ResponseCatalog(messages={DEFAULT_UNKNOWN_RESPONSE_KEY: "Открой меню."}, intents=[])
    monkeypatch.setattr(local_intent, "get_catalog", lambda: catalog)
    router = LocalIntentRouter()
    knowledge = LocalKnowledgeBaseService(catalog=catalog, router=router)
    await knowledge.prepare_search()
    analyzer = message_analyzer.MessageAnalysisService(router=router, knowledge_base=knowledge)
    target = router if phase == "classify" else knowledge
    original = getattr(target, phase)
    entered, release = Event(), Event()

    def slow_lookup(*args, **kwargs):
        """Дожидается действия, запланированного в основном цикле."""
        entered.set()
        assert release.wait(3), "Поиск ответа удерживал цикл событий."
        return original(*args, **kwargs)

    monkeypatch.setattr(target, phase, slow_lookup)
    request = asyncio.create_task(analyzer.analyze_text("зябрька"))
    try:
        assert await asyncio.to_thread(entered.wait, 2)
        assert not request.done()
        release.set()
        result = await request
        assert result.answer_text == "Открой меню." and not result.ai_used
    finally:
        release.set()
        await asyncio.gather(request, return_exceptions=True)


def test_soft_search_preserves_priority_when_common_postings_exceed_the_cap(monkeypatch):
    """Проверяет прежний порядок кандидатов на слове с большим числом совпадений."""
    catalog = ResponseCatalog(
        messages={
            "zz": "общий", "cc": "общий", "xx": "редкий",
            "bb": "общий", "aa": "общий", "yy": "редкий общий",
        },
        intents=[
            IntentRuleExport(f"rule_{position}", "unused", [pattern])
            for position, pattern in enumerate(["общий"] * 4 + ["общий редкий", "редкий"])
        ],
    )
    monkeypatch.setattr(local_intent, "get_catalog", lambda: catalog)
    monkeypatch.setattr(knowledge_base, "_MAX_KNOWLEDGE_RULE_CANDIDATES", 3)
    monkeypatch.setattr(knowledge_base, "_MAX_KNOWLEDGE_MESSAGE_CANDIDATES", 3)
    service = LocalKnowledgeBaseService(catalog=catalog)
    index = service._get_index()
    query = {"общий", "редкий"}

    assert service._ranked_rule_candidates(query, index) == {0, 1, 2}
    assert service._ranked_message_candidates(query, index) == {"aa", "bb", "cc"}
