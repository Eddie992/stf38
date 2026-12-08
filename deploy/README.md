# Deploying STF38 (push to deploy)

You push to `directory-branches` in either repo. GitHub runs the tests, and if they
pass it tells the VPS to deploy. The VPS pulls both repos, rebuilds the containers,
and checks the site works. You never SSH in to release.

## The big picture

```
                         ┌──────────────────────── VPS (Contabo) ──────────────────────────┐
 browser ──https──► :443 │ edge-nginx (~/edge, shared by ALL projects, owns 80/443 + TLS)   │
                         │   │ stf38.example.com  ──► stf38-web:80                           │
                         │   │ other.example.com  ──► other-web:80   (future project)        │
                         │   ▼ "edge" Docker network        edge-certbot: renews certificates │
                         │ stf38 stack (~/apps/stf38)                                         │
                         │   web (Nginx: React build, /api → api)                             │
                         │   api (Django + gunicorn)  ──►  db (Postgres, volume pgdata)       │
                         └────────────────────────────────────────────────────────────────────┘
```

- **edge-nginx** is the only thing on ports 80/443. It terminates HTTPS for every
  domain and forwards each domain to the right project. It knows nothing about STF38
  except one file, `~/edge/nginx/sites/stf38.conf`.
- **edge-certbot** renews Let's Encrypt certificates (checks every 12h, renews 30
  days before expiry). edge-nginx reloads every 6h to pick them up; a reload drops no
  connections.
- **Each project is its own Compose stack** with its own database, joined to the
  shared `edge` network under a unique name (`stf38-web`). Projects can't see each
  other's databases, and redeploying one never restarts another.

### Nginx details that keep projects independent

- **Upstreams are looked up per request** (`resolver 127.0.0.11` + `set $upstream`).
  Plain `proxy_pass http://stf38-web` would make nginx refuse to start or reload
  whenever any project is down, and keep using a container's old IP after a redeploy.
  Tested: with stf38 stopped the edge still reloads and only stf38 returns 504;
  a recreated container with a new IP is picked up with no edge restart.
- **Every route change is checked with `nginx -t` before reload.** If it fails, the
  previous route file is restored, so a mistake can't take the other sites down.
- **`X-Forwarded-For` is replaced at the edge**, not appended, so clients can't fake
  their IP to dodge the per-IP login limit. Django counts two proxies
  (`DJANGO_NUM_PROXIES=2`: edge nginx, web nginx).

## What happens on a push

```
git push ─► GitHub Actions (.github/workflows/deploy.yml)
              1. test job: backend `manage.py test` / frontend `npm test` + `npm run build`
              2. deploy job (only if tests pass): ssh -i CI_KEY eddie@VPS
                     │
                     ▼  the server's authorized_keys says this key may ONLY run:
            ~/apps/stf38/src/stf38/deploy/server-deploy.sh
              a. lock (two repos pushing at once deploy one after the other)
              b. git pull --ff-only both repos
              c. docker compose up -d --build   (migrations run as the api starts)
              d. first deploy only: certbot gets the certificate for DOMAIN
              e. write the edge route, nginx -t, reload (or restore the old route)
              f. smoke test (frontend, API health, auth, static files)
              g. log every step to ~/apps/stf38/deploy.log
```

The server script's output streams into the GitHub Actions log, so a failed deploy
shows up red in the Actions tab with the reason.

## The three kinds of keys (and why each exists)

| Key | Lives | Can do | Why |
|---|---|---|---|
| Your SSH key | your Mac | everything as `eddie` | you, by hand |
| **Deploy keys** `~/.ssh/gh_stf38`, `gh_stf-38-frontend` | server | **read** one repo each | the server pulls code; GitHub needs one key per repo |
| **CI key** | GitHub secret `DEPLOY_SSH_KEY` only | **run `server-deploy.sh`, nothing else** | GitHub Actions starts deploys |

The CI key line in `~/.ssh/authorized_keys` starts with
`restrict,command="…/server-deploy.sh"`: whatever command GitHub asks for, SSH runs
only the deploy script, with no shell, port forwarding or file copy. The server's host
key is pinned in `DEPLOY_KNOWN_HOSTS`, so Actions refuses to talk to an impostor.

## One-time setup

1. **Docker on the server** (needs your sudo password, so it's yours):
   ```bash
   ssh -t contabo 'sudo bash ~/apps/stf38/src/stf38/deploy/vps-setup.sh'
   ```
2. **DNS at Hostinger**: hPanel → Domains → your domain → DNS / Nameservers → add
   an **A record**: name `stf38` (or `@` for the bare domain), points to
   `77.216.171.171`, TTL 300. Check it with `dig +short stf38.example.com`.
   The certificate request fails until this resolves.
3. **Everything else**, from the Mac:
   ```bash
   LETSENCRYPT_AGREE_TOS=yes ./setup-cd.sh contabo stf38.example.com you@example.com
   ```
   `LETSENCRYPT_AGREE_TOS=yes` records that you accept the
   [Let's Encrypt Subscriber Agreement](https://letsencrypt.org/repository/); the email
   gets certificate expiry warnings. The script creates the deploy keys and the CI key,
   sets the GitHub secrets, clones the repos, writes `~/apps/stf38/.env` with random
   secrets, starts the edge and runs the first deploy. Re-running it is safe: finished
   steps are skipped and **secrets are never regenerated** (Postgres keeps the password
   it was created with, so a new `.env` would lock the app out of its own database).
4. **Accounts**:
   ```bash
   ssh contabo
   cd ~/apps/stf38/src/stf38/deploy && export ENV_FILE=~/apps/stf38/.env
   docker compose --env-file $ENV_FILE exec api python manage.py createsuperuser
   docker compose --env-file $ENV_FILE exec api python manage.py seed_demo   # demo data
   ```
   The demo logins use password `123456`; delete them in `/admin` after the demo.

## Day to day

| I want to | Do |
|---|---|
| Release | `git push` (to `directory-branches`) |
| Re-deploy without a code change | GitHub → Actions → "Test and deploy" → Run workflow |
| See what happened | Actions tab, or `ssh contabo tail -50 ~/apps/stf38/deploy.log` |
| App logs | `docker compose --env-file $ENV_FILE logs -f api` (from `~/apps/stf38/src/stf38/deploy`) |
| Edge logs | `docker logs -f edge-nginx` |
| Check certificates | `docker exec edge-certbot certbot certificates` |
| Deploy by hand | `ssh contabo ~/apps/stf38/src/stf38/deploy/server-deploy.sh` |
| Roll back | `git revert` the bad commit and push (the server only fast-forwards) |
| Back up the DB | `backup-db.sh` (cron line in its header; keeps 14 days) |

Never run `docker compose down -v` on the server: `-v` deletes the volumes
(database, or certificates for the edge).

## Adding another project to the same server

1. Its own folder `~/apps/<name>/` and Compose stack with `name: <name>`, no public
   ports, its web container on the external `edge` network with a unique alias
   (`<name>-web`).
2. A certificate (DNS must point at the server first):
   ```bash
   cd ~/edge && docker compose run --rm --entrypoint certbot certbot certonly \
     --webroot -w /var/www/certbot -d other.example.com \
     --email you@example.com --agree-tos --no-eff-email --non-interactive
   ```
3. A route file `~/edge/nginx/sites/<name>.conf` (copy `edge-site.conf`, change the
   domain and `set $upstream http://<name>-web:80;`), then
   `docker exec edge-nginx nginx -t && docker exec edge-nginx nginx -s reload`.
4. For push-to-deploy, copy this pattern: its own deploy keys, its own CI key with a
   forced command pointing at its own deploy script (which can do steps 2 and 3).

## Files

| File | Runs on | Purpose |
|---|---|---|
| `docker-compose.yml` | server | STF38 stack (db, api, web) |
| `edge/` | server (`~/edge`) | Shared nginx + certbot for all projects |
| `edge-site.conf` | server | STF38's route; `__DOMAIN__` filled from `.env` |
| `server-deploy.sh` | server | Pull, build, certificate, route, smoke test, log |
| `setup-cd.sh` | Mac | One-time keys, secrets, clone, first deploy |
| `init-env.sh` | server | Fresh `.env` with random secrets |
| `vps-setup.sh` | server (root) | Docker + firewall |
| `smoke-test.sh` | anywhere | End-to-end check of a running stack |
| `backup-db.sh` | server | Daily Postgres dump |

The web container's own Nginx config is in the frontend repo: `nginx/default.conf.template`.
