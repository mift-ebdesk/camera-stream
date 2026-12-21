"""`camstream cameras` — list / probe / gen / show camera profiles."""

from __future__ import annotations

import argparse
import json

from camstream.cameras import (
    default_cameras_dir,
    enumerate_cameras,
    load_camera_profile,
    probe_device,
)
from camstream.cameras.profile import generate_profile


def cmd_cameras(args: argparse.Namespace) -> int:
    action = args.cameras_command
    if action == "list":
        return _list()
    if action == "probe":
        return _probe(args.device)
    if action == "gen":
        return _gen(args.name, args.device)
    if action == "show":
        return _show(args.name)
    raise AssertionError(f"unknown cameras action {action!r}")


def _list() -> int:
    cameras = enumerate_cameras()
    if not cameras:
        print(
            "no capture devices found.\n"
            "  Linux: install v4l-utils for richer enumeration (v4l2-ctl), or\n"
            "  check that a camera is attached."
        )
        return 0
    print(f"{'id':<28} {'device':<30} name")
    for cam in cameras:
        print(f"{cam.id:<28} {cam.device:<30} {cam.name}")
    return 0


def _probe(device: str) -> int:
    modes = probe_device(device)
    if not modes:
        print(
            f"no modes probed for {device}.\n"
            "  Linux: ensure v4l-utils is installed (v4l2-ctl) and the device exists."
        )
        return 1
    print(f"{'resolution':<14} max fps")
    for mode in modes:
        print(f"{mode.width}x{mode.height:<9} {mode.fps:g}")
    return 0


def _gen(name: str, device: str | None) -> int:
    cameras_dir = default_cameras_dir()
    if device is None:
        cameras = enumerate_cameras()
        if not cameras:
            print(
                "no camera detected to probe; pass --device PATH "
                "(see: camstream cameras list)"
            )
            return 1
        device = cameras[0].device
        print(f"probing first detected device: {device}")
    modes = probe_device(device)
    profile = generate_profile(
        name,
        {"linux": device},
        [{"width": m.width, "height": m.height, "fps": m.fps} for m in modes],
        cameras_dir / f"{name}.json",
    )
    max_p = profile["profiles"]["max"]
    print(f"written: {cameras_dir / (name + '.json')}")
    print(
        f"  max profile from probe: {max_p['capture']['width']}x"
        f"{max_p['capture']['height']}@{max_p['fps']} "
        f"~{max_p['bitrate_kbps']} kbps (estimated)"
    )
    print("  adjust lr/hd/max/custom by hand as needed; default_profile = hd")
    return 0


def _show(name: str) -> int:
    profile = load_camera_profile(default_cameras_dir(), name)
    print(json.dumps(profile, indent=2))
    return 0
