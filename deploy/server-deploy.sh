#!/usr/bin/env bash
# Runs ON the server. Pulls both repos, rebuilds, restarts, routes the domain, smoke-tests.
# Triggered by GitHub Actions over SSH (the CI key can only run this script), or by hand:
#   ~/apps/stf38/src/stf38/deploy/server-deploy.sh
#
# Layout:
#   ~/apps/stf38/.env               settings + secrets (DOMAIN, Django, Postgres)
#   ~/apps/stf38/src/stf38           git clone (backend + this deploy folder)
#   ~/apps/stf38/src/stf-38-frontend git clone (frontend)
#   ~/apps/stf38/deploy.log          one line per step, every deploy
#   ~/edge/nginx/sites/stf38.conf    this project's route on the shared edge Nginx
set -euo pipefail

main() {
  local app="${STF38_HOME:-$HOME/apps/stf38}"
  local branch="${DEPLOY_BRANCH:-directory-branches}"
  local env_file="$app/.env"

  # One deploy at a time: a push to both repos fires two workflows at once.
  exec 9>"$app/.deploy.lock"
  flock 9

  log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*" | tee -a "$app/deploy.log"; }
  [ -f "$env_file" ] || { log "FAIL missing $env_file"; exit 1; }

  for repo in stf38 stf-38-frontend; do
    git -C "$app/src/$repo" fetch --quiet origin "$branch"
    git -C "$app/src/$repo" checkout --quiet "$branch"
    git -C "$app/src/$repo" merge --ff-only --quiet "origin/$branch"
    log "$repo at $(git -C "$app/src/$repo" log -1 --format='%h %s')"
  done

  cd "$app/src/stf38/deploy"
  export ENV_FILE="$env_file"
  log "building and starting"
  docker compose --env-file "$env_file" up -d --build --remove-orphans

  local domain
  domain="$(sed -n 's/^DOMAIN=//p' "$env_file")"
  if [ -n "$domain" ]; then
    route_on_edge "$domain" "$env_file"
  fi

  local port
  port="$(sed -n 's/^HTTP_PORT=//p' "$env_file")"
  if ./smoke-test.sh "http://127.0.0.1:${port:-8101}"; then
    log "smoke test passed"
  else
    log "FAIL smoke test"; exit 1
  fi

  # Old image layers pile up with every build; remove the unused (dangling) ones.
  docker image prune -f >/dev/null
  log "deployed"
}

# Get the HTTPS certificate for the domain (first deploy only), then install the
# route on the shared edge Nginx. The route is only kept if `nginx -t` accepts the
# whole config, so a mistake here can never take the other projects' sites down.
route_on_edge() {
  local domain="$1" env_file="$2"
  local edge="$HOME/edge" site="$HOME/edge/nginx/sites/stf38.conf"

  if ! docker exec edge-nginx test -f "/etc/letsencrypt/live/$domain/fullchain.pem"; then
    local email agree
    email="$(sed -n 's/^LETSENCRYPT_EMAIL=//p' "$env_file")"
    agree="$(sed -n 's/^LETSENCRYPT_AGREE_TOS=//p' "$env_file")"
    if [ "$agree" != "yes" ] || [ -z "$email" ]; then
      log "FAIL no certificate for $domain: set LETSENCRYPT_EMAIL and LETSENCRYPT_AGREE_TOS=yes in .env"
      exit 1
    fi
    log "requesting certificate for $domain"
    docker compose -f "$edge/docker-compose.yml" run --rm --entrypoint certbot certbot \
      certonly --webroot -w /var/www/certbot -d "$domain" \
      --email "$email" --agree-tos --no-eff-email --non-interactive \
      || { log "FAIL certificate for $domain (does its DNS A record point at this server?)"; exit 1; }
  fi

  local backup=""
  if [ -f "$site" ]; then backup="$(cat "$site")"; fi
  sed "s/__DOMAIN__/$domain/g" edge-site.conf > "$site"
  if docker exec edge-nginx nginx -t -q; then
    docker exec edge-nginx nginx -s reload
    log "edge route: https://$domain -> stf38-web"
  else
    if [ -n "$backup" ]; then printf '%s\n' "$backup" > "$site"; else : > "$site"; fi
    log "FAIL edge config rejected by nginx -t; previous route restored"
    exit 1
  fi
}

# Wrapped in main so bash has read the whole script before git pull can replace it.
main "$@"
exit
