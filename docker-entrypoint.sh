#!/bin/sh
set -e

echo "Executing database migrations for the CLAR directory layer..."
python manage.py migrate --noinput

echo "Spawning Gunicorn web server on port 8009..."
exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8009 \
    --workers 3 \
    --timeout 60 \
    --access-logfile -
