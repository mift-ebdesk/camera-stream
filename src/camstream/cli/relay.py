"""`camstream relay` — build the relay spec, print plans, forward (M2)."""

from __future__ import annotations

import argparse

from camstream.cli.stubs import StubCommand
from camstream.config.loader import CamStreamEnv, load_config
from camstream.spec import build_relay_spec, format_relay_plan


def cmd_relay(args: argparse.Namespace) -> int:
    cfg, config_path = load_config(args.config)
    env = CamStreamEnv()
    spec = build_relay_spec(args, cfg, env, config_path)
    print(format_relay_plan(spec))
    if args.dry_run:
        return 0

    raise StubCommand(
        "the relay forwarder lands in M2 — see tasks/m2-ffmpeg-engine.md; "
        "use --dry-run meanwhile"
    )
