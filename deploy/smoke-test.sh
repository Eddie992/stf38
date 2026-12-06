#!/usr/bin/env bash
# Check a running stack end to end:  ./smoke-test.sh http://localhost   (or https://your-domain)
# Optional login check:  LOGIN_EMAIL=... LOGIN_PASSWORD=... ./smoke-test.sh <url>
set -uo pipefail
base="${1:?usage: ./smoke-test.sh <base-url>}"
base="${base%/}"
fail=0

ok()   { echo "ok   $1"; }
bad()  { echo "FAIL $1"; fail=1; }
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

curl -fsS "$base/" | grep -q '<div id="root"' && ok "frontend served" || bad "frontend served"
curl -fsS "$base/directory" | grep -q '<div id="root"' && ok "SPA route falls back to index.html" || bad "SPA route falls back to index.html"
curl -fsS "$base/api/health/" | grep -q '"ok"' && ok "API health (database reachable)" || bad "API health (database reachable)"
[ "$(code "$base/api/tasks/")" = 401 ] && ok "API rejects anonymous requests" || bad "API rejects anonymous requests"
[ "$(code "$base/static/admin/css/base.css")" = 200 ] && ok "admin static files served" || bad "admin static files served"

if [ -n "${LOGIN_EMAIL:-}" ]; then
  body=$(printf '{"email":"%s","password":"%s"}' "$LOGIN_EMAIL" "${LOGIN_PASSWORD:-}")
  curl -fsS -X POST -H 'Content-Type: application/json' -d "$body" "$base/api/user/login/" | grep -q access \
    && ok "login as $LOGIN_EMAIL" || bad "login as $LOGIN_EMAIL"
fi
exit $fail
