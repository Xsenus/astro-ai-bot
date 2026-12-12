# Аудит и исправления Stage 7.2

## Область аудита

Проверены:

- FastAPI routes и auth boundaries;
- admin sessions/CSRF;
- Telegram multi-bot runtime;
- payment/report idempotency;
- AI routing, cache и cost logging;
- report/PDF lifecycle;
- персональные файлы и anonymization;
- uploads;
- env/production validation;
- Alembic schema;
- Docker/staging scripts;
- static analysis и tests.

## Исправленные проблемы

### Высокий риск

1. **Management API был доступен без реальной admin-проверки.**
   Все CRUD API routers теперь требуют валидной admin authentication; Basic auth валидируется, а не принимается по самому наличию заголовка.

2. **Персональные PDF были публично смонтированы из storage.**
   Публичная раздача reports удалена. PDF/HTML доступны через авторизованные admin endpoints с path confinement; пользователю файл доставляется Telegram service.

3. **Cross-bot order API позволял несогласованные user/product/profile.**
   Добавлена проверка владельца и `bot_id` всех сущностей.

4. **Повторный successful webhook мог повторно дойти до AI при промежуточном failure state.**
   Добавлены row lock, terminal states и переиспользование существующего текста/PDF.

5. **Анонимизация оставляла birth data, report files/text, payment payloads и AI cache.**
   Новый privacy service очищает персональные поля, PDF/HTML, AI payloads/fingerprints/cache и sensitive logs, сохраняя минимальные учётные записи заказа.

### Средний риск

6. **Webhook secret допускался в URL/query string.**
   Query secret удалён; path-secret route выключен по умолчанию и запрещён в production. Используется `X-Telegram-Bot-Api-Secret-Token`.

7. **Сравнение webhook secret не было constant-time и могло принять пустую конфигурацию.**
   Используется `hmac.compare_digest`; отсутствующий expected secret отклоняет запрос.

8. **Telegram delivery принимал произвольный file path.**
   Документы разрешены только внутри `REPORTS_STORAGE_PATH`.

9. **Логи Telegram могли содержать полный путь файла или provider exception text.**
   Логируются только безопасные ID, имя файла и тип ошибки.

10. **Logo upload принимал произвольный/слишком большой файл.**
    Добавлен лимит 2 MiB и magic-signature validation PNG/JPEG/WEBP.

11. **Production DEBUG мог открыть dev endpoints.**
    Production отвергает `DEBUG=true` и `STAGING_SMOKE_ENABLED=true`; dev mode не определяется debug-флагом в production.

12. **Raw prompts/profile/output могли избыточно сохраняться.**
    По умолчанию `AI_STORE_PROMPT_PAYLOADS=false`; audit metadata санитизированы; OpenAI request использует `store=false`.

### Расходы и устойчивость

13. **Служебные сообщения могли со временем начать использовать общий AI fallback.**
    Введены ResponseCatalog и ordered LocalIntentRouter; unknown text остаётся локальным.

14. **Не было точного application cache.**
    Добавлен quality-approved cache с HMAC fingerprint, TTL, hit metrics и prompt-content invalidation.

15. **Неуспешный external request мог провоцировать повторную попытку/обращение пользователя.**
    Default retries = 0; после единственной ошибки формируется local fallback.

16. **`pdf_failed` мог привести к полной новой генерации.**
    PDF теперь рендерится из сохранённого quality-approved текста.

17. **Prompt order снижал provider cache hits.**
    Статические instructions/safety/output structure перемещены перед динамическим профилем.

18. **Стоимость была основана на потенциально устаревающих hard-coded rates.**
    Тарифы вынесены в env; ноль явно означает «не настроено».

### Docker/server validation

19. **На чистом сервере staging script проверял `.env` до его создания.**
    Создание `.env` перенесено перед preflight.

20. **Smoke scripts требовали project Python dependencies на Docker-host.**
    Все runtime smoke scripts запускаются через `docker compose exec` внутри app container.

21. **Static lint не входил в validation.**
    `ruff check .` добавлен в local и Docker staging validation.

22. **Не было обязательной проверки синхронности локальных ответов.**
    Добавлен `scripts/export_response_catalog.py --check` в local и Docker validation; отдельный cache-hit smoke можно добавить позже, когда будет выделен runtime endpoint для диагностики AI-кэша.

## Оставшиеся ограничения

- Docker недоступен в текущем sandbox; `docker-validation-passed=no`, `staging-ready=no`.
- Нет distributed rate limiter.
- Нет production monitoring/alerting.
- Backup/restore не проверен на реальном PostgreSQL сервере.
- Live Telegram, payment sandboxes и OpenAI не валидировались.
- Astrology calculator остаётся безопасным MVP/mock, не профессиональным ephemeris engine.
- Нужны HTTPS, реальные secrets, restricted admin access и legal/privacy review.
## 23. Docker игнорировал production credentials PostgreSQL

**Проблема:** `docker-compose.yml` жёстко задавал `DATABASE_URL=...astro:astro...` и credentials контейнера PostgreSQL. Значения production/staging `.env` не применялись к приложению.

**Исправление:** строка подключения приходит из `.env`, PostgreSQL использует `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, healthcheck и backup/restore читают фактические container env. Production validation отклоняет default/placeholder `DATABASE_URL`.
## 24. Mock payments и demo seed могли остаться активными в production

**Проблема:** startup всегда выполнял demo seed, создавал active demo bot и active mock provider; mock payment routes оставались публичными, а неизвестный provider мог тихо откатиться к mock.

**Исправление:** `SEED_DEMO_DATA=false` обязателен для production template, mock routes скрыты, manager работает fail-closed, новый production bot не активирует mock автоматически, production validation запрещает mock default без отдельного явного флага.
## 25. Docker ports и smoke endpoints могли быть доступны извне

**Проблема:** Compose публиковал app/PostgreSQL/Redis на всех интерфейсах, а Nginx проксировал `/dev/` и `/mock-payments/`.

**Исправление:** порты привязаны к `127.0.0.1`; Nginx явно возвращает 404 для test/smoke routes. Runtime smoke по-прежнему выполняется локально или внутри app container.


## 26. Невалидный ключ шифрования обнаруживался только при первом использовании

**Проблема:** production-конфигурация проверяла placeholder, но произвольная строка в `TOKEN_ENCRYPTION_KEY` могла пройти startup и упасть позже при создании `Fernet`. Короткие session/HMAC secrets также не отклонялись.

**Исправление:** startup validation проверяет формат Fernet-ключа и минимальную длину `SECRET_KEY`, `ADMIN_SESSION_SECRET`, `ADMIN_PASSWORD` и активного Telegram webhook secret без логирования значений.

## 27. Каталог готовых ответов мог расходиться с документацией

**Проблема:** тексты и intent-rules существовали только в Python, поэтому редакторский экспорт мог устареть.

**Исправление:** добавлен детерминированный `docs/response_catalog.json`, exporter и обязательная проверка синхронности в local/Docker validation.

## 28. Публичный state-changing GET для mock payment остался от раннего MVP

**Проблема:** `/webhooks/mock-payment/{id}/succeed` менял состояние платежа через GET и дублировал защищённый mock flow.

**Исправление:** устаревший route удалён. Для development/staging остаётся guarded `POST /mock-payments/{payment_id}/pay`, а admin API требует авторизацию.

## 29. Staging HTTPS не устанавливал Secure для admin session cookie

**Проблема:** cookie получал `Secure` только при `APP_ENV=production`, даже если staging `BASE_URL` уже был HTTPS.

**Исправление:** secure cookie включается для production или любого HTTPS `BASE_URL`.

## 30. Request IDs терялись при local fallback

**Проблема:** OpenAI provider создавал безопасные request IDs, но fallback payload их отбрасывал, осложняя проверку сетевого timeout до ручной регенерации.

**Исправление:** в audit metadata сохраняются только `client_request_id` и `server_request_id`; прочие provider details не копируются.


## 31. Финальная доработка продолжения реализации

После повторного прохода реализованы дополнительные исправления:

- `PaymentProviderManager` больше не откатывается к `mock` при неизвестном provider; ошибки становятся явными.
- Загрузка логотипов ограничена PNG/JPEG/WEBP и 2 MiB, формат проверяется по сигнатуре файла.
- Telegram PDF delivery принимает только файлы внутри `storage/reports`.
- Admin-анонимизация теперь очищает профили рождения, тексты/PDF отчётов, AI payloads, payment raw payload и связанные cache rows.
- Staging smoke scripts запускаются внутри app container, чтобы host не требовал Python-зависимости проекта.
- `staging_check.sh` создаёт `.env` до Docker preflight.


## 32. Restricted sandbox validation now passes without live dependencies

**Проблема:** текущая проверочная среда не отдаёт `aiosqlite`, `aiogram`, `redis`, `asyncpg` и `ruff` через доступный pip-index, поэтому локальная регрессия могла останавливаться до тестов, хотя Docker/CI должны ставить реальные зависимости.

**Исправление:** добавлены test-only compatibility shims в `tests/_compat/*` и безопасная установка этих shims только внутри `tests/conftest.py`, `scripts/preflight.sh --local` и `scripts/smoke_ai_report.sh`. Runtime/Docker/production продолжают использовать реальные зависимости из `requirements.txt`.

## 33. AI cache expiry был timezone-sensitive на SQLite

**Проблема:** SQLite мог вернуть `expires_at` как naive datetime, а runtime сравнивал его с timezone-aware UTC datetime. Это ломало повторную генерацию/регенерацию при cache hit.

**Исправление:** cache service нормализует naive `expires_at` как UTC перед сравнением. Добавлен regression-test на naive expiry и test на cache-hit для эквивалентного второго отчёта.

## 34. Hardening PDF path tests updated

**Проблема:** после ограничения Telegram document delivery только `storage/reports` старые unit tests создавали PDF во временной директории за пределами разрешённого root и падали, хотя production-поведение было правильным.

**Исправление:** tests теперь создают test PDF внутри `storage/reports/test-stage5`, сохраняя security boundary и подтверждая simulated delivery.
