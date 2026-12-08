#!/usr/bin/env bash
# Print a fresh .env (random secrets) for a domain to stdout.
#   ./init-env.sh stf38.example.com [letsencrypt-email] > .env
# LETSENCRYPT_AGREE_TOS is yes only if that variable is exported as yes.
set -euo pipefail
cd "$(dirname "$0")"

domain="${1:?usage: ./init-env.sh <domain> [letsencrypt-email]}"
email="${2:-}"
agree="no"; [ "${LETSENCRYPT_AGREE_TOS:-}" = "yes" ] && agree="yes"
rand() { openssl rand -hex "$1"; }

sed -e "s|^DOMAIN=.*|DOMAIN=$domain|" \
    -e "s|^LETSENCRYPT_EMAIL=.*|LETSENCRYPT_EMAIL=$email|" \
    -e "s|^LETSENCRYPT_AGREE_TOS=.*|LETSENCRYPT_AGREE_TOS=$agree|" \
    -e "s|^DJANGO_ALLOWED_HOSTS=.*|DJANGO_ALLOWED_HOSTS=$domain,localhost,127.0.0.1|" \
    -e "s|^CSRF_TRUSTED_ORIGINS=.*|CSRF_TRUSTED_ORIGINS=https://$domain|" \
    -e "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$(rand 32)|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 24)|" \
    .env.example
