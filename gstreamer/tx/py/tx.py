#!/usr/bin/env python3
"""GStreamer TX engine entry point."""

from __future__ import annotations

import argparse
import signal
import sys
from typing import Any

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst

from core.config import (
    DEFAULT_CONTROL_PORT,
    DEFAULT_ENCODER,
    DEFAULT_GO2_ADDRESS,
    DEFAULT_GO2_LATENCY_MS,
    DEFAULT_GO2_SOURCE_PORT,
    DEFAULT_PORT,
    ENCODER_CHOICES,
    TxConfigError,
    resolve_destination,
    resolve_go2_config,
    resolve_output_plans,
    resolve_thermal_config,
    resolve_token,
)
from core.pipeline import build_description
from core.state import KNOWN_SOURCE_IDS, TxState
from control.protocol import SOURCE_IDS
from control.server import ControlServer
from sources.fake import FakeSource
from sources.rtp_h264 import Go2RtpSource
from sources.v4l2 import ThermalSource


def _log(message: str) -> None:
    print(message, flush=True)


def _validate_port(parser: argparse.ArgumentParser, flag: str, value: int) -> None:
    if not 1 <= value <= 65535:
        parser.error(f"{flag} must be between 1 and 65535.")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "GStreamer MPEG-TS/UDP transmitter for the go2 (RTP/H.264) and "
            "thermal (V4L2) sources."
        )
    )
    parser.add_argument(
        "--dest",
        action="append",
        default=[],
        help="Unicast destination IP[:PORT]; repeatable or comma-separated.",
    )
    parser.add_argument("--broadcast", action="store_true")
    parser.add_argument("--broadcast-address", default=None)
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help="go2 output UDP port."
    )
    parser.add_argument(
        "--thermal-port",
        type=int,
        default=None,
        help="thermal output UDP port (default: --port + 1).",
    )
    parser.add_argument(
        "--control-port",
        type=int,
        default=DEFAULT_CONTROL_PORT,
        help="TCP control port.",
    )
    parser.add_argument(
        "--camera",
        default=None,
        help="Thermal camera template name from templates/camera.",
    )
    parser.add_argument("--profile", default=None)
    parser.add_argument(
        "--bitrate",
        type=int,
        default=0,
        help="Thermal bitrate override in kbps; 0 follows the profile.",
    )
    parser.add_argument(
        "--gop",
        type=int,
        default=0,
        help="Thermal GOP override; 0 follows the profile/fps.",
    )
    parser.add_argument(
        "--thermal-encoder",
        choices=ENCODER_CHOICES,
        default=DEFAULT_ENCODER,
        help="Thermal H.264 encoder selection.",
    )
    parser.add_argument("--go2-address", default=DEFAULT_GO2_ADDRESS)
    parser.add_argument(
        "--go2-source-port", type=int, default=DEFAULT_GO2_SOURCE_PORT
    )
    parser.add_argument("--go2-interface", default=None)
    parser.add_argument(
        "--go2-latency-ms", type=int, default=DEFAULT_GO2_LATENCY_MS
    )
    parser.add_argument(
        "--idle-timeout",
        type=float,
        default=5.0,
        help="Seconds to keep streams after the controller disconnects.",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="Optional control token (literal or credential key).",
    )
    parser.add_argument(
        "--fake-sources",
        default="",
        help=(
            "Testing only: comma-separated source ids (go2, thermal) replaced "
            "with videotestsrc."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the plan without opening cameras, sockets, or control port.",
    )
    return parser


def _format_targets(plan: Any) -> str:
    if plan.broadcast:
        host, port = plan.targets[0]
        return f"broadcast {host}:{port}"
    return ",".join(f"{host}:{port}" for host, port in plan.targets)


def _install_signal_handlers(loop: GLib.MainLoop) -> None:
    def _quit(*_args: Any) -> bool:
        loop.quit()
        return False

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            if hasattr(GLib, "unix_signal_add"):
                GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, _quit)
            else:
                signal.signal(sig, lambda *_a: loop.quit())
        except Exception:
            signal.signal(sig, lambda *_a: loop.quit())


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    _validate_port(parser, "--port", args.port)
    thermal_port = (
        args.thermal_port if args.thermal_port is not None else args.port + 1
    )
    _validate_port(parser, "--thermal-port", thermal_port)
    _validate_port(parser, "--control-port", args.control_port)
    if thermal_port == args.port:
        parser.error("--thermal-port must differ from --port.")
    if args.control_port in (args.port, thermal_port):
        parser.error("--control-port must differ from the video ports.")
    _validate_port(parser, "--go2-source-port", args.go2_source_port)
    if args.idle_timeout < 0:
        parser.error("--idle-timeout must be zero or positive.")
    if args.bitrate < 0:
        parser.error("--bitrate must be 0 (follow profile) or positive.")
    if args.gop < 0:
        parser.error("--gop must be 0 (follow profile/fps) or positive.")

    fake_ids: set[str] = set()
    for part in str(args.fake_sources).split(","):
        part = part.strip()
        if part:
            fake_ids.add(part)
    unknown_fake = sorted(fake_ids - set(SOURCE_IDS))
    if unknown_fake:
        parser.error(
            f"Unknown --fake-sources value(s): {', '.join(unknown_fake)}."
        )

    try:
        destination = resolve_destination(
            args.dest, args.broadcast, args.broadcast_address, args.port
        )
        go2_config = resolve_go2_config(
            args.go2_address,
            args.go2_source_port,
            args.go2_interface,
            args.go2_latency_ms,
        )
        thermal_config = resolve_thermal_config(
            args.camera,
            args.profile,
            args.bitrate,
            args.gop,
            args.thermal_encoder,
        )
        token = resolve_token(args.token)
        go2_output, thermal_output = resolve_output_plans(
            destination, args.port, thermal_port
        )
    except TxConfigError as exc:
        parser.error(str(exc))

    Gst.init(None)

    sources: dict[str, Any] = {}
    outputs: dict[str, Any] = {}
    unavailable: dict[str, str] = {}

    if "go2" in fake_ids:
        try:
            sources["go2"] = FakeSource("go2")
        except Exception as exc:
            parser.error(str(exc))
    else:
        sources["go2"] = Go2RtpSource(go2_config)
    outputs["go2"] = go2_output

    if "thermal" in fake_ids:
        try:
            sources["thermal"] = FakeSource("thermal")
        except Exception as exc:
            parser.error(str(exc))
        outputs["thermal"] = thermal_output
    elif thermal_config is not None:
        try:
            sources["thermal"] = ThermalSource(thermal_config)
        except Exception as exc:
            parser.error(str(exc))
        outputs["thermal"] = thermal_output
    else:
        unavailable["thermal"] = (
            "thermal source is not configured; pass --camera NAME"
        )

    if thermal_config is not None and not destination.broadcast:
        total_kbps = thermal_config.bitrate_kbps * len(destination.endpoints)
        if total_kbps > 24000:
            print(
                f"Warning: total thermal bitrate {total_kbps} kbps exceeds "
                "24 Mbps; expect packet loss.",
                file=sys.stderr,
            )

    if args.dry_run:
        print(
            f"state=idle control=tcp:{args.control_port} "
            f"idle_timeout={args.idle_timeout:g}"
        )
        for sid in KNOWN_SOURCE_IDS:
            if sid in sources:
                print(
                    f"{sid}: port={outputs[sid].port} "
                    f"targets={_format_targets(outputs[sid])} "
                    f"pipeline={build_description(sources[sid], outputs[sid])}"
                )
            else:
                print(
                    f"{sid}: unavailable ({unavailable.get(sid, 'not configured')})"
                )
        return 0

    state = TxState(
        sources,
        outputs,
        grace_seconds=args.idle_timeout,
        unavailable=unavailable,
        log=_log,
    )
    server = ControlServer(
        state,
        port=args.control_port,
        token=token,
        grace_seconds=args.idle_timeout,
        log=_log,
    )
    try:
        server.start()
    except OSError as exc:
        print(
            f"Failed to bind control port tcp://{server.host}:{server.port}: {exc}",
            file=sys.stderr,
        )
        state.shutdown()
        return 2

    _log(
        f"[tx] started in IDLE; configured sources: "
        f"{', '.join(state.configured) or 'none'}"
    )

    loop = GLib.MainLoop()
    _install_signal_handlers(loop)

    def _poll() -> bool:
        events = state.poll()
        if events:
            server.send_events(events)
        return True

    GLib.timeout_add(200, _poll)
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        state.shutdown()
        _log("[tx] stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
