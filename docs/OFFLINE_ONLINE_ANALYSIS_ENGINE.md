# Offline/Online analysis engine

## Назначение

Слой анализа сообщений нужен, чтобы система одинаково работала:

```text
без внешнего ИИ -> локальные правила, каталог ответов, шаблоны, кэш
с подключённым ИИ -> те же локальные правила сначала, внешний AI только как явный fallback
```

Главный файл:

```text
app/services/analysis/message_analyzer.py
```

Вспомогательные dataclass-объекты:

```text
app/services/analysis/base.py
```

## Почему это важно

Telegram-бот получает много сообщений, которые не требуют генеративной модели:

- «где отчёт?»;
- «оплатил два раза»;
- «пришли PDF ещё раз»;
- «что такое асцендент?»;
- «как удалить данные?»;
- «Овен и финансы?».

Отправлять такие вопросы в OpenAI дорого, медленно и хуже для приватности. Поэтому сначала используется
локальная база `docs/response_catalog.json`.

Точный поиск, мягкий поиск и сбор локального ответа выполняются в отдельном пуле из двух рабочих потоков. Длинный запрос оставляет цикл обработки свободным для команд Telegram, шагов анкеты и событий оплаты. При запуске бот подготавливает индекс в фоне.

## Алгоритм анализа

```text
message text
    ↓
нормализация текста
    ↓
LocalIntentRouter
    ├─ intent найден
    │    └─ вернуть ResponseCatalog answer, ai_used=false
    ↓
unknown
    ├─ allow_external_ai=false
    │    └─ вернуть unknown fallback, ai_used=false
    ↓
external AI requested
    ├─ ALLOW_LIVE_AI_CALLS=false или AI_PROVIDER!=openai
    │    └─ вернуть unknown fallback, ai_used=false
    ↓
external AI allowed
    └─ вызвать provider, распарсить JSON, вернуть ai_used=true
```

По умолчанию в `.env`:

```env
AI_PROVIDER=mock
ALLOW_LIVE_AI_CALLS=false
```

Значит, внешний AI не вызывается.

## Формат результата

`AnalysisResult` содержит:

```text
intent
response_key
answer_text
confidence
source
ai_used
ai_skipped_reason
needs_human_support
suggested_actions
safe_metadata
```

Это удобно для логов, админки и Telegram handlers: обработчик видит, откуда пришёл ответ, и может показать
нужные кнопки без повторной классификации.

## Safe metadata

В `safe_metadata` разрешены только безопасные служебные поля:

```text
bot_id
user_id
language
product_code
conversation_stage
provider/model/finish_reason для AI fallback
```

Запрещено передавать туда:

- Telegram bot token;
- payment secret;
- webhook secret;
- raw payment payload;
- полные prompt payloads;
- персональные документы.

## Как подключён Telegram fallback

`app/bot/handlers/support.py` использует `MessageAnalysisService` в конце цепочки handlers:

```text
commands/callback/FSM first
support fallback last
```

Это значит, что свободный текст пользователя получает локальный ответ, а активные сценарии профиля/оплаты не
ломаются.

## Как тестировать

```bash
python -m pytest tests/test_stage7_4_analysis_catalog_docs.py -q
```

Проверяются три режима:

1. локальный intent выигрывает даже при разрешённом AI;
2. неизвестный вопрос не вызывает AI по умолчанию;
3. injected AI provider используется только при явном разрешении и runtime-флагах.


## Анализ доменных сущностей

Для заказов, платежей, отчётов, AI-событий и системных payload используется отдельный сервис:

```text
app/services/analysis/domain_analyzer.py
```

Он строит `DomainAnalysisReport` с `DomainSignal[]`, health score и рекомендациями. Внешний AI может только объяснить локальные сигналы, но не меняет критические решения по оплате, отчёту, privacy или staging-ready. Подробности: `docs/DOMAIN_ANALYSIS_ENGINE.md`.

## Stage 7.6 search layer

`MessageAnalysisService` остаётся первым безопасным анализатором пользовательских сообщений. Для расширенного поиска по базе ответов используется `LocalKnowledgeBaseService`: он возвращает top hits, confidence и может подключить внешнее AI-резюме только при явном разрешении и включённом `ALLOW_LIVE_AI_CALLS=true`.
