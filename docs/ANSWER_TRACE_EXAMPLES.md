# Answer trace examples

Документ показывает, как ASTRO AI объясняет выбор ответа без раскрытия персональных данных и без OpenAI-вызова.

- Stage: `7.14`
- Примеров: `5`
- Все кейсы без AI: `true`
- Все ответы отправляемые: `true`

## payment_pending

- fingerprint: `1da9c2c7c728f64c`
- intent: `payment_pending`
- source: `local_knowledge_base`
- ai_used: `false`
- response_key: `faq_payment_pending`

| step | status | summary |
| --- | --- | --- |
| `input_normalized` | `ok` | Входной текст нормализован и представлен только fingerprint/длиной. |
| `local_first_policy` | `ok` | Локальный intent/knowledge/domain анализ выполняется до любого внешнего AI. |
| `analysis_result` | `ok` | Выбран intent=payment_pending через source=local_knowledge_base. |
| `scenario_matrix` | `ok` | Сценарная матрица выбрала UI-actions и escalation policy. |
| `answer_quality_gate` | `passed` | Ответ проверен на секреты, traceback, unsafe claims и AI-policy. |
| `ai_guard` | `not_used` | OpenAI не требуется для core-flow, если metadata openai_required=false. |
| `delivery_plan` | `send` | Финальный план доставки готов без раскрытия секретов и PII. |

## report_resend

- fingerprint: `cef7d8fda64873e0`
- intent: `stage710_report_resend_direct`
- source: `local_response_catalog`
- ai_used: `false`
- response_key: `faq_report_resend`

| step | status | summary |
| --- | --- | --- |
| `input_normalized` | `ok` | Входной текст нормализован и представлен только fingerprint/длиной. |
| `local_first_policy` | `ok` | Локальный intent/knowledge/domain анализ выполняется до любого внешнего AI. |
| `analysis_result` | `ok` | Выбран intent=stage710_report_resend_direct через source=local_response_catalog. |
| `scenario_matrix` | `ok` | Сценарная матрица выбрала UI-actions и escalation policy. |
| `answer_quality_gate` | `passed` | Ответ проверен на секреты, traceback, unsafe claims и AI-policy. |
| `ai_guard` | `not_used` | OpenAI не требуется для core-flow, если metadata openai_required=false. |
| `delivery_plan` | `send` | Финальный план доставки готов без раскрытия секретов и PII. |

## privacy_delete

- fingerprint: `f95739618f1cc380`
- intent: `stage710_privacy_delete_direct`
- source: `local_response_catalog`
- ai_used: `false`
- response_key: `faq_delete_data`

| step | status | summary |
| --- | --- | --- |
| `input_normalized` | `ok` | Входной текст нормализован и представлен только fingerprint/длиной. |
| `local_first_policy` | `ok` | Локальный intent/knowledge/domain анализ выполняется до любого внешнего AI. |
| `analysis_result` | `ok` | Выбран intent=stage710_privacy_delete_direct через source=local_response_catalog. |
| `scenario_matrix` | `ok` | Сценарная матрица выбрала UI-actions и escalation policy. |
| `answer_quality_gate` | `passed` | Ответ проверен на секреты, traceback, unsafe claims и AI-policy. |
| `ai_guard` | `not_used` | OpenAI не требуется для core-flow, если metadata openai_required=false. |
| `delivery_plan` | `send` | Финальный план доставки готов без раскрытия секретов и PII. |

## ai_cost

- fingerprint: `4aa5f3644600a894`
- intent: `ai_cost`
- source: `local_knowledge_base`
- ai_used: `false`
- response_key: `faq_ai_cost`

| step | status | summary |
| --- | --- | --- |
| `input_normalized` | `ok` | Входной текст нормализован и представлен только fingerprint/длиной. |
| `local_first_policy` | `ok` | Локальный intent/knowledge/domain анализ выполняется до любого внешнего AI. |
| `analysis_result` | `ok` | Выбран intent=ai_cost через source=local_knowledge_base. |
| `scenario_matrix` | `ok` | Сценарная матрица выбрала UI-actions и escalation policy. |
| `answer_quality_gate` | `passed` | Ответ проверен на секреты, traceback, unsafe claims и AI-policy. |
| `ai_guard` | `not_used` | OpenAI не требуется для core-flow, если metadata openai_required=false. |
| `delivery_plan` | `send` | Финальный план доставки готов без раскрытия секретов и PII. |

## unknown_safe

- fingerprint: `b9980a1dabeb31d5`
- intent: `unknown`
- source: `local_unknown_fallback`
- ai_used: `false`
- response_key: `unknown_command`

| step | status | summary |
| --- | --- | --- |
| `input_normalized` | `ok` | Входной текст нормализован и представлен только fingerprint/длиной. |
| `local_first_policy` | `ok` | Локальный intent/knowledge/domain анализ выполняется до любого внешнего AI. |
| `analysis_result` | `unknown` | Выбран intent=unknown через source=local_unknown_fallback. |
| `scenario_matrix` | `ok` | Сценарная матрица выбрала UI-actions и escalation policy. |
| `answer_quality_gate` | `passed` | Ответ проверен на секреты, traceback, unsafe claims и AI-policy. |
| `ai_guard` | `not_used` | OpenAI не требуется для core-flow, если metadata openai_required=false. |
| `delivery_plan` | `send` | Финальный план доставки готов без раскрытия секретов и PII. |

## Проверка

```bash
python scripts/build_answer_trace_examples.py --check
```
