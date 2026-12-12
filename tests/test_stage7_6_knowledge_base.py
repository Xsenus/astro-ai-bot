"""Русский комментарий: тесты Stage 7.6 для локальной базы знаний без OpenAI.

Проверяем, что расширенный каталог ответов действительно работает как поисковая
база: распознаёт прямые intent, находит близкие ответы по словам, не вызывает
внешний AI без явного разрешения и умеет проверять полноту обязательных тем.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.config import settings
from app.services.analysis.knowledge_base import KnowledgeBaseHit, LocalKnowledgeBaseService


@dataclass
class FakeSummaryProvider:
    """Русский комментарий: тестовый внешний summarizer без сети."""

    called: bool = False

    async def summarize(self, question: str, local_answer: str, hits: list[KnowledgeBaseHit]) -> str:
        """Русский комментарий: вернуть маркированный ответ и отметить факт вызова."""
        self.called = True
        return f"AI-SUMMARY: {local_answer[:80]} / hits={len(hits)} / question={question[:20]}"


def test_knowledge_base_regex_search_finds_payment_duplicate():
    """Русский комментарий: прямой regex intent должен давать высокий score."""
    service = LocalKnowledgeBaseService()
    hits = service.search("У меня деньги списались два раза, что делать?", limit=3)
    assert hits
    assert hits[0].response_key == "faq_payment_duplicate"
    assert hits[0].score >= 100
    assert hits[0].matched_patterns


def test_knowledge_base_token_search_finds_ops_answer_without_regex():
    """Русский комментарий: мягкий token-search закрывает неточные формулировки."""
    service = LocalKnowledgeBaseService()
    hits = service.search("контейнер собрался, но база не отвечает и health db красный", limit=5)
    assert any("health" in hit.response_key or "docker_health" in hit.response_key for hit in hits)
    assert all(hit.text for hit in hits)


async def test_answer_does_not_use_external_ai_by_default(monkeypatch):
    """Русский комментарий: неизвестный текст не должен уходить во внешний AI автоматически."""
    service = LocalKnowledgeBaseService()
    provider = FakeSummaryProvider()
    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    answer = await service.answer("совсем новый странный вопрос без совпадений", external_summary_provider=provider)
    assert answer.used_external_ai is False
    assert provider.called is False
    assert answer.response_key == "unknown_command"


async def test_answer_uses_external_summary_only_when_all_gates_are_open(monkeypatch):
    """Русский комментарий: AI-резюме допустимо только при явном allow_external_ai."""
    service = LocalKnowledgeBaseService()
    provider = FakeSummaryProvider()
    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    answer = await service.answer(
        "как снизить расходы openai и пользоваться кэшем",
        allow_external_ai=True,
        external_summary_provider=provider,
    )
    assert answer.used_external_ai is True
    assert provider.called is True
    assert answer.answer_text.startswith("AI-SUMMARY:")


async def test_answer_refuses_external_summary_when_live_ai_disabled(monkeypatch):
    """Русский комментарий: даже allow_external_ai не работает при ALLOW_LIVE_AI_CALLS=false."""
    service = LocalKnowledgeBaseService()
    provider = FakeSummaryProvider()
    monkeypatch.setattr(settings, "allow_live_ai_calls", False)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    answer = await service.answer(
        "как снизить расходы openai и пользоваться кэшем",
        allow_external_ai=True,
        external_summary_provider=provider,
    )
    assert answer.used_external_ai is False
    assert provider.called is False
    assert "OpenAI" in answer.answer_text or "кэш" in answer.answer_text


def test_catalog_coverage_report_is_sufficient_for_mvp():
    """Русский комментарий: расширенный каталог должен закрывать обязательные темы MVP."""
    report = LocalKnowledgeBaseService().audit_coverage()
    assert report.message_count >= 650
    assert report.intent_count >= 600
    assert report.pattern_count >= 1000
    assert report.missing_topics == ()
    assert report.is_sufficient_for_mvp is True


def test_catalog_contains_deep_astrology_and_ops_answers():
    """Русский комментарий: база содержит не только FAQ, но и астрологию/операционные кейсы."""
    service = LocalKnowledgeBaseService()
    examples = [
        "что значит плутон в вип отчете",
        "как трактовать 10 дом в финансах",
        "квадрат в отношениях это плохо?",
        "alembic упал на сервере",
        "надо сделать restore backup на staging",
    ]
    answers = [service.search(example, limit=1)[0].text for example in examples]
    assert any("Плутон" in answer for answer in answers)
    assert any("10-й дом" in answer for answer in answers)
    assert any("квадрат" in answer.lower() for answer in answers)
    assert any("Alembic" in answer for answer in answers)
    assert any("Restore" in answer or "restore" in answer for answer in answers)
