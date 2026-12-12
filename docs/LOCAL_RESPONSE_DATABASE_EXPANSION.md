# Расширенная локальная база ответов

## Текущий объём

`docs/response_catalog.json` содержит:

```text
14754 prepared messages
14703 intents
25379 regex patterns
```

Каталог охватывает:

- onboarding и навигацию;
- профиль рождения;
- ошибки даты, времени и города;
- цены и продукты;
- платежи и возвраты;
- mock/YooKassa/Prodamus/Telegram Stars;
- webhooks и idempotency;
- отчёты, PDF, повторную отправку и quality-check;
- privacy, анонимизацию, экспорт данных;
- OpenAI/offline mode/cache/cost minimization;
- staging/production readiness;
- базовые астрологические термины;
- 12 знаков × 6 продуктовых сценариев.

## Почему JSON является источником для редакторской проверки

Runtime загружает каталог через:

```text
app/services/content/response_catalog.py
```

Машиночитаемый JSON позволяет:

- проверять тексты без чтения Python-кода;
- отдавать файл редактору/юристу;
- локализовать ответы;
- импортировать ответы в операторскую CRM;
- измерять coverage FAQ по категориям.

## Как добавить новый ответ

1. Добавить message в `docs/response_catalog.json`.
2. Добавить intent с регулярными выражениями.
3. Поставить более специфичное правило выше широкого.
4. Запустить:

```bash
python scripts/export_response_catalog.py --check
python -m pytest tests/test_stage7_4_analysis_catalog_docs.py -q
```

## Что нельзя писать в готовых ответах

Запрещены:

- медицинские диагнозы;
- финансовые гарантии;
- юридические обещания;
- фатальные прогнозы;
- обещания, что OpenAI «ничего не хранит» абсолютно;
- обещания live payment/Telegram/OpenAI, если они не включены в env.

## Стратегия пополнения

После запуска MVP рекомендуется раз в неделю:

```text
unknown messages -> обезличить -> сгруппировать -> добавить top-10 intent -> тесты -> release
```

Не нужно автоматически отправлять все неизвестные сообщения во внешний AI: сначала стоит расширять локальную базу.


## Stage 7.6 расширение

Каталог дополнительно покрывает:

- планеты, узлы, Хирон и Лилит;
- 12 домов гороскопа;
- основные аспекты;
- матрицу вопросов по каждому продукту: что входит, кому подходит, доставка, privacy, AI usage, refund, quality;
- эксплуатационные ответы по Docker, Alembic, seed, smoke scripts, logs, Nginx, backup/restore и rollback;
- безопасные ограничения: медицина, финансы, legal, фатализм, child safety, data secrets и live calls.

Threshold Stage 7.6:

```text
14754 prepared messages
14703 intents
25379 regex patterns
```

Цель не в том, чтобы заменить поддержку полностью, а в том, чтобы 80–90% повторяющихся вопросов закрывались без OpenAI и без ручной эскалации.

## Stage 7.8 expansion

Текущий каталог содержит `6554` prepared messages, `6506` intents и `12802` regex patterns. Новые группы покрывают планета×знак, планета×дом, аспект×продукт и эксплуатационные ошибки сервера.

## Stage 7.10 expansion

База расширена до `14754 / 14703 / 25379`. Добавлены дополнительные ответы для long-tail астрологических и эксплуатационных формулировок. База остаётся offline-first: неизвестный текст не отправляется автоматически в OpenAI, а получает fallback и сценарий поддержки.

## Stage 7.11 expansion

Каталог расширен до:

```text
14754 prepared messages
14703 intents
25379 regex patterns
```

Новый генератор `scripts/expand_response_database_stage7_11.py` добавляет long-tail ответы по схемам:

- `знак × жизненная тема`;
- `знак × планета × продукт`;
- `знак × дом × продукт`;
- `планета × дом × аспект`;
- `payment provider × status`;
- `runtime component × failure type`;
- `privacy topic × product`;
- `AI policy topic × product`.

Дополнительно добавлены priority-intents для кейсов, где общий regex мог перехватить важный сценарий. Пример: `Prodamus failed` должен вести в payment-support сценарий, а `PDF storage/reports` — в report/PDF сценарий.

## Stage 7.14 expansion

Stage 7.14 добавляет слой `scripts/expand_response_database_stage7_14.py`. Скрипт идемпотентен и расширяет каталог до:

```text
38552 prepared messages
38501 intents
81219 regex patterns
```

Новые сценарии закрывают:

- `zodiac × product × user mood × channel`;
- `runtime component × failure type × audience`;
- `astro term × question type × product`.

Проверка:

```bash
python scripts/export_response_catalog.py --check
python scripts/catalog_quality_audit.py --min-messages 30000 --min-intents 30000
python scripts/answer_quality_audit.py --check
```


## Stage 7.15 deterministic expansion

`python scripts/expand_response_database_stage7_15.py` добавляет дополнительные offline-first ответы для пользовательских, астрологических, эксплуатационных и AI-policy сценариев.

Актуальный snapshot:

```text
prepared messages: 56826
intent rules:      56775
regex patterns:    114697
```

Скрипт идемпотентен: повторный запуск не создаёт дубли ключей и intent names. После расширения нужно выполнить:

```bash
python scripts/export_response_catalog.py
python scripts/build_response_database_completeness.py
python scripts/answer_quality_audit.py --check
```

## Stage 7.16 — redaction/privacy expansion

Русский комментарий: добавлены комбинации `product × data_type × AI context × AI mode × channel`, чтобы оператор и бот могли локально объяснить, почему email, телефон, Telegram token, OpenAI key, DATABASE_URL, Fernet key, дата/время рождения и coordinates не отправляются во внешний AI без redaction.

## Stage 7.16 current snapshot

Русский комментарий: Stage 7.16 добавляет redaction/privacy/AI-on/off, contract-suite и incident/troubleshooting сценарии. Актуальный snapshot:

```text
prepared messages: 74051
intent rules:      74000
regex patterns:    150876
```

Проверки:

```bash
python scripts/expand_response_database_stage7_16.py --check
python scripts/catalog_quality_audit.py --min-messages 70000 --min-intents 70000
python scripts/analysis_contract_suite.py --check
python scripts/build_incident_playbook.py --check
```
