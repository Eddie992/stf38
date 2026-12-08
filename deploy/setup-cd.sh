#!/usr/bin/env bash
# One-time setup of push-to-deploy, run from the Mac. Safe to re-run: every step skips if done.
#   LETSENCRYPT_AGREE_TOS=yes ./setup-cd.sh contabo stf38.example.com you@example.com
#   (the variable records that you accept the Let's Encrypt Subscriber Agreement)
#
# 1. Server gets two read-only GitHub deploy keys (one per repo) and clones both repos.
# 2. Server gets ~/apps/stf38/.env with fresh secrets for the domain.
# 3. A CI key is made: GitHub Actions can SSH in with it, but it may ONLY run server-deploy.sh.
#    Its private half goes straight into GitHub secrets and is never kept on this Mac.
# 4. If Docker is installed: start the shared edge proxy and run the first deploy.
set -euo pipefail
cd "$(dirname "$0")"

host="${1:?usage: ./setup-cd.sh <ssh-host> [domain] [letsencrypt-email]}"
domain="${2:-}"
email="${3:-}"
owner="Eddie992"
repos=(stf38 stf-38-frontend)
say() { printf '\n==> %s\n' "$*"; }

say "Server: GitHub deploy keys"
for repo in "${repos[@]}"; do
  ssh "$host" "test -f ~/.ssh/gh_$repo || ssh-keygen -q -t ed25519 -N '' -C 'vps deploy key $repo' -f ~/.ssh/gh_$repo
    grep -q 'Host github-$repo\$' ~/.ssh/config 2>/dev/null || printf '%s\n' \
      'Host github-$repo' '  HostName github.com' '  User git' '  IdentityFile ~/.ssh/gh_$repo' '  IdentitiesOnly yes' '' >> ~/.ssh/config
    chmod 600 ~/.ssh/config"
  pub="$(ssh "$host" "cat ~/.ssh/gh_$repo.pub")"
  if gh api "repos/$owner/$repo/keys" --jq '.[].key' | grep -qF "$(echo "$pub" | awk '{print $2}')"; then
    echo "$repo: deploy key already on GitHub"
  else
    tmp="$(mktemp)"; echo "$pub" > "$tmp"
    gh repo deploy-key add "$tmp" -R "$owner/$repo" --title "vps $host (read-only)"
    : > "$tmp"
  fi
done

say "Server: clone repos into ~/apps/stf38/src"
ssh "$host" 'ssh-keygen -F github.com >/dev/null || ssh-keyscan -t ed25519 github.com >> ~/.ssh/known_hosts 2>/dev/null; mkdir -p ~/apps/stf38/src'
for repo in "${repos[@]}"; do
  ssh "$host" "test -d ~/apps/stf38/src/$repo/.git \
    && echo '$repo: already cloned' \
    || git clone --quiet -b directory-branches git@github-$repo:$owner/$repo.git ~/apps/stf38/src/$repo"
  # Later steps copy files from these clones (init-env, edge config): use the latest commit.
  ssh "$host" "git -C ~/apps/stf38/src/$repo pull --quiet --ff-only origin directory-branches \
    && git -C ~/apps/stf38/src/$repo log -1 --format='$repo at %h %s'"
done

if [ -n "$domain" ]; then
  say "Server: ~/apps/stf38/.env for $domain"
  if ssh "$host" 'test -e ~/apps/stf38/.env'; then
    echo "exists; keeping it (secrets are never regenerated)"
  else
    ssh "$host" "cd ~/apps/stf38/src/stf38/deploy && umask 077 && LETSENCRYPT_AGREE_TOS='${LETSENCRYPT_AGREE_TOS:-no}' ./init-env.sh '$domain' '$email' > ~/apps/stf38/.env"
    echo "created (mode 600)"
  fi
else
  echo "(no domain given: skipping .env; re-run with the domain)"
fi

say "CI key: GitHub Actions -> server, limited to server-deploy.sh"
user="$(ssh "$host" whoami)"
ip="$(ssh -G "$host" | awk '/^hostname /{print $2}')"
if ssh "$host" 'grep -q "github-actions-stf38" ~/.ssh/authorized_keys'; then
  echo "already installed on the server"
else
  tmp="$(mktemp -d)"
  ssh-keygen -q -t ed25519 -N '' -C github-actions-stf38 -f "$tmp/ci"
  ssh "$host" "printf '%s\n' 'restrict,command=\"\$HOME/apps/stf38/src/stf38/deploy/server-deploy.sh\" $(cat "$tmp/ci.pub")' >> ~/.ssh/authorized_keys"
  # Pin the server's real host key (read over the already-trusted SSH connection, not a keyscan).
  known="$ip $(ssh "$host" 'cat /etc/ssh/ssh_host_ed25519_key.pub' | awk '{print $1" "$2}')"
  for repo in "${repos[@]}"; do
    gh secret set DEPLOY_SSH_KEY -R "$owner/$repo" < "$tmp/ci"
    gh secret set DEPLOY_KNOWN_HOSTS -R "$owner/$repo" --body "$known"
    gh secret set DEPLOY_HOST -R "$owner/$repo" --body "$ip"
    gh secret set DEPLOY_USER -R "$owner/$repo" --body "$user"
  done
  : > "$tmp/ci"   # private key now only exists in GitHub secrets
  echo "installed; secrets set in both repos"
fi

say "Docker"
if ! ssh "$host" 'docker info >/dev/null 2>&1'; then
  echo "Docker is not installed (or $user is not in the docker group yet)."
  echo "Run once:  ssh -t $host 'sudo bash ~/apps/stf38/src/stf38/deploy/vps-setup.sh'"
  echo "then re-run this script."
  exit 0
fi

say "Server: shared edge (~/edge: nginx + certbot)"
ssh "$host" 'set -e
  src=~/apps/stf38/src/stf38/deploy/edge
  mkdir -p ~/edge/nginx/sites
  test -f ~/edge/docker-compose.yml || cp $src/docker-compose.yml ~/edge/
  test -d ~/edge/nginx/conf.d || cp -R $src/nginx/conf.d ~/edge/nginx/
  test -d ~/edge/nginx/snippets || cp -R $src/nginx/snippets ~/edge/nginx/
  cd ~/edge && docker compose up -d'

if ssh "$host" 'test -e ~/apps/stf38/.env'; then
  say "First deploy"
  ssh "$host" '~/apps/stf38/src/stf38/deploy/server-deploy.sh'
fi
