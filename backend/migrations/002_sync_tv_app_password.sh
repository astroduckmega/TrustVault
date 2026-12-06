#!/bin/sh
set -e

if [ -n "${TV_APP_PASSWORD:-}" ]; then
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    ALTER ROLE tv_app WITH PASSWORD '${TV_APP_PASSWORD}';
EOSQL
fi
