web: python manage.py migrate --noinput && python manage.py collectstatic --noinput && gunicorn stf38.wsgi:application --bind 0.0.0.0:$PORT
