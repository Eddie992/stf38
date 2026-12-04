# stf38
A time series application that helps companies track clock in and clock out times for their employees

## Run locally (no Railway / Vercel)

From the parent folder (`stf-38/`), which holds both this repo and `stf-38-frontend`:

```bash
./run-local.sh                              # API :8000, UI :5173, SQLite, demo data seeded on first run
BE_PORT=8038 FE_PORT=5138 ./run-local.sh    # if those ports are taken
./run-local.sh --reseed                     # regenerate demo data
```

Demo accounts (password `Demo1234!`): `admin@`, `sup.eng@`, `sup.ops@`, `emp1@`..`emp4@`, `pending@` (all `@demo.stf38.local`).
Seed command: `python manage.py seed_demo [--reset]`. It only touches `@demo.stf38.local` accounts.
