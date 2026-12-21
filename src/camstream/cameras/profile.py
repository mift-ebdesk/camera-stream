"""Camera profiles: legacy-compatible schema v1, built-ins, resolution."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from camstream.config.loader import ConfigError

SCHEMA_VERSION = 1
BUILTIN_NAMES = ("lr", "hd")

# Built-in profiles per docs/CONTRACT.md: usable without any camera JSON.
BUILTIN_PROFILES: dict[str, dict[str, Any]] = {
    "lr": {
        "capture": {"width": 640, "height": 480, "fallbacks": [{"width": 640, "height": 360}]},
        "output": {"width": 640, "height": 360},
        "fps": 30,
        "bitrate_kbps": 1000,
    },
    "hd": {
        "capture": {"width": 1280, "height": 720},
        "output": {"width": 1280, "height": 720},
        "fps": 30,
        "bitrate_kbps": 3000,
    },
}


@dataclass
class ResolvedProfile:
    """A concrete capture/encode configuration after all overrides."""

    name: str
    capture_width: int
    capture_height: int
    capture_fallbacks: list[tuple[int, int]]
    output_width: int
    output_height: int
    fps: int
    bitrate_kbps: int
    gop: int
    origin: str  # e.g. "builtin:hd" or "camera:thermal/hd"

    @property
    def output_size(self) -> str:
        return f"{self.output_width}x{self.output_height}"


def load_camera_profile(cameras_dir: Path | str, camera: str) -> dict[str, Any]:
    """Load ``<cameras_dir>/<camera>.json`` (legacy schema v1)."""
    path = Path(cameras_dir) / f"{camera}.json"
    if not path.is_file():
        raise ConfigError(
            f"camera profile not found: {path}\n"
            f"  generate one with: camstream cameras gen {camera}\n"
            f"  or run without it using built-in profiles: lr, hd"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {path}:\n  {exc}") from exc
    if data.get("schema_version") != SCHEMA_VERSION:
        raise ConfigError(
            f"{path}: unsupported schema_version {data.get('schema_version')!r} "
            f"(expected {SCHEMA_VERSION})"
        )
    if not isinstance(data.get("profiles"), dict) or not data["profiles"]:
        raise ConfigError(f"{path}: 'profiles' must be a non-empty table")
    return data


def resolve_profile(
    camera_profile: dict[str, Any] | None,
    profile_name: str | None,
    camera: str = "",
    bitrate_override: int | None = None,
    gop_override: int | None = None,
) -> ResolvedProfile:
    """Resolve a concrete profile, applying legacy override semantics.

    Without a camera JSON only built-ins (``lr``, ``hd``) are available; with
    one, ``default_profile`` applies when no name is given. ``--bitrate 0`` /
    ``--gop 0`` mean "follow the profile"; positive values override.
    """
    if camera_profile is None:
        name = profile_name or "hd"
        if name not in BUILTIN_PROFILES:
            raise ConfigError(
                f"profile {name!r} requires a camera profile JSON"
                + (f" for camera {camera!r}" if camera else "")
                + f"; built-ins without one: {', '.join(BUILTIN_NAMES)}"
            )
        raw = BUILTIN_PROFILES[name]
        origin = f"builtin:{name}"
    else:
        profiles = camera_profile["profiles"]
        name = profile_name or camera_profile.get("default_profile") or "hd"
        if name not in profiles:
            raise ConfigError(
                f"profile {name!r} not in camera profile "
                f"(available: {', '.join(sorted(profiles))})"
            )
        raw = profiles[name]
        origin = f"camera:{camera}/{name}" if camera else f"profile:{name}"

    capture = raw.get("capture", {})
    output = raw.get("output", capture)
    fps = int(raw.get("fps", 30))

    bitrate = int(raw.get("bitrate_kbps", 0))
    if bitrate_override is not None and bitrate_override > 0:
        bitrate = int(bitrate_override)
    if bitrate <= 0:
        raise ConfigError(
            f"profile {name!r} has no bitrate_kbps; set one in the profile "
            f"or pass --bitrate KBPS"
        )

    gop = int(raw.get("gop", fps))
    if gop_override is not None and gop_override > 0:
        gop = int(gop_override)
    if gop_override == 0 or gop <= 0:
        gop = fps  # 0 = follow fps (CONTRACT)

    fallbacks = [
        (int(f["width"]), int(f["height"]))
        for f in capture.get("fallbacks", [])
    ]

    return ResolvedProfile(
        name=name,
        capture_width=int(capture.get("width", output.get("width", 1280))),
        capture_height=int(capture.get("height", output.get("height", 720))),
        capture_fallbacks=fallbacks,
        output_width=int(output.get("width", 1280)),
        output_height=int(output.get("height", 720)),
        fps=fps,
        bitrate_kbps=bitrate,
        gop=gop,
        origin=origin,
    )


def generate_profile(
    camera: str,
    device_by_os: dict[str, str],
    modes: list[dict[str, Any]],
    out_path: Path | str,
) -> dict[str, Any]:
    """Build a schema-v1 profile JSON from probed modes and write it.

    ``modes``: ``[{"width": W, "height": H, "fps": max_fps}, ...]`` from
    ``cameras.probe``. ``max`` profile = largest probed mode with an estimated
    bitrate (0.1 bit per pixel per frame); ``custom`` starts as a copy of
    ``hd`` for hand-editing.
    """
    if not modes:
        raise ConfigError(
            f"no probed modes for camera {camera!r}; probe failed or is "
            f"unsupported on this OS — profiles not written"
        )

    def estimate(w: int, h: int, fps: float) -> int:
        return int(round(w * h * fps * 0.1 / 1000))

    best = max(modes, key=lambda m: m["width"] * m["height"])
    hd = {
        "capture": {"width": 1280, "height": 720},
        "output": {"width": 1280, "height": 720},
        "fps": 30,
        "bitrate_kbps": 3000,
    }
    profile: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "device": dict(device_by_os),
        "default_profile": "hd",
        "profiles": {
            "lr": {
                "capture": {"width": 640, "height": 480, "fallbacks": [{"width": 640, "height": 360}]},
                "output": {"width": 640, "height": 360},
                "fps": 30,
                "bitrate_kbps": 1000,
            },
            "hd": hd,
            "max": {
                "capture": {"width": best["width"], "height": best["height"]},
                "output": {"width": best["width"], "height": best["height"]},
                "fps": int(round(best["fps"])) or 30,
                "bitrate_kbps": estimate(best["width"], best["height"], best["fps"]),
            },
            "custom": dict(hd),
        },
    }
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    return profile
