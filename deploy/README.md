# Deploying STF38 on a VPS (Contabo)

One Docker Compose stack, three containers:

| Service | Image | Role |
|---|---|---|
| `db` | `postgres:16-alpine` | Database, data in the `pgdata` volume |
| `api` | `stf38-api` (this repo's `Dockerfile`) | Django + gunicorn; runs migrations on start |
| `web` | `stf38-web` (`stf-38-frontend/Dockerfile`) | Caddy: serves the React build, proxies `/api`, `/admin`, `/static` to `api`, gets HTTPS certificates |

Frontend and API share one origin, so there is no CORS setup and the frontend
is built with `VITE_API_BASE_URL=/api/`.

```
browser ──► :80/:443 Caddy (web) ──/api,/admin,/static──► gunicorn (api) ──► postgres (db)
                      └── everything else ──► React build (index.html fallback)
```

## Quick path: deploy from the Mac over SSH (no GitHub access on the server)

`deploy.sh` streams the **committed** code of both repos to the server, builds there and runs the smoke test.

```bash
# once
scp deploy/vps-setup.sh contabo:~ && ssh -t contabo 'sudo bash ~/vps-setup.sh'   # Docker + firewall
./deploy.sh contabo --init 77.216.171.171      # or a domain; writes ~/stf38/.env on the server
# every deploy
./deploy.sh contabo
```

Server layout: `~/stf38/.env` (secrets), `~/stf38/releases/<time>-<sha>/`, `~/stf38/current` -> running release.
Run compose commands on the server from `~/stf38/current/stf38/deploy` with
`ENV_FILE=~/stf38/.env docker compose --env-file ~/stf38/.env <command>`.
Rollback: `cd` into an older release's `stf38/deploy` and run `up -d --build` the same way.

The sections below are the manual path (clone on the server).

## 1. Prepare the server (once, as root)

Ubuntu 22.04 or 24.04. Copy `vps-setup.sh` to the server and run:

```bash
sudo bash vps-setup.sh     # Docker Engine + compose, firewall: 22, 80, 443
```

If you use a domain, point its DNS **A record** at the VPS IP before step 3,
otherwise Caddy can't get a certificate.

## 2. Get the code

The compose file expects the two repos side by side:

```bash
mkdir -p ~/stf38 && cd ~/stf38
git clone -b directory-branches git@github.com:Eddie992/stf38.git
git clone -b directory-branches git@github.com:Eddie992/stf-38-frontend.git
cd stf38/deploy
```

(Private repos: add the VPS's SSH key as a read-only deploy key on each GitHub repo.)

## 3. Configure

```bash
./init-env.sh stf38.example.com    # with a domain: HTTPS
# or
./init-env.sh 203.0.113.10         # IP only: HTTP
```

This writes `deploy/.env` (mode 600) with a random Django secret and database
password. Review it; `DJANGO_THROTTLE_ANON` limits logins per client IP.

## 4. Start

Build on the server (recommended: the VPS downloads base images much faster than a home connection):

```bash
docker compose up -d --build
```

Or build on the Mac and copy the images (about 300 MB to upload):

```bash
# on the Mac
./build-images.sh                                  # linux/amd64 -> dist/stf38-images.tar.gz
scp dist/stf38-images.tar.gz user@VPS:~/
# on the VPS
gunzip -c ~/stf38-images.tar.gz | docker load
docker compose up -d --no-build
```

Then check it:

```bash
./smoke-test.sh https://stf38.example.com          # or http://<IP>
docker compose ps                                  # all three "healthy"/"running"
```

## 5. Accounts and data

```bash
docker compose exec api python manage.py createsuperuser        # real admin
docker compose exec api python manage.py seed_demo              # optional demo data
```

`seed_demo` creates the demo logins (`employee@demo.com`, `supervisor@demo.com`,
password `123456`). That password is public knowledge, so on a server reachable
from the internet delete those users in `/admin` once the demo is over
(`seed_demo --reset` deletes them but then creates them again).

The 32 NBM service centres load automatically through migrations. Branch
extensions are data: upload each service centre's file again from the
Directory page.

## Updating

```bash
cd ~/stf38/stf38 && git pull && cd ../stf-38-frontend && git pull && cd ../stf38/deploy
docker compose up -d --build        # migrations run automatically
./smoke-test.sh https://stf38.example.com
```

## Backups

```bash
./backup-db.sh                       # -> deploy/backups/stf38-<time>.sql.gz, keeps 14 days
crontab -e                           # 0 2 * * * /home/<user>/stf38/stf38/deploy/backup-db.sh
```

Restore: see the header of `backup-db.sh`. Copy backups off the server too.

## Operations

| Task | Command |
|---|---|
| Logs | `docker compose logs -f api` (or `web`, `db`) |
| Restart one service | `docker compose restart api` |
| Django shell | `docker compose exec api python manage.py shell` |
| Stop everything | `docker compose down` (volumes, data and certificates stay) |

Never run `docker compose down -v` on the server: `-v` deletes the database and certificates.

## Files

| File | Purpose |
|---|---|
| `docker-compose.yml` | The stack |
| `.env.example` | Settings template; `init-env.sh` fills it |
| `vps-setup.sh` | Fresh server: Docker + firewall |
| `deploy.sh` | Deploy from the Mac over SSH, with releases and smoke test |
| `build-images.sh` | amd64 images built on the Mac, saved to `dist/` |
| `smoke-test.sh` | End-to-end check of a running stack |
| `backup-db.sh` | Daily Postgres dump with pruning |
