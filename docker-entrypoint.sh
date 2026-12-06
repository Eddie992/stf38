#!/bin/sh
# Apply migrations on every start (safe: Django skips ones already applied), then run the server.
set -e
python manage.py migrate --noinput
exec "$@"
