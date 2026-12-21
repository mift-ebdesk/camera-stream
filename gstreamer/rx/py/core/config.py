"""Configuration and shared credential resolution for GStreamer RX."""

from __future__ import annotations

import importlib.util
from pathlib import Path

DEFAULT_CONTROL_PORT = 1236
DEFAULT_GO2_PORT = 1234
DEFAULT_THERMAL_PORT = 1235


class RxConfigError(Exception):
    """Raised for invalid RX configuration."""


def _load_shared():
    current = Path(__file__).resolve()
    for parent in current.parents:
        path = parent / "tools" / "config" / "load.py"
        if path.is_file():
            spec = importlib.util.spec_from_file_location("rx_shared_config", path)
            if spec is None or spec.loader is None:
                break
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise RxConfigError("tools/config/load.py was not found")


_shared = _load_shared()


def resolve_host(value: str | None) -> str:
    try:
        host = _shared.resolve_credential(value, "TX_HOST")
    except _shared.CredentialError as exc:
        raise RxConfigError(str(exc)) from exc
    if not host:
        raise RxConfigError(
            "TX host is required; pass --tx-host or configure TX_HOST in "
            "templates/credential/ips.env."
        )
    if ":" in host:
        raise RxConfigError("--tx-host must be a host/IP without a port")
    return host


def resolve_token(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        token = _shared.resolve_credential(value)
    except _shared.CredentialError as exc:
        raise RxConfigError(str(exc)) from exc
    if not token:
        raise RxConfigError("--token must not resolve to an empty value")
    return token


def validate_port(value: int, label: str) -> int:
    if isinstance(value, bool) or not 1 <= int(value) <= 65535:
        raise RxConfigError(f"{label} must be between 1 and 65535")
    return int(value)
