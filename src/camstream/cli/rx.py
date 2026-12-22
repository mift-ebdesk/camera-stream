"""`camstream rx` — build the RX spec, print plans, receive via engines."""

from __future__ import annotations

import argparse
import shlex

from camstream.cameras import default_cameras_dir
from camstream.cli.run import run_streaming
from camstream.cli.stubs import StubCommand
from camstream.cli.tx import _source_catalog
from camstream.config.loader import CamStreamEnv, load_config
from camstream.engines import engine_for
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
        if args.print_argv:
            engine = engine_for(spec.engine)
            try:
                processes = engine.describe_rx_argv(spec)
            except NotImplementedError as exc:
                raise StubCommand(str(exc)) from None
            for name, argv in processes:
                print(f"{name}: " + " ".join(shlex.quote(part) for part in argv))
        return 0

    engine = engine_for(spec.engine)
    try:
        handle = engine.build_rx(spec)
    except NotImplementedError as exc:
        raise StubCommand(str(exc)) from None
    return run_streaming("rx", handle)
