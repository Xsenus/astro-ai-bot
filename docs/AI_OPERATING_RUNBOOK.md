# AI operating runbook

## Режим A — полностью локальный, рекомендуемый для запуска

```env
AI_PROVIDER=template
AI_CALL_POLICY=template_only
AI_EXTERNAL_PRODUCT_CODES=
ALLOW_LIVE_AI_CALLS=false
AI_CACHE_ENABLED=true
AI_MAX_RETRIES=0
```

Все отчёты и ответы локальные. Расход OpenAI равен нулю.

## Режим B — hybrid premium

```env
AI_PROVIDER=openai
AI_CALL_POLICY=hybrid
AI_EXTERNAL_PRODUCT_CODES=vip_all_reports
ALLOW_LIVE_AI_CALLS=true
AI_CACHE_ENABLED=true
AI_MAX_RETRIES=0
```

Внешний запрос возможен только для уникального VIP cache miss. Остальные продукты локальные.

Перед включением:

- задать настоящий `OPENAI_API_KEY`;
- выбрать и проверить модель;
- установить актуальные тарифы в env;
- выполнить один test generation без персональных production-данных;
- проверить quality checker и локальный fallback;
- настроить budget alerts на стороне provider;
- убедиться, что `AI_STORE_PROMPT_PAYLOADS=false`;
- оставить live Telegram/payments выключенными, если они не валидируются отдельно.

## Режим C — внешний AI для всех платных продуктов

Технически возможен через allowlist всех кодов, но не рекомендуется для MVP. Он увеличивает расходы и площадь отказа без необходимости. Бесплатный mini report в hybrid всё равно остаётся локальным.

## Аварийное отключение

```env
ALLOW_LIVE_AI_CALLS=false
```

После перезапуска новые запросы маршрутизируются в local template. Существующие ready reports и PDF остаются доступными.

## Смена промпта или модели

- Изменение фактического текста промпта автоматически меняет prompt digest и cache fingerprint.
- Изменение модели меняет fingerprint.
- Изменение алгоритма должно сопровождаться новым `AI_STRATEGY_VERSION`.
- Ручная admin regeneration обходит application cache только для выбранного report.
- Не очищать весь кэш без причины: old entries безопасно истекут по TTL.

## Provider failure

```text
OpenAI timeout/HTTP error/invalid response
    -> одна audit запись с безопасным error code
    -> local template fallback
    -> quality check
    -> короткий fallback cache TTL
    -> PDF/delivery
```

Полное тело provider error не логируется, потому что оно может содержать части запроса или служебные данные.

## Диагностика неожиданного расхода

Проверить:

1. `ALLOW_LIVE_AI_CALLS`;
2. `AI_PROVIDER`;
3. `AI_CALL_POLICY`;
4. `AI_EXTERNAL_PRODUCT_CODES`;
5. число `generation_source=external_provider`;
6. cache hit ratio;
7. ручные admin regeneration actions;
8. изменялся ли prompt/model/strategy;
9. не выключен ли `AI_CACHE_ENABLED`;
10. нет ли нескольких staging/production instances с разными `SECRET_KEY`.

Разные `SECRET_KEY` создают разные HMAC fingerprints и не разделяют application cache.

## Privacy note

`store=false` означает, что приложение не просит хранить Response для последующего retrieval. Это не является обещанием нулевого хранения: abuse-monitoring, организация, регион и специальные data-control режимы регулируются политикой provider. Для production нужен отдельный privacy/subprocessor review.
## Диагностика сетевой неопределённости

Каждый внешний запрос получает случайный `X-Client-Request-Id`, не содержащий персональных данных. Provider `x-request-id` и caller request ID сохраняются только в sanitised metadata. Это не является идемпотентностью, но позволяет проверить у поддержки/в usage, дошёл ли запрос при timeout, прежде чем оператор вручную запускает регенерацию.
