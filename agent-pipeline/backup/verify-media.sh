#!/usr/bin/env bash
# Decrypt a media archive locally and validate it without extracting files.
set -euo pipefail
umask 077
if [ "$#" -ne 3 ]; then
  printf 'Usage: %s ARCHIVE.cms RECIPIENT_CERT.pem PRIVATE_KEY.pem\n' "$0" >&2
  exit 2
fi
work=$(mktemp -d)
trap 'rm -f -- "$work/media.tar.gz"; rmdir -- "$work"' EXIT
openssl cms -decrypt -binary -inform DER -in "$1" \
  -recip "$2" -inkey "$3" -out "$work/media.tar.gz"
python3 - "$work/media.tar.gz" <<'PYTHON'
import hashlib
import sys
import tarfile
from pathlib import PurePosixPath

files = {}
entries = set()
with tarfile.open(sys.argv[1], "r:gz") as archive:
    for member in archive:
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or "\\" in member.name:
            raise SystemExit("Unsafe archive path")
        if not (member.isdir() or member.isfile()):
            raise SystemExit("Unsupported archive entry")
        name = path.as_posix()
        if name in entries:
            raise SystemExit("Duplicate archive entry")
        entries.add(name)
        if member.isfile():
            with archive.extractfile(member) as stream:
                files[name] = hashlib.file_digest(stream, "sha256").hexdigest()
if not files:
    raise SystemExit("Empty media archive")
for name in entries:
    if any(parent.as_posix() in files for parent in PurePosixPath(name).parents):
        raise SystemExit("Conflicting archive paths")
digest = hashlib.sha256()
for name, checksum in sorted(files.items()):
    digest.update(name.encode("utf-8") + b"\0" + checksum.encode("ascii") + b"\n")
print(f"Media archive verified: {len(files)} files")
print(f"Media inventory SHA-256: {digest.hexdigest()}")
PYTHON
