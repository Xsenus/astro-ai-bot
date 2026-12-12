# План доведения качества до production-level

## Что уже автоматизировано

Локальные quality gates запускаются командой:

```bash
./scripts/validate_local.sh
```

Она проверяет:

- синтаксис Python через `compileall`;
- синхронность `docs/response_catalog.json`;
- static Docker/staging assets;
- русские module/class/function docstrings;
- SQLite migration/seed idempotency;
- pytest;
- smoke AI report generation без live OpenAI.

Дополнительно:

```bash
./scripts/coverage_report.sh
```

проверяет line coverage с текущим порогом `90%`.

## Почему сейчас не заявляется 100% coverage

Полное 100% покрытие line/branch coverage для текущего MVP требует отдельной серии тестов для:

- всех веток `app/admin_panel/routes.py`;
- всех ошибок Telegram delivery;
- всех provider error branches;
- PDF engine branches Playwright/fallback;
- всех edge cases webhook routing;
- всех template-render веток.

Stage 7.6 добавляет новый слой поиска ответов и тестирует его полностью, но не заявляет неподтверждённые 100% покрытия.

## Следующие шаги для строгого покрытия

1. Поддерживать текущий coverage threshold 90% и постепенно поднимать его после закрытия оставшихся runtime/admin branches.
2. Добавить branch coverage для payment/telegram/report failure modes.
3. Добавить snapshot-тесты admin HTML templates.
4. Добавить contract-тесты webhook payloads YooKassa/Prodamus/Telegram Stars.
5. Запустить `./scripts/staging_check.sh` на Docker host.

## Статус staging/production

```text
staging-ready: только после успешного ./scripts/staging_check.sh
production-ready: только после отдельного production checklist
```

Production-ready не ставится без HTTPS, реальных секретов, restricted admin access, backup/restore test, live Telegram validation, provider sandbox/live validation, optional OpenAI validation, monitoring, rate limiting и legal/privacy review.

## Stage 7.6 staging env note

`.env.staging.example` содержит валидные dummy-секреты, чтобы `cp .env.staging.example .env && ./scripts/staging_check.sh` мог пройти техническую Docker-проверку. Перед публичным staging/production запуском все секреты нужно заменить.
