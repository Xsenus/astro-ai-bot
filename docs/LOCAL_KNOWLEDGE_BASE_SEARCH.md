# Локальная база знаний и поиск ответов

## Назначение

Stage 7.6 добавляет слой `LocalKnowledgeBaseService`, который работает поверх `docs/response_catalog.json` и помогает системе отвечать на свободные сообщения без автоматического обращения к OpenAI.

Слой нужен для трёх задач:

1. дать пользователю готовый безопасный ответ, если сообщение похоже на FAQ, поддержку, оплату, отчёт, privacy, Docker/staging или астрологический термин;
2. найти близкий ответ даже тогда, когда точное regex-правило не сработало;
3. проверить полноту каталога по обязательным темам MVP.

## Алгоритм ответа

```text
сообщение пользователя
    ↓
LocalIntentRouter regex rules
    ├─ найден intent → вернуть готовый ответ
    └─ unknown
         ↓
LocalKnowledgeBaseService token-search
    ├─ найден близкий ответ с достаточным score → вернуть его
    └─ нет хорошего совпадения → unknown fallback
```

Внешний AI может быть использован только как дополнительное резюме и только если одновременно:

```text
allow_external_ai=true
ALLOW_LIVE_AI_CALLS=true
AI_PROVIDER=openai
external_summary_provider передан явно
```

Даже в таком режиме решение по платежам, отчётам, статусам, webhook, privacy и staging-ready остаётся локальным и воспроизводимым.

## Что хранится в каталоге

Текущий каталог содержит:

```text
6554 prepared messages
6506 intents
12802 regex patterns
```

Покрытые группы:

- onboarding и меню;
- профиль рождения;
- ошибки даты, времени, города;
- продукты и цены;
- платежи, возвраты, дубликаты, pending;
- YooKassa, Prodamus, Telegram Stars;
- webhook security;
- AI disabled/enabled/cache/cost;
- OpenAI cost minimization;
- privacy, anonymization, delete request;
- Docker, Alembic, healthchecks, smoke scripts, logs;
- backup, restore, rollback;
- staging/production readiness;
- планеты, дома, аспекты, стихии, модальности;
- 12 знаков и продуктовые сценарии.

## Аудит полноты

`LocalKnowledgeBaseService.audit_coverage()` проверяет обязательные темы:

```text
onboarding, profile, birth, payment, refund, report, pdf, privacy,
delete, openai, cache, yookassa, prodamus, telegram, stars, staging,
production, backup, restore, rollback, docker, alembic, health, webhook,
zodiac, planet, house, aspect, finance, relationship, child, solar, vip
```

Для MVP каталог считается достаточным, если:

```text
missing_topics пустой
message_count >= 500
intent_count >= 450
```

## Ограничения

Локальная база знаний не заменяет поддержку по нестандартным кейсам. Если вопрос не распознан, система должна дать безопасный fallback и предложить `/support`, а не отправлять текст пользователя в OpenAI автоматически.

## Stage 7.8 note

Поиск работает по каталогу `6554 / 6506 / 12802` и остаётся offline-first. CompositeAnalysisService использует этот слой для auto/knowledge сценариев.
