#!/usr/bin/env python3
"""Shared loader for local IP credentials and per-camera JSON profiles."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_DIR = REPO_ROOT / "templates"
CREDENTIAL_FILE = TEMPLATE_DIR / "credential" / "ips.env"
CREDENTIAL_EXAMPLE = TEMPLATE_DIR / "credential" / "ips.example.env"
CAMERA_DIR = TEMPLATE_DIR / "camera"

CREDENTIAL_REL = "templates/credential/ips.env"
CREDENTIAL_EXAMPLE_REL = "templates/credential/ips.example.env"
CAMERA_REL = "templates/camera"

KEY_PATTERN = re.compile(r"[A-Z][A-Z0-9_]*")
SAFE_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
SCHEMA_VERSION = 1


class ConfigError(Exception):
    """Base error for credential and camera configuration problems."""


class CredentialError(ConfigError):
    """Raised when a credential token is used but not defined."""


class CameraConfigError(ConfigError):
    """Raised when a camera profile file is missing or invalid."""


# ---------------------------------------------------------------------------
# Credentials


def load_env(path: Path | str = CREDENTIAL_FILE) -> dict[str, str]:
    """Load KEY=VALUE credential lines from an env file."""
    env: dict[str, str] = {}
    try:
        lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return env
    except UnicodeDecodeError as exc:
        raise CredentialError(
            f"Cannot read {CREDENTIAL_REL}: invalid UTF-8 encoding."
        ) from exc
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        env[key] = value
    return env


def resolve_credential(
    value: Any,
    default_key: str | None = None,
    env: dict[str, str] | None = None,
) -> str | None:
    """Resolve a credential key to its value, or return a literal unchanged.

    An empty value falls back to default_key in templates/credential/ips.env and
    returns None when that key is not defined.
    """
    if env is None:
        env = load_env()
    if value is None or str(value).strip() == "":
        if not default_key:
            return None
        return env.get(default_key) or None
    value = str(value).strip()
    if value in env:
        if env[value]:
            return env[value]
        raise CredentialError(
            f"Credential '{value}' is empty in {CREDENTIAL_REL}; "
            "fill in a value or remove the key."
        )
    if KEY_PATTERN.fullmatch(value):
        raise CredentialError(
            f"Credential '{value}' is not defined in {CREDENTIAL_REL}; "
            f"copy {CREDENTIAL_EXAMPLE_REL} to {CREDENTIAL_REL}."
        )
    return value


def resolve_endpoint(
    value: Any,
    default_key: str | None = None,
    env: dict[str, str] | None = None,
) -> str | None:
    """Resolve KEY[:PORT] or literal IP[:PORT]."""
    if value is None or str(value).strip() == "":
        return resolve_credential(value, default_key, env)
    value = str(value).strip()
    if value.count(":") == 1:
        host, port = value.split(":", 1)
        host = host.strip()
        port = port.strip()
        resolved = resolve_credential(host, None, env)
        if not resolved:
            raise CredentialError(f"Host in '{value}' is empty.")
        return f"{resolved}:{port}"
    return resolve_credential(value, None, env)


# Compatibility aliases for callers that used the original credential loader.
resolve = resolve_credential


# ---------------------------------------------------------------------------
# Camera profiles


def _camera_dir(directory: Path | str | None = None) -> Path:
    return Path(directory) if directory is not None else CAMERA_DIR


def _relative_camera_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _expect_object(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise CameraConfigError(f"{context} must be a JSON object.")
    return value


def _expect_allowed_keys(obj: dict[str, Any], allowed: set[str], context: str) -> None:
    unknown = sorted(set(obj) - allowed)
    if unknown:
        raise CameraConfigError(
            f"{context} has unknown key(s): {', '.join(unknown)}."
        )


def _expect_positive_int(value: Any, context: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise CameraConfigError(f"{context} must be a positive integer.")
    return value


def _expect_nonempty_string(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CameraConfigError(f"{context} must be a non-empty string.")
    return value.strip()


def valid_camera_name(name: str) -> bool:
    return isinstance(name, str) and bool(SAFE_NAME_PATTERN.fullmatch(name))


def camera_config_path(name: str, directory: Path | str | None = None) -> Path:
    if not valid_camera_name(name):
        raise CameraConfigError(
            f"Invalid camera profile name '{name}'; use letters, digits, '_' and '-'."
        )
    return _camera_dir(directory) / f"{name}.json"


def camera_exists(name: str, directory: Path | str | None = None) -> bool:
    if not isinstance(name, str) or not valid_camera_name(name):
        return False
    return camera_config_path(name, directory).is_file()


def list_camera_names(directory: Path | str | None = None) -> list[str]:
    base = _camera_dir(directory)
    if not base.is_dir():
        return []
    return sorted(
        path.stem
        for path in base.glob("*.json")
        if path.is_file() and valid_camera_name(path.stem)
    )


def _validate_camera_data(data: Any, name: str, path: Path) -> dict[str, Any]:
    where = _relative_camera_path(path)
    root = _expect_object(data, f"{where}")
    _expect_allowed_keys(
        root, {"schema_version", "device", "default_profile", "profiles"}, where
    )
    schema_version = root.get("schema_version")
    if (
        isinstance(schema_version, bool)
        or not isinstance(schema_version, int)
        or schema_version != SCHEMA_VERSION
    ):
        raise CameraConfigError(
            f"{where}: schema_version must be {SCHEMA_VERSION}."
        )

    device = _expect_object(root.get("device"), f"{where}: device")
    _expect_allowed_keys(device, {"windows", "linux"}, f"{where}: device")
    if not device:
        raise CameraConfigError(
            f"{where}: device must define at least 'windows' or 'linux'."
        )
    for key, value in device.items():
        device[key] = _expect_nonempty_string(value, f"{where}: device.{key}")

    profiles = _expect_object(root.get("profiles"), f"{where}: profiles")
    if not profiles:
        raise CameraConfigError(f"{where}: profiles must not be empty.")

    for profile_name, profile_value in profiles.items():
        if not valid_camera_name(profile_name):
            raise CameraConfigError(
                f"{where}: invalid profile name '{profile_name}'; "
                "use letters, digits, '_' and '-'."
            )
        context = f"{where}: profiles.{profile_name}"
        profile = _expect_object(profile_value, context)
        _expect_allowed_keys(
            profile, {"capture", "output", "fps", "bitrate_kbps", "gop"}, context
        )

        capture = _expect_object(profile.get("capture"), f"{context}.capture")
        _expect_allowed_keys(capture, {"width", "height", "fallbacks"}, f"{context}.capture")
        _expect_positive_int(capture.get("width"), f"{context}.capture.width")
        _expect_positive_int(capture.get("height"), f"{context}.capture.height")
        if "fallbacks" in capture:
            fallbacks = capture["fallbacks"]
            if not isinstance(fallbacks, list):
                raise CameraConfigError(f"{context}.capture.fallbacks must be a list.")
            for index, fallback in enumerate(fallbacks):
                fb_context = f"{context}.capture.fallbacks[{index}]"
                fb = _expect_object(fallback, fb_context)
                _expect_allowed_keys(fb, {"width", "height"}, fb_context)
                _expect_positive_int(fb.get("width"), f"{fb_context}.width")
                _expect_positive_int(fb.get("height"), f"{fb_context}.height")

        output = _expect_object(profile.get("output"), f"{context}.output")
        _expect_allowed_keys(output, {"width", "height"}, f"{context}.output")
        _expect_positive_int(output.get("width"), f"{context}.output.width")
        _expect_positive_int(output.get("height"), f"{context}.output.height")

        _expect_positive_int(profile.get("fps"), f"{context}.fps")
        _expect_positive_int(profile.get("bitrate_kbps"), f"{context}.bitrate_kbps")
        if "gop" in profile:
            _expect_positive_int(profile.get("gop"), f"{context}.gop")

    default_profile = _expect_nonempty_string(
        root.get("default_profile"), f"{where}: default_profile"
    )
    if default_profile not in profiles:
        raise CameraConfigError(
            f"{where}: default_profile '{default_profile}' is not defined in profiles."
        )
    root["default_profile"] = default_profile
    return root


def validate_camera_data(
    data: Any, name: str, directory: Path | str | None = None
) -> dict[str, Any]:
    """Validate already-parsed camera JSON data in memory."""
    return _validate_camera_data(data, name, camera_config_path(name, directory))


def load_camera(name: str, directory: Path | str | None = None) -> dict[str, Any]:
    """Load and validate one camera profile JSON file."""
    path = camera_config_path(name, directory)
    if not path.is_file():
        raise CameraConfigError(
            f"Camera profile '{name}' was not found at {_relative_camera_path(path)}."
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise CameraConfigError(f"Cannot read {_relative_camera_path(path)}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise CameraConfigError(
            f"{_relative_camera_path(path)}: invalid UTF-8 encoding."
        ) from exc
    except json.JSONDecodeError as exc:
        raise CameraConfigError(
            f"{_relative_camera_path(path)}: invalid JSON at line {exc.lineno}, "
            f"column {exc.colno}: {exc.msg}."
        ) from exc
    return _validate_camera_data(data, name, path)


def current_platform() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    raise CameraConfigError(f"Unsupported platform '{sys.platform}'.")


def _normalize_platform(os_name: str | None) -> str:
    platform = (os_name or current_platform()).lower()
    if platform not in ("windows", "linux"):
        raise CameraConfigError(
            f"Unsupported platform '{platform}'; expected 'windows' or 'linux'."
        )
    return platform


def camera_profile_names(
    name: str, directory: Path | str | None = None
) -> list[str]:
    data = load_camera(name, directory)
    return list(data["profiles"])


def get_camera_profile(
    camera_name: str,
    profile_name: str | None = None,
    os_name: str | None = None,
    directory: Path | str | None = None,
) -> dict[str, Any]:
    """Return a normalized camera profile for the requested or current OS."""
    path = camera_config_path(camera_name, directory)
    data = load_camera(camera_name, directory)
    platform = _normalize_platform(os_name)
    device = data["device"].get(platform)
    if not device:
        where = _relative_camera_path(path)
        raise CameraConfigError(
            f"{where} has no '{platform}' device entry for the current OS."
        )

    selected = (
        data["default_profile"]
        if profile_name is None or str(profile_name).strip() == ""
        else str(profile_name).strip()
    )
    if selected not in data["profiles"]:
        available = ", ".join(data["profiles"])
        where = _relative_camera_path(path)
        raise CameraConfigError(
            f"Profile '{selected}' is not defined for camera '{camera_name}' in "
            f"{where}; available profiles: {available}."
        )

    profile = data["profiles"][selected]
    capture = {
        "width": profile["capture"]["width"],
        "height": profile["capture"]["height"],
        "fallbacks": [
            {"width": item["width"], "height": item["height"]}
            for item in profile["capture"].get("fallbacks", [])
        ],
    }
    output = {
        "width": profile["output"]["width"],
        "height": profile["output"]["height"],
    }
    fps = profile["fps"]
    return {
        "camera": camera_name,
        "profile": selected,
        "platform": platform,
        "device": device,
        "capture": capture,
        "output": output,
        "fps": fps,
        "bitrate_kbps": profile["bitrate_kbps"],
        "gop": profile.get("gop", fps),
        "path": str(path),
    }


# ---------------------------------------------------------------------------
# CLI helpers used by shell wrappers


def _field_value(profile: dict[str, Any], field: str) -> str:
    if field == "device":
        return str(profile["device"])
    if field == "capture.width":
        return str(profile["capture"]["width"])
    if field == "capture.height":
        return str(profile["capture"]["height"])
    if field == "output.width":
        return str(profile["output"]["width"])
    if field == "output.height":
        return str(profile["output"]["height"])
    if field == "capture.fallbacks":
        return " ".join(
            f"{item['width']}x{item['height']}"
            for item in profile["capture"]["fallbacks"]
        )
    if field in ("fps", "bitrate_kbps", "gop", "profile", "camera", "platform"):
        return str(profile[field])
    raise CameraConfigError(f"Unknown camera profile field '{field}'.")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 4 and args[0] == "camera-get":
        _, camera, profile, field = args
        try:
            resolved = get_camera_profile(camera, profile)
            print(_field_value(resolved, field))
            return 0
        except ConfigError as exc:
            print(f"config: {exc}", file=sys.stderr)
            return 2
    print(
        "Usage: load.py camera-get CAMERA PROFILE FIELD\n"
        "PROFILE may be an empty string to use the camera default profile.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
