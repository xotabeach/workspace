#!/usr/bin/env bash
# Restore an encrypted backup into a disposable local PostgreSQL container.
set -euo pipefail
umask 077
if [ "$#" -ne 3 ]; then
  printf 'Usage: %s ARCHIVE.cms RECIPIENT_CERT.pem PRIVATE_KEY.pem\n' "$0" >&2
  exit 2
fi

archive=$1
cert=$2
key=$3
image=crimeatrip/postgis-pgvector:16-bookworm
docker image inspect "$image" >/dev/null
work=$(mktemp -d)
container=
cleanup() {
  if [ -n "$container" ]; then
    docker rm -fv "$container" >/dev/null || true
  fi
  rm -f -- "$work/database.dump" "$work/restore.log"
  rmdir -- "$work"
}
trap cleanup EXIT

printf '%s\n' 'Enter the key passphrase locally to decrypt the archive.'
openssl cms -decrypt -binary -inform DER -in "$archive" \
  -recip "$cert" -inkey "$key" -out "$work/database.dump"
container=$(docker run --pull=never --detach --network none \
  --env POSTGRES_HOST_AUTH_METHOD=trust --env POSTGRES_DB=backup_restore "$image")
for attempt in {1..30}; do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -d backup_restore -q; then
    break
  fi
  sleep 1
done
docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -d backup_restore -q
if ! docker exec -i "$container" pg_restore -U postgres --exit-on-error \
  --no-owner --no-privileges -d backup_restore \
  < "$work/database.dump" > "$work/restore.log" 2>&1; then
  printf '%s\n' 'PostgreSQL rejected the archive. Restore verification failed.' >&2
  exit 1
fi
docker exec "$container" psql -X -U postgres -d backup_restore \
  -v ON_ERROR_STOP=1 -P pager=off \
  -c "select extname, extversion from pg_extension where extname in ('postgis', 'vector') order by extname;" \
  -c "select version_num from alembic_version;" \
  -c "select (select count(*) from routes) as routes, (select count(*) from route_stops) as stops;"
printf '%s\n' 'Database restore verified.'
