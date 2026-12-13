# ASTRO AI Bot

**0.7.16** по [pyproject.toml](pyproject.toml) · Python 3.12+ · FastAPI · aiogram · SQLAlchemy · Alembic

Бот, Telegram Mini App и веб-витрина принимают данные рождения, показывают пробный разбор и продают персональный PDF. Админка управляет несколькими ботами, товарами, шаблонами и заказами. Наличие интеграции в коде не подтверждает её готовность к приёму денег.

[Документация](docs/DOCUMENTATION_INDEX.md) · [Вклад в проект](CONTRIBUTING.md) · [Безопасность](SECURITY.md) · [История изменений](CHANGELOG.md)

## Что можно посмотреть сразу

В папке [публичных примеров](templates/assets/samples) лежат демонстрационные PDF с вымышленными данными. Начни с [финансового отчёта](templates/assets/samples/finance_report.pdf) и [рабочего листа](templates/assets/samples/worksheets/finance_report.pdf). Для их просмотра не нужны бот, токен или база данных.

| Задача | С чего начать |
| --- | --- |
| Выбрать отчёт и посмотреть его состав | [Описание продуктов](docs/report-product-spec.md) |
| Проверить оформление заказа или повтор доставки | [Тесты и проверки](docs/TESTING_AND_QUALITY_GATES.md) |
| Узнать, откуда берутся ответы и когда используется ИИ | [Выбор режима](docs/AI_DECISION_ENGINE.md) и [каталог](docs/RESPONSE_CATALOG.md) |
| Запустить код с тестовыми данными | [Установка](#первый-запуск-из-корня-проекта) |
| Подготовить обновление сервиса | [Проверка перед выпуском](docs/PRODUCTION_READINESS_CHECKLIST.md) и [откат](docs/ROLLBACK.md) |

## Как проходит заказ

1. [FastAPI](app/main.py) подключает [API и витрины](app/api/routes), [админку](app/admin_panel) и статические материалы. [Обработчики Telegram](app/bot/handlers) и [шаблоны](templates) обслуживают пользовательские сценарии.
2. Профиль и выбранная проба связаны с конкретным пользователем и ботом. [Модели](app/models), [репозитории](app/repositories) и [миграции](migrations/versions) описывают хранение. Для развёртывания используется PostgreSQL, для автономных тестов — SQLite.
3. [Оплата](app/services/payments) проверяет заказ и согласие с условиями. Проверь пути `completion.py`, `stars_checkout.py` и `stars_refunds.py`, если задача затрагивает повтор события, сумму или возврат.
4. [Генератор](app/services/reports/generation.py) собирает контекст, проверяет качество и готовит PDF. [Астрономические расчёты](app/services/astro), [анализ сообщений](app/services/analysis) и [выбор провайдера ИИ](app/services/ai) решают разные задачи. Локальный каталог обслуживает реплики и намерения. Внешняя генерация зависит от разрешений и настроек. В тестах работает mock.
5. [Доставка](app/services/telegram) учитывает состояние заказа. Файлы покупателей хранятся отдельно от публичных образцов в `templates/assets`.

В [демонстрационном наборе](app/seed.py) есть бесплатный мини-отчёт и пять платных продуктов. «Финансы» и «Отношения» стоят по 599 ₽, «Детский гороскоп» — 999 ₽, «Соляр на год» — 1 199 ₽, VIP — 2 299 ₽. Для конкретного заказа сверяй продукт, провайдера, сумму и валюту. Цена в Stars задаётся отдельно. Состав разделов см. в [спецификации](docs/report-product-spec.md).

В боте и Mini App цифровые отчёты продаются за Telegram Stars. На самостоятельном сайте есть отдельный способ [«ЮMoney напрямую»](docs/STAGING_DEPLOYMENT.md#прямой-перевод-юmoney) для перевода из кошелька в кошелёк. Он работает без магазина ЮKassa и по умолчанию выключен. В [ЮKassa](docs/report-product-spec.md#где-оплачивает-пользователь) для сайта можно отдельно включить банковские карты, СБП и ЮMoney. Также доступен Crypto Pay.

## Где менять интерфейсы

[Планеты](docs/interface/planets.png) · [Лунное озеро](docs/interface/lunar.png) · [Звёздный атлас](docs/interface/atlas.png) · [Классика](docs/interface/classic.png)

Открой **Боты → Оформление**, выбери превью и нажми **Применить оформление**. По умолчанию включены «Планеты». Ещё доступны «Лунное озеро», «Звёздный атлас» и «Классика». Вновь открой Mini App или сайт. В Telegram отправь /start в личном чате для нового приветствия. Команда /app показывает кнопку запуска Mini App при настроенном HTTPS-адресе.

Выбор хранится отдельно для каждого бота в `bot_settings` под ключом `interface_theme`. Смена темы сохраняет выбранные обложки PDF, цены и настройки Telegram. При обновлении проверь доступ к `/report-assets/sky.css` и четырём изображениям `/report-assets/telegram/sky-*.jpg` по [примеру Nginx](deploy/nginx/astro_ai_bot.conf.example).

Точки сборки задают порядок маршрутов. Для новой функции открой соседний модуль по назначению.

| Интерфейс | Где искать |
| --- | --- |
| [Mini App](app/api/routes/miniapp.py) | Витрина и файлы в `miniapp_catalog.py`, заказ в `miniapp_checkout.py`, личные данные и дневник в `miniapp_account.py` и `miniapp_journal.py` |
| [Веб-магазин](app/api/routes/web_shop.py) | Каталог в `web_shop_catalog.py`, заказ и выдача в `web_shop_orders.py`, календарь и упражнения в `web_shop_calendar.py` и `web_shop_practice.py` |
| [Админка](app/admin_panel/routes.py) | Панель в `routes_dashboard.py`, пользователи в `routes_users.py`, продукты и шаблоны в `routes_products.py` и `routes_prompts.py`, отчёты в `routes_reports.py` |

Для клиента Mini App меняй [начало скрипта](templates/miniapp/miniapp.js) или нужный [тематический файл](templates/miniapp/features). Загрузка идёт одним запросом по прежнему адресу. Порядок задаёт `SCRIPT_PARTS` в [miniapp_catalog.py](app/api/routes/miniapp_catalog.py). Файлы делят одну область видимости. После изменения JS перезапусти процесс приложения, чтобы обновить кэш сборки.

## Первый запуск из корня проекта

Используй отдельное окружение Python 3.12. Если оно уже существует, активируй его. Для запуска тестов из чистой копии не нужны `.env`, токен Telegram, внешняя СУБД или платёжные ключи. Пример для PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q tests/test_checkout_terms.py
```

В Linux и macOS создай окружение командой `python3.12 -m venv .venv`, затем выполни `source .venv/bin/activate` и две последние команды из примера. Для окружения Windows без pip подходит `uv pip install --python .venv/Scripts/python.exe -r requirements.txt`.

Для сборки PDF и проверки мобильной витрины установи Chromium командой `python -m playwright install chromium --only-shell`. На чистой Linux-машине могут понадобиться системные зависимости Playwright. Весь набор тестов запускает `python -m pytest -q`. Для проверки клиентских скриптов понадобится Node.js. Полная последовательность приведена в [руководстве](docs/TESTING_AND_QUALITY_GATES.md).

## Локальный сервис

Для запуска сервиса возьми имена переменных из [.env.example](.env.example). Настройки читаются из среды процесса и `.env` в рабочей директории. Файл `.env.local` сам не подключается. Настрой собственные секреты и локальные адреса, оставь polling, webhook, вызовы внешних API и пилот Stars выключенными. Параметры проверяет [Settings](app/config.py).

| Параметры | Что проверить до старта |
| --- | --- |
| `DATABASE_URL`, `BASE_URL` | Выделенная база проекта на существующем PostgreSQL и адрес локального сервиса. Драйвер URL — `postgresql+asyncpg`. |
| `SECRET_KEY`, `ADMIN_SESSION_SECRET`, `TOKEN_ENCRYPTION_KEY` | Раздельные секреты. Для шифрования токенов нужен постоянный ключ Fernet. Храни его отдельно от базы. |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | Уникальные реквизиты администратора. Значения из примеров для запуска сервиса не подходят. |
| `AI_PROVIDER`, `DEFAULT_PAYMENT_PROVIDER`, `BOT_TEST_MODE` | Для локальной проверки используй `mock`, `mock` и `true`. Оставь все три `ALLOW_LIVE_*` в значении `false`. |
| `PDF_RENDER_ENGINE`, `FILE_STORAGE_PATH` | Для вёрстки выбери `playwright` и каталог с правом записи вне публичной статики. |

Миграции применяй только к проверенной БД разработки на существующем сервере. Для проверки без сервера запусти `python scripts/validate_migrations_sqlite.py`. В пустой БД разработки после миграций можно выполнить `python -m app.seed`. Команда может изменить цены и настройки демонстрационного бота. Для рабочей БД оставь `SEED_DEMO_DATA=false`.

```shell
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8016
```

Проверь [состояние](http://127.0.0.1:8016/health) и [вход в админку](http://127.0.0.1:8016/admin/login). Запускай из дерева проекта, где доступны шаблоны и каталог ответов.

## Как продолжить работу

- [Правила разработки](AGENTS.md) и [выбор проверок](docs/TESTING_AND_QUALITY_GATES.md). Обязательные команды CI задаёт [workflow](.github/workflows/ci.yml).
- [Индекс](docs/DOCUMENTATION_INDEX.md) ведёт к описанию API, политике ИИ, журналу инцидентов и процедурам восстановления. Отчёты Stage отражают свои версии.
- Перед выпуском проверь доступ к заказам, повторы платёжных событий, возвраты и восстановление выдачи. Для [проверок на стенде](docs/SERVER_VALIDATION.md) нужны отдельные учётные данные. Публикация кода на GitHub не запускает сервис.
