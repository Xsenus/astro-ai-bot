<!-- Русский комментарий: этот документ входит в пакет документации ASTRO AI. Он описывает операционные, security или staging-процедуры; английские команды оставлены как есть, чтобы их можно было копировать на сервер. -->

# Stage 7 Docker/staging validation checklist

Use this machine-readable checklist on the server/CI runner. Each item should be checked only after the real server command succeeds.

- [ ] docker --version passed
- [ ] docker compose version passed
- [ ] preflight docker passed
- [ ] docker compose config passed
- [ ] docker compose build passed
- [ ] postgres started
- [ ] redis started
- [ ] app started
- [ ] alembic upgrade head passed
- [ ] seed passed
- [ ] compileall passed
- [ ] pytest passed
- [ ] /health passed
- [ ] /api/health passed
- [ ] /health/db passed
- [ ] /admin/ opened
- [ ] /admin/bots opened
- [ ] /admin/bots/{bot_id}/telegram opened
- [ ] /admin/users opened
- [ ] /admin/orders opened
- [ ] /admin/payments opened
- [ ] /admin/reports opened
- [ ] /admin/products opened
- [ ] /admin/payment-settings opened
- [ ] /admin/prompts opened
- [ ] /admin/report-settings opened
- [ ] /admin/ai opened
- [ ] /admin/logs opened
- [ ] mock payment page opened
- [ ] mock payment POST succeeded
- [ ] repeated mock payment did not duplicate report
- [ ] order completed
- [ ] report created
- [ ] PDF file exists
- [ ] smoke_telegram_flow passed
- [ ] /dev/telegram/update/{bot_id} accepted /start in staging smoke mode
- [ ] user created with correct bot_id from simulated Telegram update
- [ ] Telegram delivery simulated without live API calls
- [ ] smoke_ai_report passed
- [ ] ai_generation row created
- [ ] quality check passed
- [ ] app logs have no critical errors
- [ ] postgres logs have no critical errors
- [ ] redis logs have no critical errors
