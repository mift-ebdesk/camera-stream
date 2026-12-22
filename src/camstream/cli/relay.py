"""`camstream relay` — engine-free MPEG-TS/UDP forwarder."""

from __future__ import annotations

import argparse
import time

from camstream.config.loader import CamStreamEnv, load_config
from camstream.runtime import RelayForwarder
from camstream.spec import build_relay_spec, format_relay_plan
from camstream.ui.dashboard import make_dashboard


def cmd_relay(args: argparse.Namespace) -> int:
    cfg, config_path = load_config(args.config)
    env = CamStreamEnv()
    spec = build_relay_spec(args, cfg, env, config_path)
    print(format_relay_plan(spec, dry_run=args.dry_run))
    if args.dry_run:
        return 0

    destinations = [
        (dest.ip, dest.port if dest.port is not None else spec.listen_port)
        for dest in spec.destinations
    ]
    forwarder = RelayForwarder(
        source_ip=spec.source_ip,
        source_port=spec.source_port,
        destinations=destinations,
        bind=spec.bind,
        listen_port=spec.listen_port,
        preview_port=spec.preview_port,
        broadcast=spec.broadcast,
    )
    forwarder.start()
    print("relay: forwarding — press Ctrl+C to stop")
    dashboard = make_dashboard(
        "relay",
        ["received", "forwarded", "dropped_inv", "dropped_loop", "bytes"],
        no_ui=getattr(args, "no_ui", False),
    )
    try:
        with dashboard:
            while True:
                time.sleep(0.5)
                stats = forwarder.status()
                dashboard.render(
                    [[
                        stats["received"],
                        stats["forwarded"],
                        stats["dropped_invalid"],
                        stats["dropped_loop"],
                        stats["bytes"],
                    ]]
                )
    except KeyboardInterrupt:
        print("\nrelay: stopping...")
    finally:
        forwarder.stop()

    stats = forwarder.status()
    print(
        f"relay: received={stats['received']} forwarded={stats['forwarded']} "
        f"dropped_invalid={stats['dropped_invalid']} "
        f"dropped_loop={stats['dropped_loop']} bytes={stats['bytes']} "
        f"send_errors={stats['send_errors']}"
    )
    return 0
