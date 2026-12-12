# AI toggle comparison

Документ показывает, как ASTRO AI отвечает на базовые обращения при `allow_external_ai=false` и `allow_external_ai=true`.
Live OpenAI не включается этим тестом: runtime-флаги остаются безопасными.

```text
cases:                8
passed:               8/8
ai_used_count:        0
openai_required_count:0
```

| case | offline intent | online intent | offline source | online source | passed |
|---|---|---|---|---|---:|
| `payment_pending` | `payment_pending` | `payment_pending` | `local_knowledge_base` | `local_knowledge_base` | `true` |
| `duplicate_charge` | `payment_duplicate` | `payment_duplicate` | `local_response_catalog` | `local_response_catalog` | `true` |
| `report_resend` | `stage710_report_resend_direct` | `stage710_report_resend_direct` | `local_response_catalog` | `local_response_catalog` | `true` |
| `privacy_delete` | `stage710_privacy_delete_direct` | `stage710_privacy_delete_direct` | `local_response_catalog` | `local_response_catalog` | `true` |
| `ai_cost` | `ai_cost` | `ai_cost` | `local_knowledge_base` | `local_knowledge_base` | `true` |
| `birth_time` | `birth_time_unknown` | `birth_time_unknown` | `local_response_catalog` | `local_response_catalog` | `true` |
| `docker_health` | `ops_docker_build` | `ops_docker_build` | `local_knowledge_base` | `local_knowledge_base` | `true` |
| `unknown_safe` | `unknown` | `unknown` | `local_unknown_fallback` | `local_unknown_fallback` | `true` |

## Проверка

```bash
python scripts/build_ai_toggle_comparison.py --check
```
