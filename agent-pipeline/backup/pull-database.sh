#!/usr/bin/env bash
# Save a PostgreSQL archive or a media tarball encrypted to an operator certificate.
set -euo pipefail
umask 077
if [ "$#" -lt 2 ] || [ "$#" -gt 5 ] || [ "$#" -eq 4 ] || { [ "$#" -eq 5 ] && [ "$4" != --offsite ]; }; then
  printf 'Usage: %s RECIPIENT_CERT.pem BACKUP_DIRECTORY [database|media [--offsite SSH_ALIAS]]\n' "$0" >&2
  exit 2
fi
cert=$1
destination=$2
kind=${3:-database}
offsite=${5:-}
if [ "$#" -eq 5 ] && [[ ! "$offsite" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]]; then
  printf 'Invalid backup SSH alias\n' >&2
  exit 2
fi
case "$kind" in
  database)
    suffix=db.dump
    command='cd /opt/crimeatrip-test && docker compose exec -T postgres sh -ec '"'"'exec pg_dump --no-password --format=custom --username="$POSTGRES_USER" --dbname="${POSTGRES_DB:-$POSTGRES_USER}"'"'"''
    ;;
  media)
    suffix=media.tar.gz
    command='cd /opt/crimeatrip-test && docker compose exec -T backend tar -czf - -C /app/data/media .'
    ;;
  *)
    printf 'Unknown archive kind: %s\n' "$kind" >&2
    exit 2
    ;;
esac
openssl x509 -in "$cert" -noout -checkend 0 >/dev/null
mkdir -p -- "$destination"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
partial=$(mktemp "$destination/.crimeatrip-backup.XXXXXXXX")
trap 'rm -f -- "$partial"' EXIT
final="$destination/crimeatrip-$stamp.$suffix.cms"
# Do not allocate a TTY: pg_dump sends binary data through the SSH channel.
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes crimeatrip-prod \
  "$command" \
  | openssl cms -encrypt -binary -stream -aes-256-gcm -outform DER -out "$partial" "$cert"
test -s "$partial"
# Publish only after the transfer and encryption succeeded, never replace a previous copy.
ln -- "$partial" "$final"
printf 'Encrypted backup: %s\n' "$final"

if [ -n "$offsite" ]; then
  checksum=$(openssl dgst -sha256 -r < "$final")
  checksum=${checksum%% *}
  # Both arguments are generated locally from fixed archive kinds and a UTC timestamp.
  ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes "$offsite" \
    "set -eu
     umask 077
     dir=\"\$HOME/crimeatrip-backups\"
     install -d -m 700 \"\$dir\"
     partial=\$(mktemp \"\$dir/.incoming.XXXXXXXX\")
     trap 'rm -f -- \"\$partial\"' EXIT
     cat > \"\$partial\"
     actual=\$(sha256sum < \"\$partial\")
     test \"\${actual%% *}\" = '$checksum'
     ln -- \"\$partial\" \"\$dir/${final##*/}\"" < "$final"
  printf 'External backup verified: %s (%s)\n' "${final##*/}" "$checksum"
fi
