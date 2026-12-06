#!/usr/bin/env bash
# Dump the database to deploy/backups/stf38-<timestamp>.sql.gz; dumps older than 14 days are pruned.
# Cron (daily 02:00):  0 2 * * * /path/to/stf38/deploy/backup-db.sh >> /path/to/stf38/deploy/backups/backup.log 2>&1
# Restore into a running stack:
#   gunzip -c backups/<file>.sql.gz | docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p backups
out="backups/stf38-$(date +%Y%m%d-%H%M%S).sql.gz"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' | gzip > "$out"
find backups -maxdepth 1 -name 'stf38-*.sql.gz' -mtime +14 -delete
echo "Saved $out"
