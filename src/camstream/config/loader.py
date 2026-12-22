"""Config discovery, TOML/local.env parsing, precedence and validation."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

try:  # Python 3.11+
    import tomllib as _toml  # type: ignore[import-not-found]
except ImportError:  # Python 3.10 (Jetson Ubuntu 22.04)
    import tomli as _toml  # type: ignore[import-not-found]

DEFAULT_CONFIG_PATH = "config/camera-stream.toml"
DEFAULT_ENV_FILENAME = "local.env"
DEFAULT_CAMERAS_DIRNAME = "config/cameras"

VALID_ROLES = ("tx", "rx", "relay")
VALID_SOURCE_TYPES = ("v4l2", "rtp", "test")
VALID_TX_MODES = ("interactive", "static")

# Built-in defaults (P5: bare `camstream tx` must work once config exists).
DEFAULTS: dict[str, Any] = {
    "role": None,  # set for the setup/start/stop/status verbs (M5)
    "link": {"max_mbps": 24},
    "ports": {"media_base": 1234, "control": 1236},
    "tx": {"mode": "interactive", "sources": [], "idle_timeout": 5.0, "destinations": []},
    "rx": {"record_dir": "record", "headless": False},
    "relay": {"destinations": []},
    "sources": {},
}

# CAMSTREAM_* environment overrides applied between file and CLI layers.
_ENV_INT_KEYS = {
    "CAMSTREAM_MAX_MBPS": ("link", "max_mbps"),
    "CAMSTREAM_MEDIA_BASE": ("ports", "media_base"),
    "CAMSTREAM_CONTROL_PORT": ("ports", "control"),
}
_ENV_STR_KEYS = {
    "CAMSTREAM_ROLE": ("role",),
    "CAMSTREAM_TX_MODE": ("tx", "mode"),
    "CAMSTREAM_RECORD_DIR": ("rx", "record_dir"),
}


class ConfigError(Exception):
    """Configuration problem with an actionable message."""


def find_config_path(explicit: str | None = None) -> Path:
    """Resolve the config file: explicit > $CAMSTREAM_CONFIG > ./config/."""
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise ConfigError(
                f"config file not found: {path}\n"
                f"  copy the example: cp config/camera-stream.toml.example "
                f"{path}  (or create it with 'camstream setup', planned M5)"
            )
        return path
    env_path = os.environ.get("CAMSTREAM_CONFIG")
    if env_path:
        path = Path(env_path).expanduser()
        if not path.is_file():
            raise ConfigError(f"CAMSTREAM_CONFIG points to a missing file: {path}")
        return path
    path = Path.cwd() / DEFAULT_CONFIG_PATH
    if not path.is_file():
        raise ConfigError(
            f"no config file at {path}\n"
            f"  pass --config PATH, set CAMSTREAM_CONFIG, or run from the "
            f"repository root (example: config/camera-stream.toml.example)"
        )
    return path


def result_dir(default: str | Path = "results") -> Path:
    """Resolve the diagnostics result directory (CAMSTREAM_RESULT_DIR).

    Relative values resolve against the current working directory (site-local
    `results/` by default). Used by speedtest reports; recordings use
    rx.record_dir instead.
    """
    value = os.environ.get("CAMSTREAM_RESULT_DIR")
    path = Path(value if value else default).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve()


def parse_toml_text(text: str, source: str | None = None) -> dict[str, Any]:
    """Parse TOML text, raising :class:`ConfigError` with the offending line."""
    where = f" in {source}" if source else ""
    try:
        return _toml.loads(text)
    except _toml.TOMLDecodeError as exc:
        message = str(exc)
        lines = text.splitlines()
        context = ""
        match = re.search(r"line (\d+)", message)
        if match:
            number = int(match.group(1))
            if 1 <= number <= len(lines):
                context = f"\n  line {number}: {lines[number - 1].rstrip()}"
        raise ConfigError(f"invalid TOML{where}:\n  {exc}{context}") from exc


def validate_toml_text(text: str, source: str | None = None) -> None:
    """Parse-only variant used by the setup wizard (never writes)."""
    parse_toml_text(text, source)


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge ``override`` into ``base``; lists replace, not join."""
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_env_file(path: Path | str) -> dict[str, str]:
    """Parse a KEY=VALUE env file (comments, blank lines, quotes tolerated).

    Used for ``config/local.env`` (site IPs and tokens). Returns an ordered
    dict of string keys to stripped string values.
    """
    env_path = Path(path)
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def resolve_credential(
    value: str | None,
    creds: dict[str, str],
    default_key: str | None = None,
) -> tuple[str | None, str | None]:
    """Resolve an address-ish CLI value against local.env credentials.

    Rules: a literal value wins; a bare key that exists
    in ``creds`` resolves to its value; an empty value falls back to
    ``creds[default_key]`` when given. Returns ``(value, source_note)`` where
    ``source_note`` explains the origin for dry-run output (``None`` if no
    value could be resolved).
    """
    if value:
        if value in creds:
            return creds[value], value
        return value, None
    if default_key and default_key in creds:
        return creds[default_key], default_key
    return None, None


def load_config(
    explicit_path: str | None = None,
    env_overrides: dict[str, str] | None = None,
    apply_process_env: bool = True,
) -> tuple[dict[str, Any], Path]:
    """Load, merge and validate configuration.

    Layer order: DEFAULTS <- config file <- CAMSTREAM_* environment <- returns.
    The CLI layer is applied later by the spec builders (flags provided on the
    command line win over everything).

    Returns ``(merged_config_dict, resolved_path)``.
    """
    path = find_config_path(explicit_path)
    file_data = _parse_toml(path)
    merged = deep_merge(DEFAULTS, file_data)
    _validate(merged, path)

    if apply_process_env:
        merged = _apply_env(merged, dict(os.environ))
    if env_overrides:
        merged = _apply_env(merged, env_overrides)
    return merged, path


class CamStreamEnv:
    """Credential accessor over ``config/local.env``."""

    def __init__(self, env_dir: Path | str | None = None):
        base = Path(env_dir) if env_dir else Path.cwd() / "config"
        self.path = base / DEFAULT_ENV_FILENAME
        self.values = load_env_file(self.path)

    def resolve(
        self, value: str | None, default_key: str | None = None
    ) -> tuple[str | None, str | None]:
        return resolve_credential(value, self.values, default_key)

    def require(self, value: str | None, default_key: str, what: str) -> str:
        resolved, source = self.resolve(value, default_key)
        if not resolved:
            keys = ", ".join(sorted(self.values)) or "(empty file)"
            raise ConfigError(
                f"no {what}: set --{what.replace(' ', '-')} literally or add "
                f"{default_key} to {self.path} (existing keys: {keys})"
            )
        return resolved

    def token(self, value: str | None) -> str | None:
        token, _ = self.resolve(value, "CAMSTREAM_TOKEN")
        return token


def _parse_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            return _toml.load(handle)
    except _toml.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML in {path}:\n  {exc}") from exc


def _apply_env(config: dict[str, Any], env: dict[str, str]) -> dict[str, Any]:
    for env_key, value in env.items():
        if not value:
            continue
        if env_key in _ENV_INT_KEYS:
            try:
                number = int(value)
            except ValueError:
                raise ConfigError(
                    f"{env_key} must be an integer, got: {value!r}"
                ) from None
            section, key = _ENV_INT_KEYS[env_key]
            config.setdefault(section, {})[key] = number
        elif env_key in _ENV_STR_KEYS:
            section = _ENV_STR_KEYS[env_key]
            if len(section) == 1:
                config[section[0]] = value
            else:
                config.setdefault(section[0], {})[section[1]] = value
    return config


def _validate(config: dict[str, Any], path: Path) -> None:
    role = config.get("role")
    if role is not None and role not in VALID_ROLES:
        raise ConfigError(
            f"{path}: role must be one of {VALID_ROLES} or omitted, got {role!r}"
        )

    ports = config.get("ports", {})
    for key in ("media_base", "control"):
        value = ports.get(key)
        if value is not None and not (isinstance(value, int) and 0 < value < 65536):
            raise ConfigError(
                f"{path}: ports.{key} must be a port number (1-65535), got {value!r}"
            )

    link = config.get("link", {})
    max_mbps = link.get("max_mbps")
    if max_mbps is not None and not (isinstance(max_mbps, (int, float)) and max_mbps > 0):
        raise ConfigError(
            f"{path}: link.max_mbps must be a positive number, got {max_mbps!r}"
        )

    tx = config.get("tx", {})
    if tx.get("mode") is not None and tx["mode"] not in VALID_TX_MODES:
        raise ConfigError(
            f"{path}: tx.mode must be one of {VALID_TX_MODES}, got {tx['mode']!r}"
        )

    sources = config.get("sources", {})
    if not isinstance(sources, dict):
        raise ConfigError(f"{path}: [sources] must be a table of source definitions")
    for sid, raw in sources.items():
        if not isinstance(raw, dict):
            raise ConfigError(f"{path}: source {sid!r} must be a [sources.{sid}] table")
        stype = raw.get("type")
        if stype not in VALID_SOURCE_TYPES:
            raise ConfigError(
                f"{path}: sources.{sid}.type must be one of {VALID_SOURCE_TYPES}, "
                f"got {stype!r}"
            )
        if stype == "rtp":
            if not raw.get("address") or not raw.get("port"):
                raise ConfigError(
                    f"{path}: sources.{sid} (rtp) needs address and port"
                )

    declared = tx.get("sources") or []
    for sid in declared:
        if sid not in sources:
            known = ", ".join(sorted(sources)) or "(none defined)"
            raise ConfigError(
                f"{path}: tx.sources lists {sid!r} but [sources.{sid}] is not "
                f"defined (known sources: {known})"
            )
