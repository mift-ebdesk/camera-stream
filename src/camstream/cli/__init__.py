"""Command-line interface: one binary, many roles.

Layout: ``camstream <tx|rx|relay|doctor|cameras|speedtest|udpcheck> [flags]``.
Role commands share global flags (--config, --engine, --dry-run) and follow
the surface defined in ARCHITECTURE section 10. UX verbs (setup/start/stop/
status) arrive in M5.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import traceback
from typing import Callable

from camstream import __version__
from camstream.config.loader import ConfigError
from camstream.contract import ContractError
from camstream.engines.base import EngineUnavailable

from .cameras import cmd_cameras
from .doctor import cmd_doctor
from .relay import cmd_relay
from .rx import cmd_rx
from .tx import cmd_tx
from .verbs import cmd_setup, cmd_start, cmd_status, cmd_stop
from camstream.tools.speedtest import run as run_speedtest
from camstream.tools.udpcheck import run as run_udpcheck

DISPATCH: dict[str, Callable[[argparse.Namespace], int]] = {
    "tx": cmd_tx,
    "rx": cmd_rx,
    "relay": cmd_relay,
    "doctor": cmd_doctor,
    "cameras": cmd_cameras,
    "speedtest": run_speedtest,
    "udpcheck": run_udpcheck,
    "setup": cmd_setup,
    "start": cmd_start,
    "status": cmd_status,
    "stop": cmd_stop,
}


def _add_global_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--config",
        help="config file path (default: ./config/camera-stream.toml or $CAMSTREAM_CONFIG)",
    )
    parser.add_argument(
        "--engine",
        choices=("auto", "gst", "ffmpeg"),
        default="auto",
        help="engine selection (auto = gst when usable, else ffmpeg)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the resolved plan (sources, ports, destinations) and exit",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="show full tracebacks on errors (also CAMSTREAM_DEBUG=1)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="info-level logging (engine stderr lines, relay stats)",
    )
    parser.add_argument(
        "--no-ui",
        action="store_true",
        help="disable the live dashboard (plain 1/s lines; also automatic when output is redirected)",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="assume yes for prompts (non-interactive runs)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="camstream",
        description=(
            "camera-stream: MPEG-TS/UDP camera video link. "
            "One program for tx, rx and relay roles over any transparent IP link."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"camstream {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    common = argparse.ArgumentParser(add_help=False)
    _add_global_options(common)

    # --- tx -----------------------------------------------------------------
    tx = subparsers.add_parser(
        "tx", parents=[common], help="transmit selected sources as MPEG-TS/UDP"
    )
    tx.add_argument("--source", action="append", metavar="ID[,ID]",
                    help="source ids (config) or ad-hoc: v4l2:DEVICE, rtp:ADDR[:PORT], test:NAME")
    tx.add_argument("--all", action="store_true", help="stream all configured sources")
    tx.add_argument("--camera", metavar="NAME",
                    help="single v4l2 camera shortcut (config/cameras/NAME.json)")
    tx.add_argument("--list-sources", action="store_true",
                    help="list available sources and exit")
    tx.add_argument("--fake-sources", action="append", metavar="ID[,ID]",
                    help="replace named sources with test sources (hardware-free verification)")
    tx.add_argument("--no-control", action="store_true",
                    help="static mode: start streaming immediately, no control server")
    tx.add_argument("--idle-timeout", type=float, metavar="SEC",
                    help="grace period after control loss (default 5)")
    tx.add_argument("--control-port", type=int, metavar="PORT",
                    help="control TCP port (default 1236)")
    tx.add_argument("--token", help="control auth token (literal or credential key)")
    tx.add_argument("--token-env", metavar="KEY",
                    help="control auth token from local.env key")
    tx.add_argument("--dest", action="append", metavar="IP[:PORT]",
                    help="unicast destination, repeatable/comma-separated (literal or credential key)")
    tx.add_argument("--broadcast", action="store_true",
                    help="send to a subnet broadcast address (exclusive with --dest)")
    tx.add_argument("--broadcast-address", metavar="IP",
                    help="broadcast address (or credential key BROADCAST_ADDRESS)")
    tx.add_argument("--profile", help="v4l2 profile override (lr|hd|max|custom)")
    tx.add_argument("--bitrate", type=int, metavar="KBPS",
                    help="v4l2 bitrate override; 0 follows the profile")
    tx.add_argument("--gop", type=int, metavar="N",
                    help="v4l2 GOP override; 0 follows fps")
    tx.add_argument("--encoder", choices=("auto", "x264enc", "nvv4l2h264enc", "libx264"),
                    help="v4l2 H.264 encoder override")
    tx.add_argument("--port", type=int, metavar="BASE",
                    help="media port map base (default 1234)")
    tx.add_argument("--source-port", action="append", metavar="ID=PORT",
                    help="explicit port for one source (repeatable)")
    tx.add_argument("--print-port-map", action="store_true",
                    help="print the resolved source->port map")
    tx.add_argument("--print-argv", action="store_true",
                    help="with --dry-run: print the exact argv each process would get")
    tx.add_argument("--preview", action="store_true",
                    help="local preview on the TX host (engine tee)")

    # --- rx -----------------------------------------------------------------
    rx = subparsers.add_parser(
        "rx", parents=[common], help="receive, display and/or record MPEG-TS/UDP streams"
    )
    rx.add_argument("--tx-host", metavar="HOST",
                    help="TX address for interactive mode (or credential key TX_HOST)")
    rx.add_argument("--listen", action="store_true",
                    help="static mode: bind UDP directly, no control channel")
    rx.add_argument("--control-port", type=int, metavar="PORT",
                    help="control TCP port (default 1236)")
    rx.add_argument("--token", help="control auth token (literal or credential key)")
    rx.add_argument("--token-env", metavar="KEY",
                    help="control auth token from local.env key")
    rx.add_argument("--source", action="append", metavar="ID[,ID]",
                    help="select sources without the interactive prompt")
    rx.add_argument("--list-sources", action="store_true",
                    help="list sources and exit")
    rx.add_argument("--bind", help="local UDP bind address (default 0.0.0.0)")
    rx.add_argument("--port", type=int, metavar="BASE",
                    help="media port map base for --listen (default 1234)")
    rx.add_argument("--source-port", action="append", metavar="ID=PORT",
                    help="explicit local port for one source (repeatable)")
    rx.add_argument("--headless", action="store_true",
                    help="no display windows; report per-source status instead")
    rx.add_argument("--record", nargs="?", const="{source}.mp4", metavar="TEMPLATE",
                    help="record MP4 stream-copy; {source} placeholder for multi-source")
    rx.add_argument("--record-dir", metavar="DIR",
                    help="record directory (or CAMSTREAM_RECORD_DIR)")
    rx.add_argument("--print-argv", action="store_true",
                    help="with --dry-run: print the exact argv each process would get")

    # --- relay --------------------------------------------------------------
    relay = subparsers.add_parser(
        "relay", parents=[common], help="forward MPEG-TS/UDP datagrams unchanged"
    )
    relay.add_argument("--source", required=True, metavar="HOST[:PORT]",
                       help="upstream MPEG-TS/UDP source (literal or credential key)")
    relay.add_argument("--dest", action="append", metavar="IP[:PORT]",
                       help="forward destination, repeatable (private/loopback IPv4 only)")
    relay.add_argument("--broadcast", action="store_true",
                       help="forward to broadcast address (exclusive with --dest)")
    relay.add_argument("--broadcast-address", metavar="IP",
                       help="broadcast address (or credential key BROADCAST_ADDRESS)")
    relay.add_argument("--bind", help="local bind address (default 0.0.0.0)")
    relay.add_argument("--port", type=int, metavar="PORT",
                       help="local listen port (default: source port)")
    relay.add_argument("--preview", nargs="?", const="1235", type=int, metavar="PORT",
                       help="forward a copy to a local port for ffplay preview")

    # --- tools ---------------------------------------------------------------
    doctor = subparsers.add_parser(
        "doctor", parents=[common], help="check engines, plugins, cameras and config health"
    )
    doctor.add_argument("--json", action="store_true", help="machine-readable output")
    doctor.add_argument(
        "--plan",
        action="store_true",
        help="print the fix commands without running them (what-if)",
    )
    doctor.add_argument(
        "--fix",
        action="store_true",
        help="apply the fixes (apt/winget/pip), then re-verify",
    )

    cameras = subparsers.add_parser(
        "cameras", parents=[common], help="enumerate, probe and generate camera profiles"
    )
    cameras_sub = cameras.add_subparsers(dest="cameras_command", required=True, metavar="ACTION")
    cameras_sub.add_parser("list", help="list detected capture devices")
    probe_p = cameras_sub.add_parser("probe", help="probe supported modes of a device")
    probe_p.add_argument("device", help="device path (Linux) or dshow name (Windows)")
    gen_p = cameras_sub.add_parser("gen", help="generate config/cameras/NAME.json")
    gen_p.add_argument("name", help="camera profile name")
    gen_p.add_argument("--device", help="device to probe (default: first enumerated)")
    show_p = cameras_sub.add_parser("show", help="show an existing camera profile")
    show_p.add_argument("name", help="camera profile name")

    speedtest = subparsers.add_parser(
        "speedtest", parents=[common], help="link throughput test (VDLT protocol)"
    )
    speedtest.add_argument(
        "speedtest_args",
        nargs=argparse.REMAINDER,
        metavar="TX|RX [--flags]",
        help="camstream speedtest tx --help lists the role flags",
    )

    udpcheck = subparsers.add_parser(
        "udpcheck", parents=[common], help="one-way UDP loss/throughput check"
    )
    udpcheck.add_argument(
        "udpcheck_args",
        nargs=argparse.REMAINDER,
        metavar="SEND|RECV [--flags]",
        help="camstream udpcheck send --help lists the role flags",
    )

    # --- verbs (friendly layer over config + runtime) -------------------------
    setup = subparsers.add_parser(
        "setup", parents=[common], help="guided device setup: writes config + local.env"
    )
    setup.add_argument("--role", choices=("tx", "rx", "relay"), help="device role")
    setup.add_argument("--sources", action="append", metavar="ID[,ID]",
                       help="tx default sources (ad-hoc forms or camera names)")
    setup.add_argument("--dest", metavar="IP",
                       help="peer address (written to local.env as RX_HOST/TX_HOST)")
    setup.add_argument("--max-mbps", type=float, help="link budget (default 24)")
    setup.add_argument("--mode", choices=("interactive", "static"),
                       help="tx start mode (default interactive)")
    setup.add_argument("--port", type=int, metavar="BASE",
                       help="media port map base (default 1234)")
    setup.add_argument("--control-port", type=int, metavar="PORT",
                       help="control TCP port (default 1236)")
    setup.add_argument("--force", action="store_true",
                       help="overwrite existing config/local.env values")

    start = subparsers.add_parser(
        "start", parents=[common], help="run the role from config (tx/rx/relay)"
    )

    status = subparsers.add_parser(
        "status", parents=[common], help="show local instance or remote TX state"
    )
    status.add_argument("--tx-host", metavar="HOST",
                        help="query a remote TX over control (viewer)")
    status.add_argument("--control-port", type=int, metavar="PORT")
    status.add_argument("--token")
    status.add_argument("--token-env", metavar="KEY")

    stop = subparsers.add_parser(
        "stop", parents=[common], help="stop the local instance or a remote TX"
    )
    stop.add_argument("--tx-host", metavar="HOST",
                      help="stop a remote TX over control")
    stop.add_argument("--control-port", type=int, metavar="PORT")
    stop.add_argument("--token")
    stop.add_argument("--token-env", metavar="KEY")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    level = logging.DEBUG if getattr(args, "debug", False) else (
        logging.INFO if getattr(args, "verbose", False) else logging.WARNING
    )
    logging.basicConfig(level=level, format="[%(levelname).1s %(name)s] %(message)s")
    try:
        handler = DISPATCH[args.command]
        return int(handler(args) or 0)
    except (ConfigError, ContractError, EngineUnavailable, NotImplementedError) as exc:
        if getattr(args, "debug", False) or os.environ.get("CAMSTREAM_DEBUG"):
            import platform

            print(
                f"camstream {__version__} | python {sys.version.split()[0]} | "
                f"{platform.platform()}",
                file=sys.stderr,
            )
            traceback.print_exc()
        print(f"camstream: error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("camstream: interrupted", file=sys.stderr)
        return 130
