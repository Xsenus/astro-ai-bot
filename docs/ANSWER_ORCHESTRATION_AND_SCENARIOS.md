# Оркестрация ответов и сценариев Stage 7.10

Stage 7.10 добавляет операционный слой над offline/online анализом. Его задача — не просто понять intent, а сформировать безопасный план: какой текст отправить, какие действия предложить, когда подключить оператора и почему внешний AI не использовался.

## Компоненты

- `AnswerOrchestrator` превращает результат `CompositeAnalysisService` в `AnswerDeliveryPlan`.
- `ScenarioPlanner` превращает `AnswerDeliveryPlan` или `DomainAnalysisReport` в пошаговый `ScenarioPlan`.
- `scripts/analysis_smoke_matrix.py` прогоняет типовые обращения через планировщик и проверяет, что OpenAI не используется по умолчанию.

## Главный принцип

```text
сообщение / сущность
  ↓
локальный анализ
  ↓
план ответа
  ↓
сценарные шаги
  ↓
Telegram / admin UI / оператор
```

Внешний AI не принимает критические решения по платежам, privacy, webhook, статусам заказов и readiness. Он может быть только дополнительным поясняющим слоем при явном разрешении runtime flags.

## Примеры шагов

- `open_my_orders` — показать заказы и проверить последний order status.
- `open_payment_detail` — сверить amount, currency, bot_id, order_id и webhook status.
- `open_my_reports` — открыть готовые отчёты.
- `resend_report` — переотправить существующий PDF без новой AI-генерации.
- `show_privacy` — показать privacy-ответ и процедуру удаления данных.
- `human_support` — передать оператору, если локальная уверенность низкая или найден error/critical signal.

## Smoke matrix

```bash
python scripts/analysis_smoke_matrix.py --check
python scripts/analysis_smoke_matrix.py --json --check
```

Матрица проверяет обращения про оплату, PDF, privacy, OpenAI cost, базовую астрологию и неизвестный текст. Все кейсы должны возвращать `ai_used=false` при дефолтной конфигурации.
