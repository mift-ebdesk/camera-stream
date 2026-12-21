#!/usr/bin/env bash
# Source this file to resolve local credentials and camera profiles.

CONFIG_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$CONFIG_DIR/../.." && pwd -P)"
CREDENTIAL_FILE="$REPO_ROOT/templates/credential/ips.env"
CAMERA_DIR="$REPO_ROOT/templates/camera"
declare -A CRED_ENV=()

if [[ -f "$CREDENTIAL_FILE" ]]; then
    first_line=1
    while IFS= read -r line || [[ -n "$line" ]]; do
        line="${line%$'\r'}"
        if [[ "$first_line" -eq 1 ]]; then
            line="${line#$'\xef\xbb\xbf'}"
            first_line=0
        fi
        line="${line#"${line%%[![:space:]]*}"}"
        line="${line%"${line##*[![:space:]]}"}"
        if [[ -z "$line" || "$line" == \#* || "$line" != *=* ]]; then
            continue
        fi
        key="${line%%=*}"
        val="${line#*=}"
        key="${key#"${key%%[![:space:]]*}"}"
        key="${key%"${key##*[![:space:]]}"}"
        val="${val#"${val%%[![:space:]]*}"}"
        val="${val%"${val##*[![:space:]]}"}"
        if [[ ${#val} -ge 2 && ( ( "${val:0:1}" == '"' && "${val: -1}" == '"' ) || ( "${val:0:1}" == "'" && "${val: -1}" == "'" ) ) ]]; then
            val="${val:1:${#val}-2}"
        fi
        if [[ -n "$key" ]]; then
            CRED_ENV["$key"]="$val"
        fi
    done < "$CREDENTIAL_FILE"
fi

cred_resolve() {
    local value="${1:-}" default_key="${2:-}"
    if [[ -z "$value" ]]; then
        if [[ -z "$default_key" ]]; then
            return 1
        fi
        if [[ -n "${CRED_ENV[$default_key]:-}" ]]; then
            printf '%s' "${CRED_ENV[$default_key]}"
            return 0
        fi
        return 1
    fi
    value="${value#"${value%%[![:space:]]*}"}"
    value="${value%"${value##*[![:space:]]}"}"
    if [[ -n "${CRED_ENV[$value]:-}" ]]; then
        printf '%s' "${CRED_ENV[$value]}"
        return 0
    fi
    if [[ "$value" =~ ^[A-Z][A-Z0-9_]*$ ]]; then
        if [[ -n "${CRED_ENV[$value]+defined}" ]]; then
            echo "Credential '$value' is empty in templates/credential/ips.env; fill in a value or remove the key." >&2
            return 2
        fi
        echo "Credential '$value' is not defined in templates/credential/ips.env; copy templates/credential/ips.example.env to templates/credential/ips.env." >&2
        return 2
    fi
    printf '%s' "$value"
}

cred_resolve_endpoint() {
    local value="${1:-}" default_key="${2:-}"
    if [[ -n "$value" ]]; then
        value="${value#"${value%%[![:space:]]*}"}"
        value="${value%"${value##*[![:space:]]}"}"
    fi
    if [[ -n "$value" && "$value" == *:* && "${value#*:}" != *:* ]]; then
        local host="${value%%:*}" port="${value#*:}" resolved
        host="${host#"${host%%[![:space:]]*}"}"
        host="${host%"${host##*[![:space:]]}"}"
        port="${port#"${port%%[![:space:]]*}"}"
        port="${port%"${port##*[![:space:]]}"}"
        if [[ -z "$host" ]]; then
            echo "Host in '$value' is empty." >&2
            return 2
        fi
        resolved="$(cred_resolve "$host")" || return $?
        if [[ -z "$resolved" ]]; then
            echo "Host in '$value' is empty." >&2
            return 2
        fi
        printf '%s:%s' "$resolved" "$port"
    else
        cred_resolve "$value" "$default_key"
    fi
}

camera_exists() {
    local camera="${1:-}"
    [[ "$camera" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ && -f "$CAMERA_DIR/$camera.json" ]]
}

camera_get() {
    local camera="${1:-}" profile="${2:-}" field="${3:-}"
    python3 "$CONFIG_DIR/load.py" camera-get "$camera" "$profile" "$field"
}
