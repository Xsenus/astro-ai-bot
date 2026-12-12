<!-- Русский комментарий: этот документ входит в пакет документации ASTRO AI. Он описывает операционные, security или staging-процедуры; английские команды оставлены как есть, чтобы их можно было копировать на сервер. -->

# Rollback guide

Rollback is manual in this MVP. Do not assume automatic rollback exists.

## 1. Rollback to previous archive

Before updating, keep:

- previous project archive;
- current `.env`;
- PostgreSQL backup from `./scripts/backup_postgres.sh`;
- deployment notes and validation logs.

Rollback steps:

```bash
docker compose down
cd ..
rm -rf astro_ai_bot_failed
mv astro_ai_bot astro_ai_bot_failed
unzip previous_astro_ai_bot.zip -d astro_ai_bot
cd astro_ai_bot
cp ../astro_ai_bot_failed/.env .env
docker compose build
docker compose up -d postgres redis app
```

Then validate:

```bash
curl -f http://localhost:8000/health
curl -f http://localhost:8000/health/db
./scripts/smoke_api.sh
```

## 2. Rollback after failed migration

If a migration fails before modifying data, fix the migration or return to the previous archive. If data was changed, restore from backup:

```bash
RESTORE_CONFIRM=yes ./scripts/restore_postgres.sh backups/astro_ai_bot_YYYYmmddTHHMMSSZ.sql
```

Then start services and run smoke checks.

## 3. Rollback Docker image

The current Compose setup builds locally and does not tag versioned images automatically. To rollback an image, rebuild from the previous archive:

```bash
docker compose build --no-cache app
docker compose up -d app
```

## 4. Restore database from backup

Use `docs/BACKUP_RESTORE.md`. Always confirm the target database and backup file before running restore.

## 5. Post-rollback checks

```bash
curl -f http://localhost:8000/health
curl -f http://localhost:8000/api/health
curl -f http://localhost:8000/health/db
./scripts/smoke_api.sh
./scripts/smoke_mock_payment.sh
./scripts/smoke_ai_report.sh
```

Review logs:

```bash
docker compose logs app
docker compose logs postgres
docker compose logs redis
```
