<!-- Русский комментарий: этот документ входит в пакет документации ASTRO AI. Он описывает операционные, security или staging-процедуры; английские команды оставлены как есть, чтобы их можно было копировать на сервер. -->

# Backup and restore

## Backup

The backup script creates a PostgreSQL SQL dump through Docker Compose and stores it in `backups/`.

```bash
./scripts/backup_postgres.sh
```

Optional variables:

```bash
BACKUP_DIR=backups POSTGRES_SERVICE=postgres POSTGRES_USER=astro POSTGRES_DB=astro_ai_bot ./scripts/backup_postgres.sh
```

The script does not store database passwords. It uses the running Compose service and PostgreSQL environment already configured for the stack.

## Restore

Restoring is intended for staging/manual recovery. It can overwrite or duplicate rows depending on the dump contents. Make a fresh backup before restore.

```bash
RESTORE_CONFIRM=yes ./scripts/restore_postgres.sh backups/astro_ai_bot_YYYYmmddTHHMMSSZ.sql
```

Optional variables:

```bash
POSTGRES_SERVICE=postgres POSTGRES_USER=astro POSTGRES_DB=astro_ai_bot RESTORE_CONFIRM=yes ./scripts/restore_postgres.sh backups/file.sql
```

## Validation after restore

```bash
docker compose up -d postgres redis app
curl -f http://localhost:8000/health/db
./scripts/smoke_api.sh
./scripts/smoke_mock_payment.sh
```

## Backup policy TODOs before production

- automate scheduled backups;
- encrypt backups at rest;
- store backups outside the VPS;
- test restore regularly;
- document retention period;
- alert if backup fails.
