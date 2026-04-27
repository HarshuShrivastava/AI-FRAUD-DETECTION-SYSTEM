#!/bin/sh
set -eu

APP_DIR="/app"
RUNTIME_DIR="${APP_DIR}/.runtime"
SEED_DB="${APP_DIR}/db.sqlite3"
SEED_MODEL_DIR="${APP_DIR}/model_store"

SQLITE_PATH="${SQLITE_PATH:-${RUNTIME_DIR}/db.sqlite3}"
FRAUD_MODEL_STORE="${FRAUD_MODEL_STORE:-${RUNTIME_DIR}/model_store}"
MEDIA_ROOT="${MEDIA_ROOT:-${APP_DIR}/media}"

mkdir -p "$(dirname "$SQLITE_PATH")" "$FRAUD_MODEL_STORE" "$MEDIA_ROOT"

if [ ! -f "$SQLITE_PATH" ] && [ -f "$SEED_DB" ]; then
  cp "$SEED_DB" "$SQLITE_PATH"
fi

if [ -d "$SEED_MODEL_DIR" ] && [ -z "$(ls -A "$FRAUD_MODEL_STORE" 2>/dev/null || true)" ]; then
  cp -R "$SEED_MODEL_DIR"/. "$FRAUD_MODEL_STORE"/
fi

python manage.py migrate --noinput

if [ "${DJANGO_COLLECTSTATIC:-0}" = "1" ]; then
  python manage.py collectstatic --noinput
fi

if [ -n "${DJANGO_SUPERUSER_USERNAME:-}" ] && [ -n "${DJANGO_SUPERUSER_PASSWORD:-}" ]; then
  python manage.py shell -c "
from django.contrib.auth import get_user_model
User = get_user_model()
username = '${DJANGO_SUPERUSER_USERNAME}'
defaults = {
    'email': '${DJANGO_SUPERUSER_EMAIL:-admin@example.com}',
    'role': 'admin',
    'is_staff': True,
    'is_superuser': True,
}
user, created = User.objects.get_or_create(username=username, defaults=defaults)
if created:
    user.set_password('${DJANGO_SUPERUSER_PASSWORD}')
    user.is_staff = True
    user.is_superuser = True
    user.role = 'admin'
    user.save()
"
fi

exec "$@"
