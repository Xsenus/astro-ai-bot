# Политика redaction перед внешним AI

Этот документ описывает Stage 7.16 слой защиты prompt-ов. Он нужен только для режима, когда внешний OpenAI-compatible provider явно включён. По умолчанию live OpenAI отключён, а пользовательские сообщения закрываются локальным каталогом, knowledge-base и dynamic answer builder.

## Что заменяется

```text
OpenAI API keys
Telegram bot tokens
Fernet keys
DATABASE_URL / Redis URL
SECRET_KEY / ADMIN_PASSWORD / TOKEN_ENCRYPTION_KEY assignments
email / phone
точные даты и время рождения
координаты
URL с token/secret/password/signature query
```

## Проверенные synthetic examples

| Case | Redactions | Safe after redaction |
|---|---:|---:|
| `contact_and_birth_data` | birth_date=1, birth_time=1, email=1, phone=1 | `true` |
| `telegram_and_openai_tokens` | openai_api_key=1, telegram_bot_token=1 | `true` |
| `database_and_fernet` | database_url=1, env_secret=1 | `true` |
| `url_secret_and_coordinates` | coordinates=1, url_secret=1 | `true` |

## Контракт безопасности

- Redaction не разрешает внешний AI сам по себе: решение остаётся за `AIExecutionDecisionService` и runtime settings.
- В prompt уходит redacted-текст и счётчики замен, а не исходные секреты.
- Если local intent или local knowledge нашли ответ, внешний AI не вызывается даже при `allow_external_ai=true`.
- Этот документ пересобирается командой `python scripts/build_ai_redaction_examples.py` и проверяется в `validate_local.sh`.
