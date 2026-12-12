# Матрица режимов AI / offline анализа

Документ генерируется командой `python scripts/build_ai_mode_matrix.py`.
Матрица не делает сетевых вызовов и проверяет, что OpenAI нужен только в явно разрешённых случаях.

Всего сценариев: 8.
Все сценарии пройдены: True.

| case | продукт | операция | provider | policy | live AI | внешний AI | источник | причины |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| offline_mock_finance | finance_report | generate | mock | hybrid | False | False | local_template | provider_not_openai |
| live_disabled_vip | vip_all_reports | generate | openai | hybrid | False | False | local_template | live_ai_disabled |
| hybrid_non_allowlisted | relationship_report | generate | openai | hybrid | True | False | local_template | hybrid_product_not_allowlisted |
| hybrid_vip_allowlisted | vip_all_reports | generate | openai | hybrid | True | True | external_provider | external_ai_allowed_by_policy |
| cache_hit_zero_cost | vip_all_reports | generate | openai | openai_only | True | False | application_cache | cache_hit |
| ready_report_resend | solar_year_report | resend | openai | openai_only | True | False | existing_report | existing_ready_report |
| pdf_failed_rerender_only | child_report | pdf_rerender | openai | openai_only | True | False | pdf_rerender | pdf_rerender_only |
| failed_quality_no_auto_retry | finance_report | generate | openai | openai_only | True | False | blocked | quality_failed_no_auto_retry |

## Контракт

- `cache_hit`, `resend`, `status_check` и `pdf_rerender` никогда не запускают внешний AI.
- `hybrid` разрешает внешний AI только для allowlist-продуктов, сейчас это `vip_all_reports`.
- `ALLOW_LIVE_AI_CALLS=false` всегда переводит генерацию в локальный шаблон.
- `failed_quality_check` не повторяется автоматически; нужен admin regenerate или поддержка.
