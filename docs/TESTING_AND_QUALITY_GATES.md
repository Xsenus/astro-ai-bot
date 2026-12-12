# Проверка ASTRO AI

Работай из корня в активированном Python 3.12 с зависимостями из `requirements.txt`. Для shell-скриптов на Windows используй Git Bash. Набор рассчитан на локальные данные, mock и отключённые внешние вызовы. Не передавай ему рабочий файл окружения.

Для полного прогона и проверки образцов PDF нужен Chromium. Установи браузер для активного окружения один раз командой `python -m playwright install chromium --only-shell`. На Linux для машины без системных библиотек добавь `--with-deps`. Для тестов без вёрстки эта установка не нужна.

## Быстрая проверка после правки

| Что проверяем | Команда |
| --- | --- |
| ЮMoney напрямую, подпись, смена кошелька, повтор уведомления и доступ к PDF | `python -m pytest -q tests/test_yoomoney_direct.py` |
| Условия, возврат Stars и повтор доставки | `python -m pytest -q tests/test_checkout_terms.py tests/test_stars_refunds.py tests/test_telegram_pdf_retry.py` |
| Пробы в чате и сохранение | `python -m pytest -q tests/test_report_trials_telegram.py tests/test_saved_report_trials.py` |
| Mini App | `python -m pytest -q tests/test_miniapp_checkout.py tests/test_client_and_scenarios.py` и в Bash `cat templates/miniapp/miniapp.js templates/miniapp/features/*.js \| node --check` |
| Образцы отчётов, главы, рабочие листы и целостность PDF | `python -m pytest -q tests/test_sample_rendering.py` |
| Справочники, маршруты трёх интерфейсов и режим проверки файлов | `python -m pytest -q tests/test_generated_document_contracts.py` |
| Миграции и seed по два раза в отдельном процессе | `python scripts/validate_migrations_sqlite.py` |
| Русские описания в исходниках и тестах | `python scripts/comment_audit.py` |
| Офлайн-сценарии ответов | `python scripts/analysis_contract_suite.py --check` |
| Генерация финансового PDF во временной папке | `bash scripts/smoke_ai_report.sh` |

Добавляй проверку изменённой ветки. Для оплаты проверь сумму, владельца, другого бота, повтор подтверждения, ошибку доставки, повтор запроса возврата и состояние после перезапуска. Проверки с подменённым транспортом не подтверждают доставку в живой чат.

## Перед передачей и выпуском

Для CI закреплена Ubuntu 24.04. Образ Ubuntu 26.04 несовместим с Chromium Headless Shell из Playwright 1.57. При обновлении образа сначала проверь установку Chromium, печать образцов и загрузку каталога в мобильном браузере в отдельной ветке.

```bash
bash scripts/preflight.sh --local
bash scripts/validate_local.sh
```

[Валидация](../scripts/validate_local.sh) проверяет компиляцию, диагностику Ruff F, Docker-описания, соответствие каталога (от 70 000 сообщений и намерений), документацию, матрицы ответов, миграции, весь pytest и генерацию PDF. Для полного линтинга используй `python -m ruff check app migrations tests scripts --statistics`. В CI дополнительно проверяются клиентские скрипты, конфигурация Compose и сборка образа.

- Запуск только тестов — `python scripts/run_tests_chunked.py`. Группы по шесть файлов ограничивают память. Для диагностики отдельного процесса используй `--mode nodes --chunk-size 1`. Автоповтор допустим только при SIGTERM. Для проверки общего состояния в одном процессе есть `python -m pytest -q`.
- Для проверки покрытия запусти `RUN_COVERAGE=1 bash scripts/validate_local.sh` вместо обычной валидации или отдельно `bash scripts/coverage_report.sh`. Порог 90% для app и scripts. При сборе покрытия скрипт отводит группе 240 секунд на каждый файл. Переменная `PYTEST_CHUNK_TIMEOUT` задаёт время в секундах на всю группу. Файл [TEST_COVERAGE_MATRIX.md](TEST_COVERAGE_MATRIX.md) помогает подобрать тесты по упоминаниям и предметной области. Реальное покрытие измеряет coverage.
- При расхождении проверь причину в коде, затем запусти нужный генератор из валидации без `--check`. Просмотри diff и повтори проверку. Не меняй ожидаемые результаты до проверки поведения.

Настройка `concurrency` в `pyproject.toml` учитывает переключение между потоками и greenlet в асинхронных сессиях SQLAlchemy. Запускай замер из корня проекта. Сравнивай результаты, полученные с одинаковой конфигурацией трассировки. Ускоренные тесты для тяжёлых генераторов сверяют поведение CLI на сохранённых данных. Актуальность самих данных проверяет полный прогон генераторов с `--check` в `validate_local.sh`.

## Отдельный стенд

[Staging](STAGING_DEPLOYMENT.md) и [производственная готовность](PRODUCTION_READINESS_CHECKLIST.md) требуют отдельных подтверждений. Скрипты `run_tests.sh` и `staging_check.sh` используют Docker Compose и могут запустить PostgreSQL, изменить БД или создать `.env`. На ПК ILYA не запускай их без согласования отдельного сервера. Для проверки конфигурации без запуска подойдёт `docker compose config --quiet` в копии с тестовым окружением.

На согласованном стенде нужны сборка, миграции, проверка доступности, API, mock-платёж, Telegram, PDF и журналы. Отдельно проверь HTTPS, ограничения доступа и частоты запросов, резервное копирование и восстановление, мониторинг, условия и обработку персональных данных. Проверки внешних интеграций проводи только в согласованных режимах.
