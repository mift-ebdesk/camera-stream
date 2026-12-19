#!/usr/bin/env bash
# Belum diuji di Linux.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
exec python3 "$SCRIPT_DIR/../tx.py" "$@"
