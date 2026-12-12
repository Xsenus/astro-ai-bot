# Примеры трассировки анализа ASTRO AI

Файл сгенерирован командой:

```bash
python scripts/analysis_trace_demo.py
```

Все примеры выполняются локально: `allow_external_ai=false`, `ai_used=false`, `openai_required=false`.

## Summary

```text
cases:           5
ai_used:         0
openai_required: 0
```

## payment_pending

- input: `Я оплатил, но отчёт не пришёл`
- intent: `payment_pending`
- response_key: `faq_payment_pending`
- source: `local_response_catalog`
- confidence: `0.92`
- final preview: Иногда подтверждение платежа приходит с задержкой. Не оплачивай повторно: открой /my_reports, затем сообщи поддержке номер заказа. Повторный webhook обрабатывается идемпотентно и не создаёт второй отчёт.

| Шаг | Статус | Деталь |
|---|---:|---|
| `input_normalization` | `passed` | Текст нормализован и обрезан до безопасного preview. |
| `local_intent_router` | `matched` | Regex/token router проверяет локальную БД ответов до любого AI. |
| `local_knowledge_base` | `matched` | Token/regex индекс ищет близкий готовый ответ без OpenAI. |
| `external_ai_guard` | `blocked_by_default` | Внешний AI не запрошен: система обязана ответить локально или fallback-сценарием. |
| `answer_orchestrator` | `ready` | Оркестратор применил сценарную матрицу, UI-actions и escalation rules. |
| `answer_quality_gate` | `passed` | Quality gate проверяет секреты, unsafe claims, traceback и AI-policy. |

## report_resend

- input: `Пришли PDF ещё раз`
- intent: `stage710_report_resend_direct`
- response_key: `faq_report_resend`
- source: `local_response_catalog`
- confidence: `0.92`
- final preview: Открой /my_reports и нажми повторную отправку у нужного отчёта. Система использует уже готовый PDF и не обращается к OpenAI повторно.

| Шаг | Статус | Деталь |
|---|---:|---|
| `input_normalization` | `passed` | Текст нормализован и обрезан до безопасного preview. |
| `local_intent_router` | `matched` | Regex/token router проверяет локальную БД ответов до любого AI. |
| `local_knowledge_base` | `matched` | Token/regex индекс ищет близкий готовый ответ без OpenAI. |
| `external_ai_guard` | `blocked_by_default` | Внешний AI не запрошен: система обязана ответить локально или fallback-сценарием. |
| `answer_orchestrator` | `ready` | Оркестратор применил сценарную матрицу, UI-actions и escalation rules. |
| `answer_quality_gate` | `passed` | Quality gate проверяет секреты, unsafe claims, traceback и AI-policy. |

## ai_cost

- input: `Как минимизировать расходы OpenAI и использовать кэш?`
- intent: `ai_cost`
- response_key: `faq_ai_cost`
- source: `local_response_catalog`
- confidence: `0.92`
- final preview: Расходы AI минимизируются через локальный FAQ, конечные автоматы, шаблонные отчёты, HMAC-fingerprint кэш, лимиты output tokens и запрет автоматических retry.

| Шаг | Статус | Деталь |
|---|---:|---|
| `input_normalization` | `passed` | Текст нормализован и обрезан до безопасного preview. |
| `local_intent_router` | `matched` | Regex/token router проверяет локальную БД ответов до любого AI. |
| `local_knowledge_base` | `matched` | Token/regex индекс ищет близкий готовый ответ без OpenAI. |
| `external_ai_guard` | `blocked_by_default` | Внешний AI не запрошен: система обязана ответить локально или fallback-сценарием. |
| `answer_orchestrator` | `ready` | Оркестратор применил сценарную матрицу, UI-actions и escalation rules. |
| `answer_quality_gate` | `passed` | Quality gate проверяет секреты, unsafe claims, traceback и AI-policy. |

## docker_health

- input: `health/db падает после docker compose up`
- intent: `ops_compose_config_failed`
- response_key: `ops_compose_config_failed_runbook`
- source: `local_response_catalog`
- confidence: `0.92`
- final preview: Runbook для «docker compose config failed»: остановиться на точной команде, сохранить stdout/stderr, исправлять только конкретную причину и повторить ./scripts/staging_check.sh. Не включать live Telegram/payments/OpenAI…

| Шаг | Статус | Деталь |
|---|---:|---|
| `input_normalization` | `passed` | Текст нормализован и обрезан до безопасного preview. |
| `local_intent_router` | `matched` | Regex/token router проверяет локальную БД ответов до любого AI. |
| `local_knowledge_base` | `matched` | Token/regex индекс ищет близкий готовый ответ без OpenAI. |
| `external_ai_guard` | `blocked_by_default` | Внешний AI не запрошен: система обязана ответить локально или fallback-сценарием. |
| `answer_orchestrator` | `ready` | Оркестратор применил сценарную матрицу, UI-actions и escalation rules. |
| `answer_quality_gate` | `passed` | Quality gate проверяет секреты, unsafe claims, traceback и AI-policy. |

## unknown_safe

- input: `абракадабра вопрос которого нет`
- intent: `unknown`
- response_key: `unknown_command`
- source: `local_unknown_fallback`
- confidence: `0.2`
- final preview: Не понял команду. Используй кнопки меню, /help, /reports, /my_reports или /support.

| Шаг | Статус | Деталь |
|---|---:|---|
| `input_normalization` | `passed` | Текст нормализован и обрезан до безопасного preview. |
| `local_intent_router` | `not_matched` | Regex/token router проверяет локальную БД ответов до любого AI. |
| `local_knowledge_base` | `not_matched` | Token/regex индекс ищет близкий готовый ответ без OpenAI. |
| `external_ai_guard` | `blocked_by_default` | Внешний AI не запрошен: система обязана ответить локально или fallback-сценарием. |
| `answer_orchestrator` | `ready` | Оркестратор применил сценарную матрицу, UI-actions и escalation rules. |
| `answer_quality_gate` | `passed` | Quality gate проверяет секреты, unsafe claims, traceback и AI-policy. |
