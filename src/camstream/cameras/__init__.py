"""Camera registry: enumeration, probing, profile generation.

Public API:

    enumerate_cameras()      -> list[CameraInfo]
    probe_device(device)     -> list[Mode]
    load_camera_profile(dir, name)      -> dict   (schema v1 JSON)
    resolve_profile(...)     -> ResolvedProfile
    generate_profile(...)    -> dict   (writes config/cameras/<NAME>.json)

Built-in profiles (``lr``, ``hd``) work without any camera JSON, matching the
legacy behavior described in docs/CONTRACT.md.
"""

from pathlib import Path

from .probe import CameraInfo, Mode, enumerate_cameras, probe_device
from .profile import (
    BUILTIN_NAMES,
    BUILTIN_PROFILES,
    ResolvedProfile,
    generate_profile,
    load_camera_profile,
    resolve_profile,
)


def default_cameras_dir() -> Path:
    return Path.cwd() / "config" / "cameras"


__all__ = [
    "BUILTIN_NAMES",
    "BUILTIN_PROFILES",
    "CameraInfo",
    "Mode",
    "ResolvedProfile",
    "default_cameras_dir",
    "enumerate_cameras",
    "generate_profile",
    "load_camera_profile",
    "probe_device",
    "resolve_profile",
]
