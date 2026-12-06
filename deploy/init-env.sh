#!/usr/bin/env bash
# Create deploy/.env with fresh secrets.
#   ./init-env.sh stf38.example.com     # domain -> automatic HTTPS
#   ./init-env.sh 203.0.113.10          # server IP -> plain HTTP
set -euo pipefail
cd "$(dirname "$0")"

host="${1:?usage: ./init-env.sh <domain-or-server-ip>}"
if [ -e .env ]; then
  echo ".env already exists; move it away first if you really want new secrets." >&2
  exit 1
fi

if [[ "$host" =~ ^[0-9]+(\.[0-9]+){3}$ ]]; then
  site=":80"; origin="http://$host"
else
  site="$host"; origin="https://$host"
fi
rand() { openssl rand -hex "$1"; }

sed -e "s|^SITE_ADDRESS=.*|SITE_ADDRESS=$site|" \
    -e "s|^DJANGO_ALLOWED_HOSTS=.*|DJANGO_ALLOWED_HOSTS=$host,localhost,127.0.0.1|" \
    -e "s|^CSRF_TRUSTED_ORIGINS=.*|CSRF_TRUSTED_ORIGINS=$origin|" \
    -e "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$(rand 32)|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 24)|" \
    .env.example > .env
chmod 600 .env
echo "Wrote $(pwd)/.env for $origin"
