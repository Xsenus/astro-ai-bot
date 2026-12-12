# Разработка Astro AI

## Первое изменение

Создайте отдельную ветку от актуальной `main`. Выполняйте команды из корня проекта. Для установки Python и Chromium см. [README](README.md).

```bash
git switch main
git pull --ff-only
git switch -c fix/report-delivery
```

При работе с ботом используйте тестовый профиль и локальный транспорт. В проекте есть примеры конфигурации, но секреты, дампы и PDF покупателей в репозиторий не входят. Политика обработки сообщений об инцидентах приведена в [SECURITY.md](SECURITY.md).

## Как найти нужную проверку

| Изменение | Что проверить |
| --- | --- |
| Оформление, Stars, возвраты | `python -m pytest -q tests/test_checkout_terms.py tests/test_stars_refunds.py tests/test_telegram_pdf_retry.py` |
| Mini App | `python -m pytest -q tests/test_miniapp_browser.py tests/test_client_and_scenarios.py tests/test_miniapp_checkout.py` |
| Админка и веб-магазин | `python -m pytest -q tests/test_stage3_admin.py tests/test_web_shop.py` |
| Вёрстка и индекс образцов | `python -m pytest -q tests/test_sample_rendering.py` |
| Изменения схемы | `python scripts/validate_migrations_sqlite.py` в новом процессе |
| Документация и регистрация маршрутов | `python -m pytest -q tests/test_generated_document_contracts.py` |

У каждой функции, класса и модуля Python должно быть русское описание. Проверьте его командой `python scripts/comment_audit.py`. Справочники кода, API и тестов поддерживаются генераторами. Если контрольная команда из [локальной валидации](scripts/validate_local.sh) сообщает о расхождении, проверьте его причину, запустите соответствующий генератор без `--check`, просмотрите изменения и повторите проверку. Правила совместной работы с агентами находятся в [AGENTS.md](AGENTS.md).

## Перед отправкой

В Bash с активным виртуальным окружением выполните следующие команды. На Windows подойдёт Git Bash.

```bash
bash scripts/preflight.sh --local
bash scripts/validate_local.sh
git diff --check
git status --short
```

Для измерения покрытия замените вторую команду на `RUN_COVERAGE=1 bash scripts/validate_local.sh`. Суммарный порог для `app` и `scripts` составляет 90%. Подробности и диагностика приведены в [руководстве по проверкам](docs/TESTING_AND_QUALITY_GATES.md). Запуск контейнера БД для этих проверок не требуется.

Добавьте только нужные файлы через `git add`, проверьте `git diff --cached` и `git diff --cached --check`, создайте коммит и отправьте рабочую ветку командой `git push -u origin HEAD`. Откройте pull request в `main`, опишите изменение, проверенные сценарии и план отката. Разрешайте обсуждения после исправления замечаний. Для объединения используйте squash или rebase.

## Проверка CI

Задача `validate` из [GitHub Actions](.github/workflows/ci.yml) запускается при pull request в основную ветку, при её изменении и вручную. Она проверяет установку, скрипты браузера, документацию, тесты, генерацию отчёта и сборку образа приложения. Сервис не разворачивается. Для работы задачи не нужны ключи рабочего бота.

Если проверка не появилась, проверьте вкладку Actions, разрешения на запуск, целевую ветку и доступность исполнителей. Если меняете имя задачи, одновременно согласуйте имя обязательной проверки в настройках GitHub.

## Защита main

[Файл настроек](.github/main-protection.json) описывает целевую политику. Наличие файла в Git не включает защиту. Фактические настройки проверяйте в **Settings → Branches** и **Rules → Rulesets**. Для закрытого личного репозитория нужна [поддержка защиты веток на тарифе GitHub](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).

Политика требует pull request, успешную проверку `validate` на актуальной базе, закрытие обсуждений и линейную историю. Принудительная отправка и удаление ветки запрещены. Правила применяются к администраторам. Для проекта с одним сопровождающим число обязательных сторонних одобрений равно нулю. Когда появится второй сопровождающий, согласуйте требование одного одобрения.

Для **первой настройки** администратор проверяет владельца, видимость и текущие правила. Команда PUT заменяет существующую конфигурацию. Не выполняйте её поверх более строгой политики.

```bash
gh repo view --json nameWithOwner,visibility,defaultBranchRef
gh api 'repos/{owner}/{repo}/branches/main/protection'
gh api 'repos/{owner}/{repo}/rulesets'
```

Если репозиторий поддерживает защиту и текущего правила нет, примените политику и прочитайте результат.

```bash
gh api --method PUT 'repos/{owner}/{repo}/branches/main/protection' --input .github/main-protection.json
gh api 'repos/{owner}/{repo}/branches/main/protection'
```

В каждой копии можно установить дополнительную [локальную проверку](.githooks/pre-push). Сначала проверьте `git config --get core.hooksPath` и существующие обработчики. Если свой каталог хуков не настроен и файла `.git/hooks/pre-push` нет, выполните из обычного клона в Bash следующие команды.

```bash
test ! -e .git/hooks/pre-push && cp .githooks/pre-push .git/hooks/pre-push && chmod +x .git/hooks/pre-push
```

Хук отклоняет отправку в `refs/heads/main` из этой копии. Он не распространяется на сайт GitHub, API и другие клоны. Серверные ограничения действуют только после их включения владельцем репозитория.

## Выпуск

Версию берите из [pyproject.toml](pyproject.toml). Обновляйте [историю изменений](CHANGELOG.md) вместе с пользовательскими изменениями. Перед выпуском пройдите [проверку стенда](docs/SERVER_VALIDATION.md), подготовьте [копию данных](docs/BACKUP_RESTORE.md) и [план отката](docs/ROLLBACK.md). Пройденный CI не подтверждает доставку в настоящий чат или возврат средств.
