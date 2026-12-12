# Answer Quality and Safety Gate

Stage 7.12 добавляет локальный quality gate для каждого ответа, который может быть отправлен пользователю, оператору или сохранён в audit-log.

## Зачем нужен слой

Система умеет работать как без OpenAI, так и в hybrid-режиме. Поэтому качество ответа нельзя отдавать на внешний AI: перед отправкой каждый текст должен пройти локальные детерминированные проверки.

`AnswerQualityService` проверяет:

- пустой или слишком короткий ответ;
- превышение комфортной длины Telegram-сообщения;
- возможные секреты: OpenAI key, Telegram token, Fernet key, DATABASE_URL, env secrets;
- медицинские диагнозы и обещания лечения;
- финансовые гарантии и обещания 100% дохода;
- фаталистичные прогнозы;
- небезопасные ярлыки для детских отчётов;
- traceback и внутренние ошибки;
- сырой JSON вместо человекочитаемого ответа;
- использование AI без явного разрешения.

## Как работает в runtime

```text
analysis pipeline
  ↓
AnswerOrchestrator
  ↓
AnswerQualityService.evaluate_answer
  ↓
passed/warning -> отправить обычный ответ
blocked        -> заменить на безопасный fallback + contact_support
```

Если ответ заблокирован, пользователю не отправляется исходный текст. Вместо него используется локальный `unknown_command`, а в metadata сохраняется безопасный отчёт `answer_quality` без секретов.

## Каталог ответов

`python scripts/answer_quality_audit.py` проверяет весь `docs/response_catalog.json`:

```bash
python scripts/answer_quality_audit.py
python scripts/answer_quality_audit.py --check
```

Скрипт генерирует:

- `docs/answer_quality_audit.json`;
- `docs/ANSWER_QUALITY_AUDIT.md`.

`./scripts/validate_local.sh` запускает `--check`, поэтому изменения в каталоге не могут пройти локальную валидацию, если появились critical/error findings.

## Важное ограничение

Это не юридическое заключение и не замена ручного review. Gate ловит технически проверяемые риски и защищает default-flow, но перед production всё равно нужны privacy/legal review, restricted admin access, monitoring и live-sandbox validation.
