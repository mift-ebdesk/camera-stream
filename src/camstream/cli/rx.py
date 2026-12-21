"""`camstream rx` — build the RX spec, print plans, dispatch to engines (M2)."""

from __future__ import annotations

import argparse

from camstream.cameras import default_cameras_dir
from camstream.cli.stubs import StubCommand
from camstream.cli.tx import _source_catalog
from camstream.config.loader import CamStreamEnv, load_config
from camstream.spec import build_rx_spec, format_rx_plan


def cmd_rx(args: argparse.Namespace) -> int:
    cfg, config_path = load_config(args.config)
    env = CamStreamEnv()

    if args.list_sources:
        if not args.listen:
            raise StubCommand(
                "--list-sources against a live TX needs the control client "
                "(M3, tasks/m3-gstreamer-control.md); try --listen --list-sources "
                "for the local registry view"
            )
        print(_source_catalog(cfg, default_cameras_dir()))
        return 0

    spec = build_rx_spec(args, cfg, env, config_path)
    print(format_rx_plan(spec))
    if args.dry_run:
        return 0

    raise StubCommand(
        "rx engine lands in M2 (ffmpeg) and M3 (gstreamer) — "
        "see tasks/m2-ffmpeg-engine.md; use --dry-run meanwhile"
    )
