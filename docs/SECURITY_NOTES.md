<!-- Русский комментарий: этот документ входит в пакет документации ASTRO AI. Он описывает операционные, security или staging-процедуры; английские команды оставлены как есть, чтобы их можно было копировать на сервер. -->

# Security notes

## Secrets

- Secrets must be provided through environment variables or encrypted database fields.
- Never commit `.env`.
- Telegram bot tokens are stored encrypted and displayed masked.
- Payment provider secrets and webhook secrets are stored encrypted/masked.
- OpenAI API keys must not be logged.
- `SECRET_KEY`, `ADMIN_SESSION_SECRET`, and `TOKEN_ENCRYPTION_KEY` must be generated before production.
- Production defaults and obvious placeholders are rejected by runtime validation.

## Admin access

- Admin login uses session cookies.
- Change `ADMIN_USERNAME` and `ADMIN_PASSWORD` before staging exposure.
- Restrict `/admin` by VPN, IP allowlist, or private network before production.
- Admin actions are logged in `admin_logs`.

## Webhooks and live calls

- HTTPS is required for production webhook URLs.
- Telegram webhook secrets are required for webhook mode.
- Payment webhook signatures/secrets must be verified.
- For direct YooMoney payments, verify the HMAC-SHA256 `sign` on all form fields except the signature. Reject duplicate keys, test events, unaccepted transfers, mismatched recipients, labels and amounts. The price matches `withdraw_amount` in RUB. The credited `amount` can be lower due to commission. A browser redirect never marks an order paid.
- Each YooMoney wallet accepts a single notification URL. Keep the HTTP notification secret encrypted. The buyer can see the receiver number on the form. Do not log incoming form bodies or store sender details. Reconcile additional transfers for an already settled label manually.
- Live Telegram, live payments, and live AI calls are disabled by default.
- `STAGING_SMOKE_ENABLED` must stay false in production.

## Personal data

The system stores Telegram IDs, profile names, birth date/time/city, report text, payment/order metadata, and possibly child-related report inputs. Treat these as personal data.

## Child reports

Child report prompts and quality checks should avoid labels, diagnoses, deterministic predictions, or pressure on parents. Review generated content before public launch.

## Data deletion

The MVP includes a safe data deletion/anonymization path, but production launch needs a reviewed and tested deletion workflow, including reports and backups policy.

## Disclaimers

Reports must include astrology/entertainment/self-reflection disclaimers. Finance, health, and child report sections must not include guarantees, diagnoses, or professional advice claims.

## Rate limiting TODO

Add rate limiting for:

- login attempts;
- webhook endpoints;
- dev/staging smoke endpoints;
- report generation;
- payment creation.

## Monitoring TODO

Add alerting for:

- failed migrations;
- failed payment webhooks;
- AI generation failures;
- quality check failures;
- Telegram delivery failures;
- PDF rendering failures;
- storage disk usage;
- database backup failures.
