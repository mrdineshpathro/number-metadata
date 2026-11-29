#!/usr/bin/env bash
# Print SHA-256 hashes of wheels in ./wheelhouse.
#
# A matching hash only confirms a file is unchanged from a hash YOU recorded.
# It does not prove authenticity unless those expected hashes came from a
# trusted source. This script never contacts the network.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="${1:-$ROOT/wheelhouse}"
if [ ! -d "$DIR" ]; then
  echo "No wheelhouse directory at $DIR" >&2
  echo "Create one on a trusted machine, record hashes, then copy it offline." >&2
  exit 1
fi
if command -v sha256sum >/dev/null 2>&1; then
  find "$DIR" -maxdepth 1 -type f -name '*.whl' -print0 | sort -z | xargs -0 sha256sum
elif command -v shasum >/dev/null 2>&1; then
  find "$DIR" -maxdepth 1 -type f -name '*.whl' | sort | while read -r f; do
    shasum -a 256 "$f"
  done
else
  echo "Need sha256sum or shasum" >&2
  exit 1
fi
