#!/usr/bin/env bash
# Belum diuji pada Linux/Jetson di lingkungan pengembangan ini.
# Verifikasi dulu di target sebelum dipakai produksi.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REQ_FILE="$SCRIPT_DIR/requirements.txt"

MODE="check"
WHATIF=0

usage() {
    cat <<'EOF'
Installer dependensi VDLINK-stream (Linux/Jetson, belum diuji)

Pemakaian:
  installer.sh              Cek status dependensi (tanpa mengubah apa pun)
  installer.sh --install    Pasang FFmpeg, v4l-utils, dan paket pip dari requirements.txt
  installer.sh --what-if    Cetak rencana tanpa menjalankan
  installer.sh --help       Tampilkan bantuan ini

Daftar paket dan range dibaca dari requirements.txt di folder ini.
Python tidak dipasang otomatis; hanya dilaporkan.
EOF
}

for arg in "$@"; do
    case "$arg" in
        --check) MODE="check" ;;
        --install) MODE="install" ;;
        --what-if) WHATIF=1 ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Opsi tidak dikenal: $arg" >&2; usage; exit 2 ;;
    esac
done

if [ ! -f "$REQ_FILE" ]; then
    echo "requirements.txt tidak ditemukan di $SCRIPT_DIR" >&2
    exit 2
fi

have() { command -v "$1" >/dev/null 2>&1; }

PY=""
if have python3; then PY="python3"; fi

PY_VER=""
if [ -n "$PY" ]; then
    PY_VER="$($PY -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2>/dev/null || true)"
fi

pipver() {
    [ -n "$PY" ] || { echo ""; return 0; }
    "$PY" -m pip show "$1" 2>/dev/null | awk -F': ' '/^Version:/{print $2; exit}' || true
}

# ver_ge A B: benar bila A >= B (pakai sort -V).
ver_ge() {
    [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | tail -n 1)" = "$1" ]
}

ver_in_range() {
    [ -n "$1" ] || return 1
    if [ -n "$2" ] && ! ver_ge "$1" "$2"; then return 1; fi
    if [ -n "$3" ] && ver_ge "$1" "$3"; then return 1; fi
    return 0
}

# spec_ok VERSION SPEC (SPEC berisi klausa dipisah koma, mis. >=19.0.2,<20)
spec_ok() {
    local ver="$1" spec="$2" clause op target
    [ -n "$ver" ] || return 1
    IFS=',' read -r -a clauses <<< "$spec"
    for clause in "${clauses[@]}"; do
        clause="${clause//[[:space:]]/}"
        [ -n "$clause" ] || continue
        if [[ "$clause" =~ ^(==|>=|<=|>|<)([0-9]+(\.[0-9]+)*)$ ]]; then
            op="${BASH_REMATCH[1]}"
            target="${BASH_REMATCH[2]}"
            case "$op" in
                '==') [ "$ver" = "$target" ] || return 1 ;;
                '>=') ver_ge "$ver" "$target" || return 1 ;;
                '<=') ver_ge "$target" "$ver" || return 1 ;;
                '>')  ver_ge "$ver" "$target" && [ "$ver" != "$target" ] || return 1 ;;
                '<')  ! ver_ge "$ver" "$target" || return 1 ;;
            esac
        else
            return 1
        fi
    done
    return 0
}

REQ_NAMES=()
REQ_SPECS=()
while IFS= read -r raw || [ -n "$raw" ]; do
    line="${raw%%$'\r'}"
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    [ -n "$line" ] || continue
    [[ "$line" == \#* ]] && continue
    if [[ "$line" =~ ^([A-Za-z0-9_.-]+)[[:space:]]*(.*)$ ]]; then
        REQ_NAMES+=("${BASH_REMATCH[1]}")
        REQ_SPECS+=("${BASH_REMATCH[2]}")
    else
        echo "Baris requirements tidak dikenal: $raw" >&2
        exit 2
    fi
done < "$REQ_FILE"

if [ "${#REQ_NAMES[@]}" -eq 0 ]; then
    echo "requirements.txt tidak berisi paket." >&2
    exit 2
fi

FFMPEG=""
FFPLAY=""
V4L2=""
have ffmpeg && FFMPEG="$(command -v ffmpeg)"
have ffplay && FFPLAY="$(command -v ffplay)"
have v4l2-ctl && V4L2="$(command -v v4l2-ctl)"

REQ_HAVE=()
NEED_PIP=0
for i in "${!REQ_NAMES[@]}"; do
    v="$(pipver "${REQ_NAMES[$i]}")"
    REQ_HAVE+=("$v")
    if [ -z "$v" ] || ! spec_ok "$v" "${REQ_SPECS[$i]}"; then
        NEED_PIP=1
    fi
done

NEED_APT=0
if [ -z "$FFMPEG" ] || [ -z "$FFPLAY" ] || [ -z "$V4L2" ]; then NEED_APT=1; fi

if [ "$WHATIF" -eq 1 ]; then
    echo "RENCANA PEMASANGAN (tidak ada perubahan)"
    if [ "$NEED_APT" -eq 1 ]; then
        echo "  sudo apt-get update"
        echo "  sudo apt-get install -y ffmpeg v4l-utils"
    else
        echo "  Paket sistem: sudah terpasang, tidak ada aksi."
    fi
    if [ "$NEED_PIP" -eq 1 ]; then
        echo "  $PY -m pip install --user --upgrade -r \"$REQ_FILE\""
    else
        echo "  Paket pip: sudah sesuai requirements.txt, tidak ada aksi."
    fi
    echo "  Python: tidak dipasang otomatis."
    exit 0
fi

if [ "$MODE" = "install" ]; then
    if [ "$NEED_APT" -eq 1 ]; then
        echo "Memasang paket sistem (ffmpeg, v4l-utils) ..."
        sudo apt-get update
        sudo apt-get install -y ffmpeg v4l-utils
        have ffmpeg && FFMPEG="$(command -v ffmpeg)"
        have ffplay && FFPLAY="$(command -v ffplay)"
        have v4l2-ctl && V4L2="$(command -v v4l2-ctl)"
    fi
    if [ "$NEED_PIP" -eq 1 ]; then
        if [ -n "$PY" ]; then
            echo "Memasang paket pip dari $REQ_FILE ..."
            if ! "$PY" -m pip install --user --upgrade -r "$REQ_FILE"; then
                echo "Pemasangan pip gagal. Coba tanpa --user atau periksa izin." >&2
            fi
            for i in "${!REQ_NAMES[@]}"; do
                REQ_HAVE[$i]="$(pipver "${REQ_NAMES[$i]}")"
            done
        else
            echo "Python tidak ditemukan; pemasangan paket pip dilewati." >&2
        fi
    fi
fi

row() { printf '  %-16s %-8s %s\n' "$1" "$2" "$3"; }

echo ""
echo "Cek dependensi VDLINK-stream"
echo ""
echo "Wajib:"

FAILED=0

if [ -z "$PY_VER" ]; then
    row "Python" "MISSING" "python3 tidak ditemukan (butuh 3.10+)"
    FAILED=1
elif ver_ge "$PY_VER" "3.10.0"; then
    row "Python" "OK" "$PY_VER"
else
    row "Python" "BEDA" "versi $PY_VER (butuh 3.10+)"
    FAILED=1
fi

if [ -n "$FFMPEG" ]; then row "ffmpeg" "OK" "$FFMPEG"; else row "ffmpeg" "MISSING" "pasang dengan --install atau apt"; FAILED=1; fi
if [ -n "$FFPLAY" ]; then row "ffplay" "OK" "$FFPLAY"; else row "ffplay" "MISSING" "ikut paket ffmpeg"; FAILED=1; fi

for i in "${!REQ_NAMES[@]}"; do
    name="${REQ_NAMES[$i]}"
    spec="${REQ_SPECS[$i]}"
    have_v="${REQ_HAVE[$i]}"
    [ -n "$spec" ] || spec="versi apa pun"
    if [ -z "$have_v" ]; then
        row "$name" "MISSING" "belum terpasang (butuh $spec)"
        FAILED=1
    elif spec_ok "$have_v" "${REQ_SPECS[$i]}"; then
        row "$name" "OK" "$have_v"
    else
        row "$name" "BEDA" "versi $have_v (butuh $spec)"
        FAILED=1
    fi
done

echo ""
echo "Info lain:"
[ -n "$V4L2" ] && row "v4l2-ctl" "INFO" "$V4L2" || row "v4l2-ctl" "INFO" "tidak ada (dipakai tx.sh --list)"

echo ""
if [ -n "$PY_VER" ] && ver_ge "$PY_VER" "3.10.0"; then
    echo "Verifikasi impor:"
    "$PY" -c "import av, numpy, cv2; print('  av', av.__version__); print('  numpy', numpy.__version__); print('  cv2', cv2.__version__)" || FAILED=1
fi

echo ""
if [ "$FAILED" -ne 0 ]; then
    echo "Status: ADA YANG BELUM SIAP."
    echo "Jalankan: ./installer.sh --install"
    exit 1
fi

echo "Status: SEMUA SIAP."
exit 0
