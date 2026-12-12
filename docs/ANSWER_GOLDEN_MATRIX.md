# Golden-matrix ответов ASTRO AI

Stage 7.11 добавляет отдельный проверочный слой `AnswerMatrixService` и CLI `scripts/answer_matrix_check.py`. Его задача — не расширять бизнес-логику, а регулярно подтверждать, что типовые обращения пользователя проходят через offline-first анализ и получают безопасный сценарий без OpenAI.

## Что проверяется

Матрица содержит кейсы по группам:

- оплата прошла, но отчёт не пришёл;
- двойное списание;
- повторная отправка PDF;
- удаление персональных данных;
- расходы OpenAI и AI-cache;
- работа без ИИ;
- YooKassa / Prodamus / Telegram Stars статусы;
- Docker healthcheck, Alembic, PDF storage;
- базовые астрологические вопросы;
- backup/restore и staging-ready;
- неизвестное сообщение.

Для каждого кейса проверяется:

```text
answer_text не пустой
ai_used=false, если кейс должен быть локальным
найден ожидаемый intent/audit-tag
есть ожидаемые UI-actions
human_support включён там, где нужен оператор
```

## Запуск

```bash
python scripts/answer_matrix_check.py --check
python scripts/answer_matrix_check.py --json --check
```

`validate_local.sh` запускает эту проверку автоматически.

## Почему это снижает обращения к OpenAI

Golden-matrix защищает от регрессий, когда новая широкая regex-формулировка перехватывает важный платежный или privacy intent. Например, Stage 7.11 добавил priority-intents для `Prodamus failed` и `PDF storage`, чтобы они не уходили в общий ops/AI fallback.

Критичный принцип:

```text
известный вопрос -> локальный ответ -> сценарный план -> UI/support шаги
unknown вопрос -> локальный fallback -> оператор при необходимости
OpenAI -> только при явном allow_external_ai + ALLOW_LIVE_AI_CALLS=true
```
