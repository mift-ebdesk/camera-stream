"""`camstream tx` — build the TX spec, print plans, dispatch to engines (M2)."""

from __future__ import annotations

import argparse

from camstream.cameras import default_cameras_dir, enumerate_cameras
from camstream.config.loader import CamStreamEnv, load_config
from camstream.spec import build_tx_spec, format_tx_plan
from camstream.cli.stubs import StubCommand


def _source_catalog(cfg: dict, cameras_dir) -> str:
    lines = ["available sources:"]
    sources = cfg.get("sources", {})
    if sources:
        for sid, raw in sorted(sources.items()):
            detail = {k: v for k, v in raw.items() if k != "type"}
            lines.append(f"  {sid:<14} {raw.get('type'):<5} {detail}")
    else:
        lines.append("  (none defined in config [sources.*])")
    cameras = enumerate_cameras()
    if cameras:
        lines.append("detected cameras:")
        for cam in cameras:
            lines.append(f"  {cam.id:<14} {cam.device}  ({cam.name})")
    else:
        lines.append("detected cameras: (none found on this host)")
    lines.append("ad-hoc forms: v4l2:DEVICE   rtp:ADDR[:PORT]   test:NAME")
    lines.append("built-in v4l2 profiles (no camera JSON needed): lr, hd")
    return "\n".join(lines)


def cmd_tx(args: argparse.Namespace) -> int:
    cfg, config_path = load_config(args.config)
    env = CamStreamEnv()

    if args.list_sources:
        print(_source_catalog(cfg, default_cameras_dir()))
        return 0

    spec = build_tx_spec(args, cfg, env, default_cameras_dir(), config_path)

    if args.print_port_map:
        print(" ".join(f"{k}={v}" for k, v in sorted(spec.port_map.items())))
        if not args.dry_run:
            return 0

    print(format_tx_plan(spec))
    if args.dry_run:
        return 0

    raise StubCommand(
        "tx engines land in M2 (ffmpeg) and M3 (gstreamer) — "
        "see tasks/m2-ffmpeg-engine.md; use --dry-run meanwhile"
    )
