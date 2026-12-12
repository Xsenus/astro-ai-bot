# Domain Analysis Engine

## Назначение

`DomainAnalysisService` — это Stage 7.5 слой диагностики, который умеет анализировать не только свободный текст пользователя, но и доменные сущности проекта:

```text
bot
user
order
payment
report
ai_generation
system
```

Главный файл:

```text
app/services/analysis/domain_analyzer.py
```

Сервис нужен, чтобы админка, smoke scripts и будущие support-инструменты могли получать понятные сигналы без обязательного внешнего ИИ.

## Offline-first принцип

Алгоритм всегда начинает с локальных правил:

```text
DomainAnalysisInput
    ↓
normalize entity_type/payload
    ↓
offline rule-set по типу сущности
    ↓
DomainSignal[]
    ↓
status + health_score + summary
    ↓
опциональное AI-резюме только при явном разрешении
```

По умолчанию:

```text
ai_used=false
source=offline_rules
```

Внешний AI не вызывается, если:

```text
allow_external_ai=false
ALLOW_LIVE_AI_CALLS=false
AI_PROVIDER!=openai
```

Даже когда AI включён, локальные правила остаются источником статуса. AI может только кратко объяснить уже найденные сигналы, но не должен менять payment/order/report решения.

## Формат входа

```python
DomainAnalysisInput(
    entity_type="order",
    payload={
        "bot_id": 1,
        "status": "paid",
        "amount": "990.00",
        "currency": "RUB",
        "report_count": 0,
    },
)
```

Можно передать и обычный словарь:

```python
{
    "entity_type": "payment",
    "bot_id": 1,
    "provider": "yookassa",
    "status": "succeeded",
    "signature_valid": False,
}
```

## Формат результата

`DomainAnalysisReport` содержит:

```text
entity_type
status
health_score
summary
signals
ai_used
ai_skipped_reason
ai_summary
source
safe_metadata
```

`signals` — список `DomainSignal`:

```text
code
severity
message
recommendation
source
```

Severity:

```text
info      информационный сигнал
warning   требуется внимание
error     workflow нарушен
critical  блокирующая проблема/security/payment/privacy риск
```

## Что проверяется локально

### Bot

- активный бот без Telegram token при включённом runtime;
- отсутствие active payment provider;
- mock provider в production;
- webhook включён без secret.

### User

- отсутствующий `telegram_id`;
- нет birth profile;
- запрошено удаление данных, но anonymize ещё не выполнен.

### Order

- неизвестный статус;
- отрицательная сумма;
- неизвестная валюта;
- `completed` без `completed_at`;
- paid/completed без отчёта;
- несколько successful payments;
- mismatch `bot_id` связанных user/product/birth_profile.

### Payment

- неизвестный provider;
- неизвестный status;
- successful без provider payment id;
- invalid webhook signature;
- mismatch суммы, валюты, bot_id или order_id.

### Report

- неизвестный status;
- ready без PDF;
- pdf_failed с готовым текстом;
- failed quality check;
- подозрительно короткий платный отчёт;
- запрещённые формулировки: гарантии прибыли, диагнозы, фатализм, 100% результат.

### AI generation

- AI used при выключенных live AI calls;
- cache_hit с fresh input/output tokens;
- превышение token limits;
- слишком высокая cost estimate.

### System

- health/API/DB check failed;
- Docker validation отсутствует;
- staging-ready выставлен без Docker validation.

## Safe metadata

В `safe_metadata` можно выводить только безопасные служебные поля:

```text
bot_id
user_id
order_id
payment_id
report_id
product_code
status
environment/source/stage
```

Нельзя передавать:

```text
Telegram token
webhook secret
payment secret
raw payment payload
OpenAI API key
полный prompt с персональными данными
```

## Тесты

```bash
python -m pytest tests/test_stage7_5_domain_analysis.py -q
```

Покрыты сценарии:

- order bot mismatch и missing report;
- payment invalid webhook signature и invariant mismatch;
- report failed quality и forbidden claim;
- AI generation при выключенном AI;
- system staging-ready без Docker validation;
- unknown entity type;
- AI summary только при явном разрешении;
- provider injection без автоматического AI-вызова.

## Где использовать дальше

Слой можно безопасно подключить к:

- admin report/order/payment detail;
- support dashboard;
- post-smoke summary;
- CI artifact report;
- weekly audit command;
- future Slack/email digest.

Для Stage 7.5 он добавлен как протестированный сервис без изменения бизнес-логики и без live API calls.
