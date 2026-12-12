# Answer Quality Audit

Документ генерируется скриптом `python scripts/answer_quality_audit.py`.
Проверка локальная: OpenAI, Telegram и платёжные API не вызываются.

## Итог

- status: `passed`
- score: `1.0`
- passed: `true`
- checked_items: `148051`
- messages: `74051`
- intents: `74000`
- patterns: `150876`

## Findings by severity

- findings: `0`

## Первые findings

Критичных проблем качества локального каталога не найдено.

## Как читать результат

`passed=true` означает, что audit не нашёл error/critical findings. Warning findings допустимы, но требуют review.
Если audit падает, нужно исправлять конкретный response text, intent pattern или ссылку response_key, а не подключать OpenAI.
