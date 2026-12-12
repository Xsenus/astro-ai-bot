# Минимизация обращений к OpenAI API

## Цель

Пользователь должен получить понятный ответ или готовый отчёт с минимально возможным числом внешних AI-запросов. Внешний API не является универсальным обработчиком Telegram-сообщений: он используется только там, где персональная генерация действительно добавляет ценность.

Базовый принцип:

```text
сначала конечный автомат и локальные правила
затем готовый каталог ответов
затем локальный шаблонный генератор
затем application cache
и только после этого — разрешённый внешний AI
```

## Матрица маршрутизации

| Сценарий | Источник ответа | OpenAI-вызов |
|---|---|---:|
| `/start`, меню, кнопки, FSM-сбор профиля | handlers + ResponseCatalog | 0 |
| Валидация имени, даты, времени и города | локальные функции | 0 |
| FAQ, поддержка, статусы, ошибки | LocalIntentRouter + ResponseCatalog | 0 |
| Создание заказа, оплата, webhook | payment services | 0 |
| Повторный webhook | идемпотентный processing | 0 |
| Повторная отправка PDF | существующий файл | 0 |
| Повторный рендер PDF после `pdf_failed` | сохранённый текст | 0 |
| Бесплатный mini report | local template/mock | 0 |
| Обычный платный продукт в default hybrid | local template | 0 |
| Тот же bot/profile/product/prompt/model | application cache | 0 |
| Уникальный allowlisted premium report | OpenAI при явном разрешении | максимум 1 |
| Ошибка внешнего provider | local template fallback | без повторного API-вызова |
| Ручная admin-регенерация | cache bypass по явному действию | возможно 1 |

## Настройки по умолчанию

```env
AI_PROVIDER=mock
AI_CALL_POLICY=hybrid
AI_EXTERNAL_PRODUCT_CODES=vip_all_reports
AI_CACHE_ENABLED=true
AI_CACHE_TTL_DAYS=365
AI_FALLBACK_CACHE_TTL_HOURS=6
AI_MAX_RETRIES=0
AI_STORE_PROMPT_PAYLOADS=false
ALLOW_LIVE_AI_CALLS=false
```

Такой режим гарантирует нулевой внешний трафик до тех пор, пока оператор одновременно не выберет `AI_PROVIDER=openai` и не включит `ALLOW_LIVE_AI_CALLS=true`.

## Алгоритм одного отчёта

```text
function generate_report(order):
    lock order row

    existing = report_for(order)
    if existing.ready:
        return existing
    if existing.generating or existing.failed_quality_check:
        return existing
    if existing.pdf_failed and existing.quality_passed:
        render_pdf(existing.content_text)
        return existing

    profile = normalized_profile(order)
    astro = compact_astro_context(profile, product)
    prompt = resolve(bot-specific -> global -> built-in)
    prompt_digest = hash(actual prompt text + safety + style + disclaimer)
    fingerprint = HMAC(app_secret, bot + product + profile + astro
                       + prompt_digest + model + strategy_version)

    if cache enabled and not explicit_admin_regeneration:
        cached = quality_approved_cache[fingerprint]
        if cached:
            create audit generation(source=application_cache, fresh_tokens=0)
            render/deliver cached content
            return report

    route = AIRequestRouter(product, policy, allowlist, live flag)

    if route is local:
        response = deterministic_template(profile, astro, product)
    else:
        response = one Responses API request(
            stable instructions first,
            dynamic profile last,
            per-product output limit,
            prompt_cache_key,
            hashed safety_identifier,
            store=false
        )
        if response failed:
            response = deterministic_local_fallback()

    quality = check(response)
    save sanitized generation audit

    if quality failed:
        mark failed_quality_check
        do not send PDF
        do not retry automatically
        return report

    cache approved response
    render PDF
    deliver existing PDF
```

## Application cache

Ключ кэша не содержит открытых персональных данных. Он создаётся через HMAC-SHA-256 с `SECRET_KEY` из нормализованных значений:

- `bot_id`;
- `product_code`;
- язык;
- профиль рождения;
- компактный astro-контекст;
- `prompt_id` и версия;
- digest фактического текста system/user prompt, safety rules, output structure, branding и disclaimer;
- provider/model;
- `AI_STRATEGY_VERSION`.

Изменение промпта инвалидирует кэш даже без ручного увеличения версии. Между разными ботами кэш не смешивается. Кэшируется только непустой текст, прошедший quality check.

## Защита от параллельных дублей

- На заказе используется `SELECT ... FOR UPDATE` в PostgreSQL.
- На `reports.order_id` действует unique constraint.
- На AI cache fingerprint действует unique constraint.
- Конкурирующее сохранение кэша выполняется через savepoint; проигравшая транзакция читает уже созданную запись.
- Повторный payment webhook возвращает существующий report.

## Provider-side prompt caching

Для внешнего запроса стабильная часть идёт первой:

1. system instructions;
2. структура продукта;
3. safety rules;
4. формат результата и disclaimer;
5. только затем динамический профиль и astro JSON.

`prompt_cache_key` строится из `bot_id`, продукта, prompt digest, модели и стратегии. В usage сохраняется `cached_input_tokens`, чтобы видеть реальное использование provider cache.

Provider prompt cache не заменяет application cache: provider всё равно получает запрос и генерирует новый output, тогда как application cache полностью устраняет сетевой вызов.

## Лимиты вывода

```text
free_mini_report       900 output tokens
finance_report        2600
relationship_report   2600
child_report          2600
solar_year_report     3200
vip_all_reports       4800
```

Глобальный `AI_MAX_OUTPUT_TOKENS` остаётся верхним пределом. Большой лимит не означает обязательное расходование всех токенов, но не должен быть выше необходимого продукту.

## Почему `AI_MAX_RETRIES=0`

Интерактивный платный отчёт не должен незаметно отправляться дважды после сетевой неопределённости. По умолчанию выполняется один внешний запрос, затем локальный fallback. Автоматические retries можно включать только после внедрения provider idempotency, отдельной очереди заданий и мониторинга расходов.

## Где применять Batch API

Batch подходит только для асинхронных задач, которым не нужен немедленный ответ:

- массовая регенерация по новой версии промпта;
- offline QA/evaluation;
- подготовка демонстрационных примеров;
- классификация архивных отчётов.

Batch не используется в Telegram-flow после оплаты, поскольку пользователь ожидает интерактивную доставку, а batch-задача может завершаться значительно позже.

## Cost tracking

Тарифы не зашиты в код, потому что цены и правила prompt caching меняются. Оператор задаёт их в env:

```env
AI_INPUT_USD_PER_MILLION=0
AI_CACHED_INPUT_USD_PER_MILLION=0
AI_OUTPUT_USD_PER_MILLION=0
```

Ноль означает «оценка не настроена». Финансовый контроль следует сверять с Usage/Costs dashboard провайдера, а не считать локальную оценку бухгалтерским источником истины.

Локальный estimator учитывает обычные input tokens, cached input reads и output tokens. Если выбранная модель отдельно тарифицирует запись provider-side prompt cache или возвращает дополнительные поля usage для cache writes, эта стоимость пока не включается автоматически. Её нужно сверять по фактическому usage/cost отчёту провайдера до включения live-режима.

## Метрики для админки и мониторинга

- общее число `ai_generations`;
- доля `generation_source=application_cache`;
- доля `local_template` и `local_fallback`;
- число реальных `external_provider` вызовов;
- `input_tokens`, `cached_input_tokens`, `output_tokens`;
- суммарный `cost_estimate`;
- cache entries, hit count, expiry;
- quality failures;
- provider failures;
- ручные regeneration actions.

Целевая метрика MVP: служебные сообщения дают 0 AI-вызовов, а внешний запрос происходит только на уникальный allowlisted premium-заказ.
## Диагностика сетевой неопределённости

Каждый внешний запрос получает случайный `X-Client-Request-Id`, не содержащий персональных данных. Provider `x-request-id` и caller request ID сохраняются только в sanitised metadata. Это не является идемпотентностью, но позволяет проверить у поддержки/в usage, дошёл ли запрос при timeout, прежде чем оператор вручную запускает регенерацию.


## Stage 7.13: AIExecutionDecisionService

Чтобы правила минимизации расходов не расходились между отчётами, админкой и тестами, Stage 7.13 добавляет `app/services/ai/decision.py`. Сервис не делает сетевых вызовов и возвращает объяснимое решение: `application_cache`, `existing_report`, `pdf_rerender`, `local_template`, `external_provider` или `blocked`.

Новый внешний OpenAI-compatible вызов возможен только после fail-closed проверок: нет cache hit, нет готового отчёта, это не resend/status/PDF rerender, live AI включён, provider=`openai`, политика допускает продукт, а после генерации всё равно выполняется quality check.

Проверка матрицы:

```bash
python scripts/build_ai_mode_matrix.py --check
```

## Stage 7.16 — redaction перед optional AI

Русский комментарий: даже если внешний OpenAI-compatible provider когда-либо включён, prompt строится из redacted-текста и safe metadata. Redaction не заменяет application cache и не разрешает сетевой вызов сам по себе; он только снижает риск передачи PII/секретов в редком AI-enabled пути.
