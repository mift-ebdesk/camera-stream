#!/usr/bin/env bash
# Belum diuji pada Linux/Jetson di lingkungan pengembangan ini.
# Verifikasi dulu di target sebelum dipakai produksi.
set -euo pipefail

# Pin paket Python. Di Python < 3.11, PyAV dibatasi <= 17.0.0 sesuai README.
AV_PIN="19.0.2"
NUMPY_PIN="2.4.6"
CV_PIN="5.0.0.93"

MODE="check"
WHATIF=0

usage() {
    cat <<'EOF'
Installer dependensi VDLINK-stream (Linux/Jetson, belum diuji)

Pemakaian:
  installer.sh              Cek status dependensi (tanpa mengubah apa pun)
  installer.sh --install    Pasang FFmpeg, v4l-utils, dan paket pip yang kurang
  installer.sh --what-if    Cetak rencana tanpa menjalankan
  installer.sh --help       Tampilkan bantuan ini

Cek memakai range kompatibel; install memakai versi exact proyek.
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

have() { command -v "$1" >/dev/null 2>&1; }

PY=""
if have python3; then PY="python3"; fi

PY_VER=""
PY_MINOR=""
if [ -n "$PY" ]; then
    PY_VER="$($PY -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2>/dev/null || true)"
    PY_MINOR="$($PY -c 'import sys; print(sys.version_info[1])' 2>/dev/null || true)"
fi

if [ -n "$PY_MINOR" ] && [ "$PY_MINOR" -lt 11 ]; then
    AV_SPEC="av<=17.0.0"
    AV_RANGE_TEXT="<=17.0.0"
    AV_NOTE="Python < 3.11: memakai av<=17.0.0, bukan $AV_PIN"
else
    AV_SPEC="av==$AV_PIN"
    AV_RANGE_TEXT=">=${AV_PIN}, <20"
    AV_NOTE=""
fi
NUMPY_RANGE_TEXT=">=2.0"
CV_RANGE_TEXT=">=4.9"

pipver() {
    [ -n "$PY" ] || { echo ""; return 0; }
    "$PY" -m pip show "$1" 2>/dev/null | awk -F': ' '/^Version:/{print $2; exit}' || true
}

# ver_ge A B: benar bila A >= B (pakai sort -V).
ver_ge() {
    [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | tail -n 1)" = "$1" ]
}

# ver_in_range VER MIN MAX_EXCL (MIN/MAX_EXCL kosong = tanpa batas).
ver_in_range() {
    [ -n "$1" ] || return 1
    if [ -n "$2" ] && ! ver_ge "$1" "$2"; then return 1; fi
    if [ -n "$3" ] && ver_ge "$1" "$3"; then return 1; fi
    return 0
}

FFMPEG=""
FFPLAY=""
V4L2=""
have ffmpeg && FFMPEG="$(command -v ffmpeg)"
have ffplay && FFPLAY="$(command -v ffplay)"
have v4l2-ctl && V4L2="$(command -v v4l2-ctl)"

AV_HAVE="$(pipver av)"
NP_HAVE="$(pipver numpy)"
CV_HAVE="$(pipver opencv-python)"

# PyAV valid bila masuk range: <=17.0.0 di Python < 3.11, atau >=19.0.2,<20.
av_ok() {
    [ -n "$AV_HAVE" ] || return 1
    if [ -n "$PY_MINOR" ] && [ "$PY_MINOR" -lt 11 ]; then
        ver_ge "17.0.0" "$AV_HAVE"
    else
        ver_in_range "$AV_HAVE" "19.0.2" "20"
    fi
}

numpy_ok() { ver_in_range "$NP_HAVE" "2.0" ""; }
cv_ok() { ver_in_range "$CV_HAVE" "4.9" ""; }

NEED_APT=0
if [ -z "$FFMPEG" ] || [ -z "$FFPLAY" ] || [ -z "$V4L2" ]; then NEED_APT=1; fi

PIP_TARGETS=()
av_ok || PIP_TARGETS+=("$AV_SPEC")
numpy_ok || PIP_TARGETS+=("numpy==$NUMPY_PIN")
cv_ok || PIP_TARGETS+=("opencv-python==$CV_PIN")

if [ "$WHATIF" -eq 1 ]; then
    echo "RENCANA PEMASANGAN (tidak ada perubahan)"
    if [ "$NEED_APT" -eq 1 ]; then
        echo "  sudo apt-get update"
        echo "  sudo apt-get install -y ffmpeg v4l-utils"
    else
        echo "  Paket sistem: sudah terpasang, tidak ada aksi."
    fi
    if [ "${#PIP_TARGETS[@]}" -gt 0 ]; then
        echo "  $PY -m pip install --user ${PIP_TARGETS[*]}"
        [ -n "$AV_NOTE" ] && echo "  Catatan: $AV_NOTE"
    else
        echo "  Paket pip: sudah dalam range, tidak ada aksi."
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
    if [ "${#PIP_TARGETS[@]}" -gt 0 ]; then
        if [ -n "$PY" ]; then
            echo "Memasang paket pip: ${PIP_TARGETS[*]}"
            if ! "$PY" -m pip install --user "${PIP_TARGETS[@]}"; then
                echo "Pemasangan pip gagal. Coba tanpa --user atau periksa izin." >&2
            fi
            AV_HAVE="$(pipver av)"
            NP_HAVE="$(pipver numpy)"
            CV_HAVE="$(pipver opencv-python)"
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
elif [ -n "$PY_MINOR" ] && [ "$PY_MINOR" -ge 10 ]; then
    row "Python" "OK" "$PY_VER"
else
    row "Python" "BEDA" "versi $PY_VER (butuh 3.10+)"
    FAILED=1
fi

if [ -n "$FFMPEG" ]; then row "ffmpeg" "OK" "$FFMPEG"; else row "ffmpeg" "MISSING" "pasang dengan --install atau apt"; FAILED=1; fi
if [ -n "$FFPLAY" ]; then row "ffplay" "OK" "$FFPLAY"; else row "ffplay" "MISSING" "ikut paket ffmpeg"; FAILED=1; fi

if av_ok; then row "av" "OK" "$AV_HAVE"; elif [ -z "$AV_HAVE" ]; then row "av" "MISSING" "belum terpasang (butuh $AV_RANGE_TEXT)"; FAILED=1; else row "av" "BEDA" "versi $AV_HAVE (butuh $AV_RANGE_TEXT)"; FAILED=1; fi
if numpy_ok; then row "numpy" "OK" "$NP_HAVE"; elif [ -z "$NP_HAVE" ]; then row "numpy" "MISSING" "belum terpasang (butuh $NUMPY_RANGE_TEXT)"; FAILED=1; else row "numpy" "BEDA" "versi $NP_HAVE (butuh $NUMPY_RANGE_TEXT)"; FAILED=1; fi
if cv_ok; then row "opencv-python" "OK" "$CV_HAVE"; elif [ -z "$CV_HAVE" ]; then row "opencv-python" "MISSING" "belum terpasang (butuh $CV_RANGE_TEXT)"; FAILED=1; else row "opencv-python" "BEDA" "versi $CV_HAVE (butuh $CV_RANGE_TEXT)"; FAILED=1; fi

echo ""
echo "Info lain:"
[ -n "$V4L2" ] && row "v4l2-ctl" "INFO" "$V4L2" || row "v4l2-ctl" "INFO" "tidak ada (dipakai tx.sh --list)"

echo ""
if [ -n "$PY_VER" ] && [ -n "$PY_MINOR" ] && [ "$PY_MINOR" -ge 10 ]; then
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
