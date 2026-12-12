"""Русский комментарий: Stage 7.7 проверяет расширенную локальную базу ответов.

Тесты подтверждают, что новые астрологические, операционные, платёжные и
security/readiness ответы доступны локально без OpenAI.
"""

from __future__ import annotations

from app.services.analysis.knowledge_base import LocalKnowledgeBaseService
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import ResponseCatalog


def test_stage7_7_response_catalog_size_and_sync():
    """Русский комментарий: каталог должен быть значительно шире Stage 7.6."""
    payload = ResponseCatalog.load().export_payload()
    assert payload["message_count"] >= 1800
    assert payload["intent_count"] >= 1700
    assert payload["pattern_count"] >= 3200


def test_stage7_7_astrology_house_and_aspect_answers_are_local():
    """Русский комментарий: знаки в домах и аспекты отвечают через regex-router."""
    router = LocalIntentRouter()

    sign_house = router.classify("Что значит Овен в 7 доме?")
    assert sign_house.intent in {"knowledge_sign_aries_house_7", "combo_aries_house_7"}
    assert "Овен" in sign_house.text
    assert "7" in sign_house.text and "дом" in sign_house.text

    aspect = router.classify("Расскажи про Венера квадрат")
    assert aspect.intent in {"knowledge_aspect_venus_square", "astrology_aspects"}
    assert "Аспект" in aspect.text or "Венера" in aspect.text or "Аспекты" in aspect.text


def test_stage7_7_ops_payment_security_answers_are_local():
    """Русский комментарий: troubleshooting/readiness вопросы не уходят во внешний AI."""
    router = LocalIntentRouter()

    assert router.classify("docker compose config падает").intent in {"ops_troubleshooting_compose_config", "ops_docker_build"}
    assert router.classify("YooKassa invalid signature 403").intent in {"provider_yookassa_invalid_signature", "yookassa"}
    assert router.classify("Как сделать secret rotation?").intent == "security_faq_secret_rotation"
    assert router.classify("Можно ставить staging ready?").intent == "status_explain_staging_ready"


def test_stage7_7_knowledge_base_finds_new_catalog_entries():
    """Русский комментарий: LocalKnowledgeBaseService ищет по новому каталогу без сети."""
    service = LocalKnowledgeBaseService()
    result = service.search("у меня smoke_ai report упал и pdf не создался", limit=3)
    assert result
    joined = "\n".join(match.text.lower() for match in result)
    assert "ai_provider=mock" in joined or "pdf" in joined or "quality" in joined
