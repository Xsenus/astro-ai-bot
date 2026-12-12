# Аудит полноты локальной базы ответов

Документ показывает, что response catalog покрывает обязательные темы для offline-first поддержки без OpenAI.

```text
messages:       74051
intents:        74000
patterns:       150876
covered topics: 8/8
passed:         true
```

| topic | covered | required | missing | passed |
|---|---:|---:|---|---:|
| `products` | `6` | `6` | — | `true` |
| `zodiac_signs` | `12` | `12` | — | `true` |
| `planets` | `10` | `10` | — | `true` |
| `houses_aspects` | `17` | `17` | — | `true` |
| `payments` | `8` | `8` | — | `true` |
| `reports_pdf` | `6` | `6` | — | `true` |
| `ai_cost_privacy` | `7` | `7` | — | `true` |
| `ops_staging` | `10` | `10` | — | `true` |

## Проверка

```bash
python scripts/build_response_database_completeness.py --check
```
