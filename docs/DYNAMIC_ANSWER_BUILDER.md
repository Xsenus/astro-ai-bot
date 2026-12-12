# Динамический локальный конструктор ответов

`DynamicAnswerBuilder` используется после строгого regex-каталога и token-search базы знаний.
Он не вызывает OpenAI: ответ собирается из локальных словарей сущностей и безопасных шаблонов.

## Когда он нужен

- пользователь написал свободную формулировку, которую не поймал точный intent;
- в тексте есть продукт, провайдер, runtime-компонент, проблема, знак или астрологический термин;
- нужно дать безопасный следующий шаг без сетевого AI-вызова;
- нельзя подменять доменные решения фантазийным AI-ответом.

## Правила безопасности

- OpenAI не вызывается;
- секреты и полные payloads не используются;
- платежные решения остаются за payment processing service;
- staging-ready не выставляется без Docker validation;
- астрологические ответы формулируются как символический контекст, а не диагноз или гарантия.

## Примеры

### YooKassa webhook 403 и подпись не проходит

- matched: `True`
- intent: `dynamic_payment_operations`
- topic: `payment_operations`
- confidence: `0.82`
- suggested_actions: `open_my_orders, contact_support`
- preview: Похоже, вопрос про оплату: YooKassa, симптом: ошибка подписи. Проверь статус payment/order, bot_id, сумму, валюту и подпись webhook. Повторный webhook должен обрабатываться идемпотентно и не создавать второй отчёт. OpenAI для такого разбора не нужен: решение п

### Docker health/db падает после alembic upgrade

- matched: `True`
- intent: `dynamic_runtime_operations`
- topic: `runtime_operations`
- confidence: `0.82`
- suggested_actions: `open_admin_logs, run_healthchecks`
- preview: Похоже, вопрос про runtime: Docker/Compose, симптом: не работает. Безопасный порядок: проверить healthchecks, env, права на storage, миграции Alembic и логи без вывода секретов. Статус staging-ready нельзя ставить, пока Docker-проверка не прошла полностью.

### как уменьшить расходы OpenAI и использовать cache

- matched: `True`
- intent: `dynamic_ai_cost`
- topic: `ai_cost`
- confidence: `0.81`
- suggested_actions: `show_privacy, contact_support`
- preview: Расходы OpenAI минимизируются так: сначала команды/FSM, затем локальный intent-router, затем база ответов, затем application cache. Внешний AI допускается только при явном ALLOW_LIVE_AI_CALLS=true, provider=openai, разрешённом product_code и cache miss. Resend

### у меня Овен и хочу финансовый отчёт без точного времени рождения

- matched: `True`
- intent: `dynamic_astro_explanation`
- topic: `astro_explanation`
- confidence: `0.55`
- suggested_actions: `show_products, show_main_menu`
- preview: Астрологический контекст: Овен, фактор: астрологический фактор. В ASTRO AI это используется как символический контекст для отчёта, а не как медицинский, юридический или финансовый диагноз. Если время рождения неточное, часть выводов надо считать более общей.

### PDF отчёт готов но не отправился в Telegram

- matched: `True`
- intent: `dynamic_report_delivery`
- topic: `report_delivery`
- confidence: `0.44`
- suggested_actions: `open_my_reports, show_products, contact_support`
- preview: Похоже, вопрос про отчёт/PDF для продукта «нужный продукт». Сначала проверь существующий ready-report и файл в storage/reports. Если текст отчёта уже quality-approved, повторная отправка или PDF rerender не должны запускать новый AI-запрос.

### хочу удалить персональные данные и AI payloads

- matched: `True`
- intent: `dynamic_privacy`
- topic: `privacy`
- confidence: `0.81`
- suggested_actions: `show_privacy, contact_support`
- preview: По персональным данным действует fail-closed подход: секреты не логируются, ответы проходят quality gate, а анонимизация должна очищать профиль рождения, текст отчётов, AI payloads, payment raw payloads и связанные audit payloads. OpenAI не требуется для удале
