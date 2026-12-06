#!/usr/bin/env bash
# Runs ON the server. Dumps the database to ~/apps/stf38/backups/stf38-<time>.sql.gz,
# pruning dumps older than 14 days.
# Cron (daily 02:00):
#   0 2 * * * $HOME/apps/stf38/src/stf38/deploy/backup-db.sh >> $HOME/apps/stf38/backups/backup.log 2>&1
# Restore into the running stack:
#   cd ~/apps/stf38/src/stf38/deploy
#   gunzip -c ~/apps/stf38/backups/<file>.sql.gz | ENV_FILE=~/apps/stf38/.env docker compose \
#     --env-file ~/apps/stf38/.env exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
set -euo pipefail
app="${STF38_HOME:-$HOME/apps/stf38}"
cd "$(dirname "$0")"
export ENV_FILE="$app/.env"
mkdir -p "$app/backups"
out="$app/backups/stf38-$(date +%Y%m%d-%H%M%S).sql.gz"
docker compose --env-file "$ENV_FILE" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' | gzip > "$out"
find "$app/backups" -maxdepth 1 -name 'stf38-*.sql.gz' -mtime +14 -delete
echo "Saved $out"
