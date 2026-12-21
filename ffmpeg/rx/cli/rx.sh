#!/usr/bin/env bash
# Belum diuji: padanan Linux untuk RX ffplay/ffmpeg.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/../../.." && pwd -P)"
source "$REPO_ROOT/tools/config/load.sh"

BIND="0.0.0.0"
PORT=1234
RECORD=""
FULLSCREEN=0
HEADLESS=0
PROBESIZE=32
ANALYZEDURATION=0

expand_tilde() {
    case "$1" in
        "~") printf '%s\n' "$HOME" ;;
        "~/"*) printf '%s\n' "$HOME/${1#\~/}" ;;
        *) printf '%s\n' "$1" ;;
    esac
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --bind|-Bind) BIND="${2:-}"; shift 2 ;;
        --port|-Port) PORT="${2:-}"; shift 2 ;;
        --record|-Record) RECORD="${2:-}"; shift 2 ;;
        --fullscreen|-Fullscreen) FULLSCREEN=1; shift ;;
        --headless|-Headless) HEADLESS=1; shift ;;
        --probesize|-Probesize) PROBESIZE="${2:-}"; shift 2 ;;
        --analyzeduration|-Analyzeduration) ANALYZEDURATION="${2:-}"; shift 2 ;;
        *) echo "Parameter tidak dikenal: $1" >&2; exit 2 ;;
    esac
done

rc=0
BIND="$(cred_resolve "$BIND")" || rc=$?
if [[ $rc -ne 0 ]]; then
    exit $rc
fi
if [[ -z "$BIND" ]]; then
    echo "-Bind must not be empty." >&2
    exit 2
fi

if [[ -n "$RECORD" ]]; then
    RAW_RECORD="$RECORD"
    RECORD="$(expand_tilde "$RECORD")"
    if [[ "$RAW_RECORD" != "~"* && "$RECORD" != */* && "$RECORD" != *\\* ]]; then
        RECORD_DIR="${CAMERA_STREAMER_RECORD_DIR:-}"
        if [[ -n "$RECORD_DIR" ]]; then
            RECORD_DIR="$(expand_tilde "$RECORD_DIR")"
            if [[ "$RECORD_DIR" != /* ]]; then
                RECORD_DIR="$REPO_ROOT/$RECORD_DIR"
            fi
        else
            RECORD_DIR="$REPO_ROOT/ffmpeg/rx/record"
        fi
        mkdir -p "$RECORD_DIR"
        RECORD="$RECORD_DIR/$RECORD"
    fi
fi

INPUT=( -hide_banner -loglevel warning -fflags nobuffer -flags low_delay
        -probesize "$PROBESIZE" -analyzeduration "$ANALYZEDURATION"
        -i "udp://${BIND}:${PORT}" )

if [[ -n "$RECORD" && "$HEADLESS" -eq 1 ]]; then
    exec ffmpeg "${INPUT[@]}" -map 0:v:0 -c:v copy \
        -movflags +frag_keyframe+empty_moov+default_base_moof "$RECORD"
elif [[ -n "$RECORD" ]]; then
    RELAY_PORT=$((PORT + 1))
    ffmpeg "${INPUT[@]}" -map 0:v:0 -c:v copy -f mpegts "udp://127.0.0.1:${RELAY_PORT}?pkt_size=1316" \
        -map 0:v:0 -c:v copy -movflags +frag_keyframe+empty_moov+default_base_moof "$RECORD" &
    FFMPEG_PID=$!
    FFPLAY_ARGS=( -hide_banner -loglevel warning -fflags nobuffer -flags low_delay -framedrop
                  -probesize "$PROBESIZE" -analyzeduration "$ANALYZEDURATION" )
    [[ "$FULLSCREEN" -eq 1 ]] && FFPLAY_ARGS+=( -fs )
    FFPLAY_ARGS+=( -i "udp://127.0.0.1:${RELAY_PORT}" )
    ffplay "${FFPLAY_ARGS[@]}" &
    FFPLAY_PID=$!
    cleanup() {
        kill "$FFMPEG_PID" "$FFPLAY_PID" 2>/dev/null || true
        wait "$FFMPEG_PID" "$FFPLAY_PID" 2>/dev/null || true
    }
    trap cleanup EXIT
    trap 'cleanup; exit 130' INT TERM
    wait -n "$FFMPEG_PID" "$FFPLAY_PID" || true
elif [[ "$HEADLESS" -eq 1 ]]; then
    exec ffmpeg "${INPUT[@]}" -map 0:v:0 -f null - -stats
else
    FFPLAY_ARGS=( -hide_banner -loglevel warning -fflags nobuffer -flags low_delay -framedrop
                  -probesize "$PROBESIZE" -analyzeduration "$ANALYZEDURATION" )
    [[ "$FULLSCREEN" -eq 1 ]] && FFPLAY_ARGS+=( -fs )
    FFPLAY_ARGS+=( -i "udp://${BIND}:${PORT}" )
    exec ffplay "${FFPLAY_ARGS[@]}"
fi
