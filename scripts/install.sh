#!/usr/bin/env bash
# camera-stream installer (Linux/Jetson) — thin bootstrap, no venv.
#
# Solves the chicken-and-egg only: finds Python (>= 3.10), pip-installs the
# camstream package (tiny, pure Python), then delegates ALL other
# checks/fixes (ffmpeg, GStreamer, v4l-utils, permissions) to
# `camstream doctor --fix` — the single source of truth for dependencies.
#
# Usage:
#   install.sh             install camstream, then doctor --fix (applies apt fixes)
#   install.sh --what-if   doctor --plan (print the fix commands, run nothing)
#   install.sh --help      this help
#
# PEP 668 (Ubuntu 23+/Debian 12): if the system Python refuses `pip install
# --user`, the script stops and explains the pipx / --break-system-packages
# options — it never silently modifies the system Python.

set -uo pipefail

WHATIF=0
for arg in "$@"; do
    case "$arg" in
        --what-if) WHATIF=1 ;;
        -h|--help)
            cat <<'EOF'
camera-stream installer (Linux/Jetson)

Usage:
  install.sh             install camstream, then run `doctor --fix`
                         (applies system package fixes: ffmpeg, GStreamer, v4l-utils)
  install.sh --what-if   print the fix plan without changing anything

No virtual environment is created (by design). Python >= 3.10 required
(Jetson: JetPack 6 / Ubuntu 22.04 — JetPack 5 ships Python 3.8).
EOF
            exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

fail() { printf 'install: %s\n' "$*" >&2; exit 2; }

command -v python3 >/dev/null 2>&1 || fail "Python 3 not found. Ubuntu/Debian: sudo apt install python3 python3-pip. Jetson: JetPack 6 required (JetPack 5 ships Python 3.8)."
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || fail "python3 is too old ($(python3 -V 2>&1 | cut -d' ' -f2)) — v2 needs Python >= 3.10 (Jetson: JetPack 6 / Ubuntu 22.04)."
python3 -m pip --version >/dev/null 2>&1 || fail "pip is missing: sudo apt install python3-pip"

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"

echo "0/2  ensuring pip >= 21.3 and setuptools >= 64 (PEP 660) ..."
python3 -m pip install --user --upgrade pip setuptools wheel >/dev/null 2>&1 \
    || echo "  note: upgrade failed — the editable install below may fail with PEP 660"
if [ -n "${PIP_CONSTRAINT:-}" ]; then
    echo "  note: PIP_CONSTRAINT is set (${PIP_CONSTRAINT}) — if the build fails, run with PIP_CONSTRAINT= (empty)"
fi

if [ "$WHATIF" -eq 1 ]; then
    echo "PLAN (no changes):"
    echo "  1) python3 -m pip install --user -e \"$REPO_ROOT\""
    echo "  2) python3 -m camstream doctor --fix   (apt: ffmpeg, gstreamer, python3-gi, v4l-utils)"
    python3 -m camstream doctor --plan 2>/dev/null || \
        echo "  (install first to see the full fix plan)"
    exit 0
fi

echo "1/2  installing camstream (python3 -m pip install --user -e .) ..."
OUT="$(python3 -m pip install --user -e "$REPO_ROOT" 2>&1)" || {
    printf '%s\n' "$OUT" | tail -8 >&2
    if printf '%s' "$OUT" | grep -qi "externally-managed"; then
        fail "system Python refuses pip installs (PEP 668). Options:
  a) pipx install -e \"$REPO_ROOT\"        (recommended; puts 'camstream' on PATH)
  b) python3 -m pip install --user --break-system-packages -e \"$REPO_ROOT\"
  (this installer does not create a venv, by design)"
    fi
    exit 3
}
echo "     ok"

echo "2/2  doctor --fix (applies system package fixes; prompts before running) ..."
python3 -m camstream doctor --fix --yes
RC=$?

USER_BIN="$(python3 -m site --user-base 2>/dev/null)/bin"
[ -x "$USER_BIN/camstream" ] && \
    echo "tip: add '$USER_BIN' to PATH so 'camstream' can be called directly"
echo "done — verify with: python3 -m camstream doctor"
exit $RC
