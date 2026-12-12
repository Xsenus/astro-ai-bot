# Analysis Readiness Report

Документ генерируется командой `python scripts/analysis_readiness_report.py`.
Проверка полностью локальная: OpenAI, Telegram и платёжные API не вызываются.

## Итог

- status: `passed`
- passed: `true`
- catalog_messages: `74051`
- catalog_intents: `74000`
- catalog_patterns: `150876`
- scenario_count: `190512`
- offline_cases: `8/8`
- ai_runtime_enabled: `false`
- openai_required_for_core_flows: `false`

## Контрольные offline-кейсы

| case | passed | intent | source | ai_used | quality | actions |
| --- | --- | --- | --- | --- | --- | --- |
| `payment_pending` | `true` | `payment_pending` | `local_knowledge_base` | `false` | `passed` | open_my_orders, contact_support, open_my_reports, resend_report, open_payment_detail |
| `payment_duplicate` | `true` | `payment_duplicate` | `local_response_catalog` | `false` | `passed` | open_my_orders, contact_support, open_my_reports, resend_report, open_payment_detail |
| `report_resend` | `true` | `stage710_report_resend_direct` | `local_response_catalog` | `false` | `passed` | open_my_reports, resend_report, open_report_detail |
| `privacy_delete` | `true` | `stage710_privacy_delete_direct` | `local_response_catalog` | `false` | `passed` | show_privacy, contact_support |
| `ai_cost` | `true` | `cache` | `local_knowledge_base` | `false` | `passed` | show_main_menu |
| `astro_ascendant` | `true` | `astrology_ascendant` | `local_knowledge_base` | `false` | `passed` | show_main_menu |
| `docker_health` | `true` | `ops_docker_build` | `local_knowledge_base` | `false` | `passed` | show_main_menu |
| `unknown_safe` | `true` | `unknown` | `local_unknown_fallback` | `false` | `passed` | open_my_reports, resend_report, show_main_menu |

## Findings

Критичных проблем readiness-check не найдено.

## Как использовать

- Если `openai_required_for_core_flows=false`, базовая поддержка пользователя не зависит от OpenAI.
- Если кейс падает, расширяй локальный каталог/intent-router или исправляй quality gate, а не включай live AI.
- Этот отчёт не заменяет Docker `./scripts/staging_check.sh`; staging-ready ставится только после Docker validation.
