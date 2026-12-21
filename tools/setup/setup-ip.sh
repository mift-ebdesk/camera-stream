#!/usr/bin/env bash
# Belum diuji: padanan Linux/Jetson untuk nmcli dan ufw.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
source "$SCRIPT_DIR/../../tools/config/load.sh"

IP=""
ADAPTER=""
MASK=""
FIREWALL=0
RESTORE=0
WHAT_IF=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --ip) IP="${2:-}"; shift 2 ;;
        --adapter) ADAPTER="${2:-}"; shift 2 ;;
        --mask) MASK="${2:-}"; shift 2 ;;
        --firewall) FIREWALL=1; shift ;;
        --restore) RESTORE=1; shift ;;
        --what-if) WHAT_IF=1; shift ;;
        *) echo "Parameter tidak dikenal: $1" >&2; exit 2 ;;
    esac
done

if [[ -n "$IP" ]]; then
    rc=0
    IP="$(cred_resolve "$IP")" || rc=$?
    if [[ $rc -ne 0 ]]; then
        exit $rc
    fi
fi
rc=0
resolved="$(cred_resolve "$MASK" "MASK")" || rc=$?
if [[ $rc -eq 2 ]]; then
    exit 2
fi
if [[ $rc -eq 0 && -n "$resolved" ]]; then
    MASK="$resolved"
elif [[ -z "$MASK" ]]; then
    MASK="255.255.255.0"
fi

if [[ -z "$ADAPTER" ]]; then
    echo "Gunakan --adapter <nama-adapter>" >&2
    exit 2
fi

if [[ "$WHAT_IF" -eq 1 ]]; then
    if [[ "$RESTORE" -eq 1 ]]; then
        echo "RENCANA: $ADAPTER kembali DHCP"
    else
        if [[ -z "$IP" ]]; then
            echo "-Ip atau --ip wajib diisi kecuali --restore" >&2
            exit 2
        fi
        echo "RENCANA: $ADAPTER memakai IP statis $IP/$MASK"
    fi
    exit 0
fi

if [[ "$RESTORE" -eq 1 ]]; then
    nmcli device modify "$ADAPTER" ipv4.method auto
    nmcli device modify "$ADAPTER" ipv4.addresses ""
    nmcli device modify "$ADAPTER" ipv4.gateway ""
    nmcli device modify "$ADAPTER" ipv4.dns ""
    nmcli device reapply "$ADAPTER" || nmcli device connect "$ADAPTER"
    if [[ "$FIREWALL" -eq 1 ]]; then
        ufw delete allow 1234/udp >/dev/null 2>&1 || true
    fi
    exit 0
fi

if [[ -z "$IP" ]]; then
    echo "-Ip atau --ip wajib diisi kecuali --restore" >&2
    exit 2
fi
PREFIX=$(python3 -c 'import ipaddress,sys; print(ipaddress.IPv4Network("0.0.0.0/"+sys.argv[1]).prefixlen)' "$MASK")
nmcli connection modify "$ADAPTER" ipv4.method manual "ipv4.addresses $IP/$PREFIX" ipv4.gateway "" ipv4.dns ""
nmcli device reapply "$ADAPTER" || nmcli device connect "$ADAPTER"

if [[ "$FIREWALL" -eq 1 ]]; then
    ufw allow 1234/udp
fi
