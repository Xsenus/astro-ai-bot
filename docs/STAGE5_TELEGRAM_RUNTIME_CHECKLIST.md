<!-- Русский комментарий: этот документ входит в пакет документации ASTRO AI. Он описывает операционные, security или staging-процедуры; английские команды оставлены как есть, чтобы их можно было копировать на сервер. -->

# Stage 5 Telegram runtime checklist

- [ ] active bots loaded from `BotRegistry`
- [ ] inactive bots ignored
- [ ] missing or broken token does not crash registry or app startup
- [ ] bot token masked in UI/log-safe data
- [ ] polling does not start when `ALLOW_LIVE_TELEGRAM_CALLS=false`
- [ ] polling skips misconfigured bots
- [ ] webhook URL available for every bot in admin
- [ ] webhook endpoint accepts valid secret
- [ ] webhook endpoint rejects invalid secret
- [ ] webhook endpoint rejects unknown bot_id
- [ ] `/dev/telegram/update/{bot_id}` works in development/test mode
- [ ] simulated `/start` creates user with correct bot_id
- [ ] delivery service simulates `send_message` with live calls disabled
- [ ] delivery service simulates `send_document` with live calls disabled
- [ ] report resend uses `report.bot_id`
- [ ] payment completion notifies/report-delivers through correct bot_id
- [ ] admin Telegram page opens
- [ ] admin webhook secret generation works
- [ ] `scripts/smoke_telegram_flow.sh` passes
- [ ] no live Telegram calls are made unless explicitly enabled
