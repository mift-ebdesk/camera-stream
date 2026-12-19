#!/usr/bin/env bash
# Belum diuji: padanan Linux untuk TX V4L2.
set -euo pipefail

LIST=0
DEVICE="/dev/video0"
PROFILE="lowlatency"
DEST=()
BROADCAST=0
BROADCAST_ADDRESS="255.255.255.255"
PORT=1234
BITRATE=0
GOP=0
DRY_RUN=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --list|-List) LIST=1; shift ;;
        --device|-Device) DEVICE="${2:-}"; shift 2 ;;
        --profile|-Profile) PROFILE="${2:-}"; shift 2 ;;
        --dest|-Dest)
            IFS=',' read -r -a parts <<< "${2:-}"
            DEST+=("${parts[@]}")
            shift 2
            ;;
        --broadcast|-Broadcast) BROADCAST=1; shift ;;
        --broadcast-address|-BroadcastAddress) BROADCAST_ADDRESS="${2:-}"; shift 2 ;;
        --port|-Port) PORT="${2:-}"; shift 2 ;;
        --bitrate|-Bitrate) BITRATE="${2:-}"; shift 2 ;;
        --gop|-Gop) GOP="${2:-}"; shift 2 ;;
        --dry-run|-DryRun) DRY_RUN=1; shift ;;
        *) echo "Parameter tidak dikenal: $1" >&2; exit 2 ;;
    esac
done

if [[ "$LIST" -eq 1 ]]; then
    v4l2-ctl --list-devices
    exit 0
fi
if [[ "$BROADCAST" -eq 1 && "${#DEST[@]}" -gt 0 ]]; then
    echo "-Broadcast dan -Dest tidak boleh dipakai bersamaan." >&2
    exit 2
fi
if [[ "$BROADCAST" -eq 0 && "${#DEST[@]}" -eq 0 ]]; then
    echo "-Dest wajib diisi, atau gunakan -Broadcast." >&2
    exit 2
fi
if [[ -z "$BROADCAST_ADDRESS" ]]; then
    echo "-BroadcastAddress tidak boleh kosong." >&2
    exit 2
fi

case "$PROFILE" in
    lowlatency) WIDTH=1280; HEIGHT=720; KBPS=3000; CAPTURE_WIDTH=1280; CAPTURE_HEIGHT=720 ;;
    hq) WIDTH=1920; HEIGHT=1080; KBPS=8000; CAPTURE_WIDTH=1280; CAPTURE_HEIGHT=720 ;;
    lr) WIDTH=640; HEIGHT=360; KBPS=1000; CAPTURE_WIDTH=640; CAPTURE_HEIGHT=480 ;;
    *) echo "Profil tidak dikenal: $PROFILE" >&2; exit 2 ;;
esac
if [[ "$BITRATE" -gt 0 ]]; then KBPS="$BITRATE"; fi
if [[ "$GOP" -le 0 ]]; then GOP=30; fi
BUFSIZE=$((KBPS / 3)); [[ "$BUFSIZE" -gt 0 ]] || BUFSIZE=1

OUTPUT=()
if [[ "$BROADCAST" -eq 1 ]]; then
    OUTPUT=(-f mpegts "udp://${BROADCAST_ADDRESS}:${PORT}?pkt_size=1316&broadcast=1")
else
    if [[ "${#DEST[@]}" -eq 1 ]]; then
        VALUE="${DEST[0]}"
        HOST="$VALUE"
        DPORT="$PORT"
        if [[ "$VALUE" == *:* ]]; then
            HOST="${VALUE%:*}"
            DPORT="${VALUE##*:}"
        fi
        if [[ -z "$HOST" ]]; then
            echo "Alamat tujuan tidak valid: '$VALUE'." >&2
            exit 2
        fi
        OUTPUT=(-f mpegts "udp://${HOST}:${DPORT}?pkt_size=1316")
    else
        SPEC=""
        for VALUE in "${DEST[@]}"; do
            HOST="$VALUE"
            DPORT="$PORT"
            if [[ "$VALUE" == *:* ]]; then
                HOST="${VALUE%:*}"
                DPORT="${VALUE##*:}"
            fi
            if [[ -z "$HOST" ]]; then
                echo "Alamat tujuan tidak valid: '$VALUE'." >&2
                exit 2
            fi
            PART="[f=mpegts]udp://${HOST}:${DPORT}?pkt_size=1316"
            if [[ -n "$SPEC" ]]; then SPEC+="|"; fi
            SPEC+="$PART"
        done
        if [[ $((KBPS * ${#DEST[@]})) -gt 24000 ]]; then
            echo "Peringatan: total bitrate melebihi 24 Mbps; hasil bisa loss." >&2
        fi
        OUTPUT=(-f tee "$SPEC")
    fi
fi

SCALE=()
if [[ "$CAPTURE_WIDTH" -ne "$WIDTH" || "$CAPTURE_HEIGHT" -ne "$HEIGHT" ]]; then
    SCALE=(-vf "scale=${WIDTH}:${HEIGHT}")
fi

CMD=(ffmpeg -hide_banner -loglevel warning -f v4l2 -framerate 30
     -video_size "${CAPTURE_WIDTH}x${CAPTURE_HEIGHT}" -i "$DEVICE"
     -c:v libx264 -preset veryfast -tune zerolatency -pix_fmt yuv420p
     -b:v "${KBPS}k" -maxrate "${KBPS}k" -bufsize "${BUFSIZE}k"
     -g "$GOP" -sc_threshold 0 -bf 0 -an -map 0:v:0
     "${SCALE[@]}" "${OUTPUT[@]}")

if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '%q ' "${CMD[@]}"
    echo
    exit 0
fi
exec "${CMD[@]}"
