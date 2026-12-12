# Composite Analysis Engine

Stage 7.8 добавляет единый слой `CompositeAnalysisService`, который объединяет три режима анализа:

1. `message` — свободный текст пользователя проходит через локальный `LocalIntentRouter` и `ResponseCatalog`.
2. `knowledge` — вопрос ищется в локальной базе знаний через regex и token-search.
3. `domain` — сущности системы (`bot`, `user`, `order`, `payment`, `report`, `ai_generation`, `system`) проверяются локальными правилами.

## Главное правило безопасности

Внешний AI не вызывается автоматически. Для AI-ветки одновременно нужны три условия:

```text
allow_external_ai=true
ALLOW_LIVE_AI_CALLS=true
AI_PROVIDER=openai
```

Даже при выполнении этих условий локальный анализ остаётся первым. AI может только пояснить результат, но не принимает критические решения по оплатам, статусам отчётов, privacy, staging-ready или production-ready.

## Пример offline-запроса

```python
from app.services.analysis import CompositeAnalysisRequest, CompositeAnalysisService

service = CompositeAnalysisService()
result = await service.analyze(
    CompositeAnalysisRequest(kind="auto", text="Почему docker compose config падает?")
)

assert result.kind == "knowledge"
assert result.ai_used is False
```

## Пример domain-запроса

```python
result = await service.analyze({
    "kind": "auto",
    "payload": {
        "entity_type": "payment",
        "provider": "yookassa",
        "status": "succeeded",
        "signature_valid": False,
        "amount_mismatch": True,
    },
})

assert result.status == "critical"
```

## Зачем это нужно

Composite layer даёт один контракт для будущей админки, операторской панели, support tooling и API. Вместо нескольких частных сервисов можно отправить один запрос и получить JSON-ready результат:

```text
kind
status
summary
answer_text
source
ai_used
confidence
intent / response_key
signals
hits
safe_metadata
```

## Что не делает сервис

- не вызывает live OpenAI при default-настройках;
- не подменяет payment processing;
- не меняет order/report/payment статусы;
- не раскрывает secrets в safe metadata;
- не присваивает staging-ready без Docker validation.
