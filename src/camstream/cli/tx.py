"""`camstream tx` — build the TX spec, print plans, stream via engines.

Interactive mode (default): control server waits for an RX `select`.
Static mode (`--no-control` or config tx.mode=static): stream immediately.
"""

from __future__ import annotations

import argparse
import shlex
import time

from camstream.cameras import default_cameras_dir, enumerate_cameras
from camstream.cli.run import run_streaming
from camstream.config.loader import CamStreamEnv, load_config
from camstream.control import ControlServer
from camstream.engines import engine_for
from camstream.runtime.tx_runtime import TxRuntime
from camstream.spec import build_tx_spec, format_tx_plan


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


def _print_argv_lines(engine, describe_result) -> None:
    for name, argv in describe_result:
        # engine gst: argv is a launch string (print as-is); engine ffmpeg: a list
        if isinstance(argv, str):
            text = argv
        else:
            text = " ".join(shlex.quote(part) for part in argv)
        print(f"{name}: {text}")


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

    print(format_tx_plan(spec, dry_run=args.dry_run))
    engine = engine_for(spec.engine)

    if args.dry_run:
        if args.print_argv:
            _print_argv_lines(engine, engine.describe_tx_argv(spec))
        return 0

    if spec.mode == "static":
        handle = engine.build_tx(spec)
        return run_streaming("tx", handle, no_ui=getattr(args, "no_ui", False))

    # interactive: idle + control server
    runtime = TxRuntime(
        engine,
        spec.sources,
        spec.resolved_profiles,
        spec.port_map,
        spec.destinations,
        spec.broadcast,
    )
    server = ControlServer(
        "0.0.0.0",
        spec.control_port,
        runtime,
        token=spec.token,
        idle_timeout=spec.idle_timeout,
    )
    server.start()
    print(
        f"tx: idle — waiting for a receiver on control :{spec.control_port} "
        f"(Ctrl+C to quit)"
    )
    try:
        while True:
            time.sleep(2)
    except KeyboardInterrupt:
        print("\ntx: stopping...")
    finally:
        server.stop()
        runtime.stop_all()
        per_source = runtime.per_source_status()
        if per_source:
            print("  final source status: " + ", ".join(
                f"{sid}={state}" for sid, state in sorted(per_source.items())
            ))
    return 0
