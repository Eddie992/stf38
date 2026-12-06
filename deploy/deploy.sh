#!/usr/bin/env bash
# Deploy the committed code of both repos to a server over SSH. No GitHub access needed there.
#   ./deploy.sh contabo                   # ssh host alias (or user@ip)
#   ./deploy.sh contabo --stage-only      # copy code, don't build/start (e.g. Docker not installed yet)
#
# Server layout (under ~/stf38):
#   .env                     settings + secrets (created once by: ./deploy.sh <host> --init <domain-or-ip>)
#   releases/<time>-<sha>/   {stf38, stf-38-frontend}: one folder per deploy
#   current -> releases/...  the release that is running (rollback: point it back and run compose up)
set -euo pipefail
cd "$(dirname "$0")"
BE="$(cd .. && pwd)"
FE="$(cd ../../stf-38-frontend && pwd)"

host="${1:?usage: ./deploy.sh <ssh-host> [--stage-only | --init <domain-or-ip>]}"
mode="${2:-deploy}"

if [ "$mode" = "--init" ]; then
  site="${3:?usage: ./deploy.sh <host> --init <domain-or-ip>}"
  ssh "$host" 'mkdir -p ~/stf38 && test ! -e ~/stf38/.env' \
    || { echo "~/stf38/.env already exists on $host; not overwriting secrets." >&2; exit 1; }
  # Generate locally with init-env.sh into a temp dir, then stream it over (never stored on this Mac).
  tmp="$(mktemp -d)"
  cp init-env.sh .env.example "$tmp/"
  (cd "$tmp" && ./init-env.sh "$site" >/dev/null)
  ssh "$host" 'umask 077 && cat > ~/stf38/.env' < "$tmp/.env"
  : > "$tmp/.env"
  echo "Created ~/stf38/.env on $host for $site"
  exit 0
fi

for repo in "$BE" "$FE"; do
  if [ -n "$(git -C "$repo" status --porcelain --untracked-files=no)" ]; then
    echo "Note: $(basename "$repo") has uncommitted changes; deploying the last commit only." >&2
  fi
done

rel="$(date +%Y%m%d-%H%M%S)-$(git -C "$BE" rev-parse --short HEAD)-$(git -C "$FE" rev-parse --short HEAD)"
dir="stf38/releases/$rel"
echo "==> Copying release $rel to $host"
ssh "$host" "mkdir -p ~/$dir"
git -C "$BE" archive --prefix=stf38/ HEAD | ssh "$host" "tar -x -C ~/$dir"
git -C "$FE" archive --prefix=stf-38-frontend/ HEAD | ssh "$host" "tar -x -C ~/$dir"

if [ "$mode" = "--stage-only" ]; then
  echo "Staged in ~/$dir (not started)."
  exit 0
fi

echo "==> Building and starting on $host"
ssh "$host" "set -e
  test -f ~/stf38/.env || { echo 'Missing ~/stf38/.env: run ./deploy.sh $host --init <domain-or-ip>' >&2; exit 1; }
  cd ~/$dir/stf38/deploy
  export ENV_FILE=\$HOME/stf38/.env
  docker compose --env-file \"\$ENV_FILE\" up -d --build --remove-orphans
  ln -sfn ~/$dir ~/stf38/current
  docker compose --env-file \"\$ENV_FILE\" ps --format '{{.Service}}: {{.Status}}'"

# Smoke test from here against the public address.
site="$(ssh "$host" "grep -E '^(SITE_ADDRESS|DJANGO_ALLOWED_HOSTS)=' ~/stf38/.env")"
addr="$(echo "$site" | sed -n 's/^SITE_ADDRESS=//p')"
if [ "$addr" = ":80" ] || [ -z "$addr" ]; then
  url="http://$(echo "$site" | sed -n 's/^DJANGO_ALLOWED_HOSTS=//p' | cut -d, -f1)"
else
  url="https://$addr"
fi
echo "==> Smoke test $url"
./smoke-test.sh "$url"
echo "Deployed $rel -> $url"
