# Analysis Contract Suite

Документ генерируется командой `python scripts/analysis_contract_suite.py`.
Проверка не вызывает OpenAI, Telegram и платёжные API; она подтверждает, что базовые сценарии анализируются локально и безопасно.

## Итог

- passed: `true`
- core_openai_required: `false`
- offline cases: `11/11`
- AI-allowed flag cases: `11/11`
- offline ai_used_cases: `0`
- AI-allowed flag ai_used_cases: `0`

## Offline-контракты

| case | passed | intent | source | ai_used | openai_required | quality | actions | issues |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `payment_pending` | `true` | `order_not_found` | `local_knowledge_base` | `false` | `false` | `passed` | open_my_orders, contact_support, show_main_menu | — |
| `duplicate_charge` | `true` | `payment_duplicate` | `local_response_catalog` | `false` | `false` | `passed` | open_my_orders, contact_support, open_my_reports, resend_report, open_payment_detail | — |
| `report_resend` | `true` | `report_format` | `local_knowledge_base` | `false` | `false` | `passed` | open_my_reports, resend_report, open_report_detail | — |
| `privacy_delete` | `true` | `delete_data` | `local_response_catalog` | `false` | `false` | `passed` | show_privacy, contact_support | — |
| `ai_cost_cache` | `true` | `ai_privacy` | `local_knowledge_base` | `false` | `false` | `passed` | open_my_reports, resend_report, show_privacy, contact_support | missing_text_keywords |
| `docker_health_db` | `true` | `ops_alembic_failed` | `local_knowledge_base` | `false` | `false` | `passed` | open_my_orders, contact_support, show_main_menu | — |
| `yookassa_signature` | `true` | `ops_error_webhook_403` | `local_knowledge_base` | `false` | `false` | `passed` | contact_support, show_main_menu | — |
| `prodamus_failed` | `true` | `000_stage715_priority_payment_prodamus_failed` | `local_knowledge_base` | `false` | `false` | `passed` | open_my_orders, contact_support, open_payment_detail | — |
| `telegram_stars_successful_payment` | `true` | `telegram_stars` | `local_response_catalog` | `false` | `false` | `passed` | open_my_orders, contact_support, open_payment_detail | — |
| `child_report_safety` | `true` | `child_product` | `local_knowledge_base` | `false` | `false` | `passed` | open_my_reports, resend_report, show_main_menu | — |
| `unknown_safe` | `true` | `unknown` | `local_unknown_fallback` | `false` | `false` | `passed` | open_my_reports, resend_report, show_main_menu | — |

## Как использовать

- Если новый сценарий поддержки важен для бизнеса, добавь его в `AnalysisContractSuiteService.default_cases()`.
- Если контракт падает, сначала расширяй локальную БД ответов, router или quality gate; не включай OpenAI как обходной путь.
- `allow_external_ai=true` в этом отчёте проверяет только флаг запроса. Live OpenAI остаётся выключенным настройками окружения.
