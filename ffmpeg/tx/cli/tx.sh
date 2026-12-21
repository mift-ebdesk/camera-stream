#!/usr/bin/env bash
# Linux V4L2 TX wrapper; not yet validated on real hardware.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/../../.." && pwd -P)"
source "$REPO_ROOT/tools/config/load.sh"

trim() {
    local value="${1:-}"
    value="${value#"${value%%[![:space:]]*}"}"
    value="${value%"${value##*[![:space:]]}"}"
    printf '%s' "$value"
}

require_value() {
    if [[ $# -lt 2 ]]; then
        echo "Option '$1' requires a value." >&2
        exit 2
    fi
}

CAMERA=""
DEVICE="/dev/video0"
DEVICE_SET=0
PROFILE=""
DEST=()
BROADCAST=0
BROADCAST_ADDRESS=""
BROADCAST_ADDRESS_SET=0
PORT=1234
BITRATE=0
GOP=0
DRY_RUN=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --camera|-Camera)
            require_value "$@"
            CAMERA="$2"
            shift 2
            ;;
        --device|-Device)
            require_value "$@"
            DEVICE="$2"
            DEVICE_SET=1
            shift 2
            ;;
        --profile|-Profile)
            require_value "$@"
            PROFILE="$2"
            shift 2
            ;;
        --dest|-Dest)
            require_value "$@"
            if [[ -n "$2" ]]; then
                IFS=',' read -r -a parts <<< "$2"
                for part in "${parts[@]}"; do
                    part="$(trim "$part")"
                    if [[ -n "$part" ]]; then
                        DEST+=("$part")
                    fi
                done
            fi
            shift 2
            ;;
        --broadcast|-Broadcast) BROADCAST=1; shift ;;
        --broadcast-address|-BroadcastAddress)
            require_value "$@"
            BROADCAST_ADDRESS="$2"
            BROADCAST_ADDRESS_SET=1
            shift 2
            ;;
        --port|-Port)
            require_value "$@"
            PORT="$2"
            shift 2
            ;;
        --bitrate|-Bitrate)
            require_value "$@"
            BITRATE="$2"
            shift 2
            ;;
        --gop|-Gop)
            require_value "$@"
            GOP="$2"
            shift 2
            ;;
        --dry-run|-DryRun) DRY_RUN=1; shift ;;
        *) echo "Parameter tidak dikenal: $1" >&2; exit 2 ;;
    esac
done

PROFILE="$(trim "$PROFILE")"

if [[ -n "$CAMERA" && "$DEVICE_SET" -eq 1 ]]; then
    echo "--camera and --device cannot be used together." >&2
    exit 2
fi
if [[ ! "$PORT" =~ ^[0-9]+$ ]]; then
    echo "Invalid port '$PORT'; expected a number from 1 to 65535." >&2
    exit 2
fi
PORT_VALID="$PORT"
while [[ "$PORT_VALID" == 0* && ${#PORT_VALID} -gt 1 ]]; do
    PORT_VALID="${PORT_VALID#0}"
done
if [[ ${#PORT_VALID} -gt 5 ]] || (( 10#$PORT_VALID < 1 || 10#$PORT_VALID > 65535 )); then
    echo "Invalid port '$PORT'; expected a number from 1 to 65535." >&2
    exit 2
fi
PORT="$PORT_VALID"
if [[ ! "$BITRATE" =~ ^[0-9]+$ ]]; then
    echo "Invalid bitrate '$BITRATE'; expected a non-negative integer." >&2
    exit 2
fi
if [[ ! "$GOP" =~ ^[0-9]+$ ]]; then
    echo "Invalid GOP '$GOP'; expected a non-negative integer." >&2
    exit 2
fi
while [[ "$BITRATE" == 0* && ${#BITRATE} -gt 1 ]]; do
    BITRATE="${BITRATE#0}"
done
while [[ "$GOP" == 0* && ${#GOP} -gt 1 ]]; do
    GOP="${GOP#0}"
done
if [[ "$BROADCAST" -eq 1 && "${#DEST[@]}" -gt 0 ]]; then
    echo "--broadcast and --dest cannot be used together." >&2
    exit 2
fi
if [[ "$BROADCAST" -eq 0 && "${#DEST[@]}" -eq 0 ]]; then
    rc=0
    resolved="$(cred_resolve "" RX_HOST)" || rc=$?
    if [[ $rc -eq 2 ]]; then
        exit 2
    elif [[ $rc -eq 0 && -n "$resolved" ]]; then
        DEST=("$resolved")
    else
        echo "--dest is required, or use --broadcast." >&2
        exit 2
    fi
fi
if [[ "${#DEST[@]}" -gt 0 ]]; then
    RESOLVED_DEST=()
    for VALUE in "${DEST[@]}"; do
        rc=0
        resolved="$(cred_resolve_endpoint "$VALUE")" || rc=$?
        if [[ $rc -eq 2 ]]; then
            exit 2
        elif [[ $rc -ne 0 || -z "$resolved" ]]; then
            echo "Alamat tujuan tidak valid: '$VALUE'." >&2
            exit 2
        fi
        HOST="$resolved"
        DPORT="$PORT"
        if [[ "$resolved" == *:* ]]; then
            HOST="${resolved%:*}"
            DPORT="${resolved##*:}"
        fi
        if [[ -z "$HOST" || "$HOST" == *:* ]]; then
            echo "Invalid destination '$VALUE'." >&2
            exit 2
        fi
        if [[ ! "$DPORT" =~ ^[0-9]+$ ]]; then
            echo "Invalid destination port in '$VALUE'." >&2
            exit 2
        fi
        while [[ "$DPORT" == 0* && ${#DPORT} -gt 1 ]]; do
            DPORT="${DPORT#0}"
        done
        if [[ ${#DPORT} -gt 5 ]] || (( 10#$DPORT < 1 || 10#$DPORT > 65535 )); then
            echo "Invalid destination port in '$VALUE'." >&2
            exit 2
        fi
        RESOLVED_DEST+=("${HOST}:${DPORT}")
    done
    DEST=("${RESOLVED_DEST[@]}")
fi
if [[ "$BROADCAST_ADDRESS_SET" -eq 0 ]]; then
    rc=0
    resolved="$(cred_resolve "" BROADCAST_ADDRESS)" || rc=$?
    if [[ $rc -eq 2 ]]; then
        exit 2
    elif [[ $rc -eq 0 && -n "$resolved" ]]; then
        BROADCAST_ADDRESS="$resolved"
    else
        BROADCAST_ADDRESS="255.255.255.255"
    fi
else
    if [[ -z "$BROADCAST_ADDRESS" ]]; then
        echo "--broadcast-address must not be empty." >&2
        exit 2
    fi
    rc=0
    resolved="$(cred_resolve "$BROADCAST_ADDRESS")" || rc=$?
    if [[ $rc -eq 2 ]]; then
        exit 2
    fi
    BROADCAST_ADDRESS="$resolved"
    if [[ -z "$BROADCAST_ADDRESS" ]]; then
        echo "--broadcast-address must not be empty." >&2
        exit 2
    fi
fi

CAMERA_FIELD=""
get_camera_field() {
    local rc=0
    CAMERA_FIELD="$(camera_get "$CAMERA" "$PROFILE" "$1")" || rc=$?
    if [[ $rc -ne 0 ]]; then
        exit $rc
    fi
}

CAMERA_DEVICE="$DEVICE"
PROFILE_NAME=""
CAPTURE_WIDTH=""
CAPTURE_HEIGHT=""
OUTPUT_WIDTH=""
OUTPUT_HEIGHT=""
FPS=""
PROFILE_BITRATE=""
PROFILE_GOP=""

if [[ -n "$CAMERA" ]]; then
    if camera_exists "$CAMERA"; then
        get_camera_field profile
        PROFILE_NAME="$CAMERA_FIELD"
        get_camera_field device
        CAMERA_DEVICE="$CAMERA_FIELD"
        get_camera_field capture.width
        CAPTURE_WIDTH="$CAMERA_FIELD"
        get_camera_field capture.height
        CAPTURE_HEIGHT="$CAMERA_FIELD"
        get_camera_field output.width
        OUTPUT_WIDTH="$CAMERA_FIELD"
        get_camera_field output.height
        OUTPUT_HEIGHT="$CAMERA_FIELD"
        get_camera_field fps
        FPS="$CAMERA_FIELD"
        get_camera_field bitrate_kbps
        PROFILE_BITRATE="$CAMERA_FIELD"
        get_camera_field gop
        PROFILE_GOP="$CAMERA_FIELD"
    else
        if [[ "$CAMERA" =~ ^[0-9]+$ ]]; then
            rc=0
            CAMERA_DEVICE="$(python3 "$REPO_ROOT/tools/camera/camera.py" --device-index "$CAMERA")" || rc=$?
            if [[ $rc -ne 0 ]]; then
                exit $rc
            fi
        else
            CAMERA_DEVICE="$CAMERA"
        fi
        PROFILE_NAME="${PROFILE:-hd}"
        case "$PROFILE_NAME" in
            lr) CAPTURE_WIDTH=640; CAPTURE_HEIGHT=480; OUTPUT_WIDTH=640; OUTPUT_HEIGHT=360; FPS=30; PROFILE_BITRATE=1000; PROFILE_GOP=30 ;;
            hd) CAPTURE_WIDTH=1280; CAPTURE_HEIGHT=720; OUTPUT_WIDTH=1280; OUTPUT_HEIGHT=720; FPS=30; PROFILE_BITRATE=3000; PROFILE_GOP=30 ;;
            *)
                echo "Profile '$PROFILE_NAME' requires a camera profile JSON. Built-in profiles without one: hd, lr. Run tools/camera to create a camera profile." >&2
                exit 2
                ;;
        esac
    fi
else
    PROFILE_NAME="${PROFILE:-hd}"
    case "$PROFILE_NAME" in
        lr) CAPTURE_WIDTH=640; CAPTURE_HEIGHT=480; OUTPUT_WIDTH=640; OUTPUT_HEIGHT=360; FPS=30; PROFILE_BITRATE=1000; PROFILE_GOP=30 ;;
        hd) CAPTURE_WIDTH=1280; CAPTURE_HEIGHT=720; OUTPUT_WIDTH=1280; OUTPUT_HEIGHT=720; FPS=30; PROFILE_BITRATE=3000; PROFILE_GOP=30 ;;
        *)
            echo "Profile '$PROFILE_NAME' requires a camera profile JSON. Built-in profiles without one: hd, lr. Run tools/camera to create a camera profile." >&2
            exit 2
            ;;
    esac
fi

KBPS="$PROFILE_BITRATE"
if [[ "$BITRATE" -gt 0 ]]; then KBPS="$BITRATE"; fi
if [[ "$GOP" -le 0 ]]; then GOP="$PROFILE_GOP"; fi
BUFSIZE=$((KBPS / 3)); [[ "$BUFSIZE" -gt 0 ]] || BUFSIZE=1

OUTPUT=()
if [[ "$BROADCAST" -eq 1 ]]; then
    OUTPUT=(-f mpegts "udp://${BROADCAST_ADDRESS}:${PORT}?pkt_size=1316&broadcast=1")
    DEST_COUNT=1
else
    DEST_COUNT="${#DEST[@]}"
    if [[ "$DEST_COUNT" -eq 1 ]]; then
        VALUE="${DEST[0]}"
        HOST="$VALUE"
        DPORT="$PORT"
        if [[ "$VALUE" == *:* ]]; then
            HOST="${VALUE%:*}"
            DPORT="${VALUE##*:}"
        fi
        if [[ -z "$HOST" ]]; then
            echo "Invalid destination '$VALUE'." >&2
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
                echo "Invalid destination '$VALUE'." >&2
                exit 2
            fi
            PART="[f=mpegts]udp://${HOST}:${DPORT}?pkt_size=1316"
            if [[ -n "$SPEC" ]]; then SPEC+="|"; fi
            SPEC+="$PART"
        done
        OUTPUT=(-f tee "$SPEC")
    fi
fi
if [[ $((KBPS * DEST_COUNT)) -gt 24000 ]]; then
    echo "Warning: total bitrate exceeds 24 Mbps; expect packet loss." >&2
fi

SCALE=()
if [[ "$CAPTURE_WIDTH" -ne "$OUTPUT_WIDTH" || "$CAPTURE_HEIGHT" -ne "$OUTPUT_HEIGHT" ]]; then
    SCALE=(-vf "scale=${OUTPUT_WIDTH}:${OUTPUT_HEIGHT}")
fi

CMD=(ffmpeg -hide_banner -loglevel warning -f v4l2 -framerate "$FPS"
     -video_size "${CAPTURE_WIDTH}x${CAPTURE_HEIGHT}" -i "$CAMERA_DEVICE"
     -c:v libx264 -preset veryfast -tune zerolatency -pix_fmt yuv420p
     -b:v "${KBPS}k" -maxrate "${KBPS}k" -bufsize "${BUFSIZE}k"
     -g "$GOP" -sc_threshold 0 -bf 0 -an -map 0:v:0
     "${SCALE[@]}" "${OUTPUT[@]}")

if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "camera=${CAMERA_DEVICE} profile=${PROFILE_NAME} capture=${CAPTURE_WIDTH}x${CAPTURE_HEIGHT} output=${OUTPUT_WIDTH}x${OUTPUT_HEIGHT}@${FPS} bitrate=${KBPS}kbps gop=${GOP}"
    printf '%q ' "${CMD[@]}"
    echo
    exit 0
fi
exec "${CMD[@]}"
