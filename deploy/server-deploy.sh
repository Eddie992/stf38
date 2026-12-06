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
#   ~/edge/caddy/sites/stf38.caddy   this project's route on the shared edge proxy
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

  # Route the domain on the shared edge proxy.
  local domain
  domain="$(sed -n 's/^DOMAIN=//p' "$env_file")"
  if [ -n "$domain" ]; then
    sed "s/__DOMAIN__/$domain/" edge-site.caddy > "$HOME/edge/caddy/sites/stf38.caddy"
    docker exec edge-caddy caddy reload --config /etc/caddy/Caddyfile >/dev/null
    log "edge route: $domain -> stf38-web"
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

# Wrapped in main so bash has read the whole script before git pull can replace it.
main "$@"
exit
