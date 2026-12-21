#!/usr/bin/env python3
"""GStreamer RX with TX source selection over the TCP control channel."""

from __future__ import annotations

import argparse
import select
import signal
import sys
import time
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst

from control.client import ControlClient
from control.protocol import ControlError
from core.config import (
    DEFAULT_CONTROL_PORT,
    DEFAULT_GO2_PORT,
    DEFAULT_THERMAL_PORT,
    RxConfigError,
    resolve_host,
    resolve_token,
    validate_port,
)
from core.state import ReceiveRuntime

SOURCE_PORTS = {"go2": DEFAULT_GO2_PORT, "thermal": DEFAULT_THERMAL_PORT}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Receive selected GStreamer TX streams.")
    parser.add_argument("--tx-host", default=None, help="TX address or credential key (default: TX_HOST).")
    parser.add_argument("--control-port", type=int, default=DEFAULT_CONTROL_PORT)
    parser.add_argument("--bind", default="0.0.0.0", help="Local UDP bind address.")
    parser.add_argument("--go2-port", type=int, default=DEFAULT_GO2_PORT)
    parser.add_argument("--thermal-port", type=int, default=DEFAULT_THERMAL_PORT)
    parser.add_argument("--source", choices=("go2", "thermal", "both"), help="Select without an interactive prompt.")
    parser.add_argument("--list-sources", action="store_true", help="List TX-configured sources and exit.")
    parser.add_argument("--token", default=None, help="Optional TX control token or credential key.")
    parser.add_argument("--headless", action="store_true", help="Decode without opening video windows.")
    parser.add_argument("--record", metavar="PATH", help="Record H.264 to MP4 without re-encoding. Use {source} for both streams.")
    return parser


def choose_sources(available: list[str], requested: str | None) -> list[str]:
    if requested:
        selected = list(available) if requested == "both" else [requested]
        missing = [source for source in selected if source not in available]
        if missing:
            raise ControlError(f"TX does not have requested source(s): {', '.join(missing)}")
        return selected
    if not sys.stdin.isatty():
        raise ControlError("interactive selection requires a terminal; pass --source go2, thermal, or both")
    print("Configured TX sources:")
    for index, source in enumerate(available, 1):
        print(f"  {index}. {source}")
    options = {"go2": ["go2"], "thermal": ["thermal"], "both": [s for s in ("go2", "thermal") if s in available]}
    valid = [key for key, value in options.items() if value]
    while True:
        answer = input(f"Choose source ({'/'.join(valid)}): ").strip().lower()
        if answer in options and options[answer]:
            return options[answer]
        print(f"Choose one of: {', '.join(valid)}")


def record_path(pattern: str | None, source: str, both: bool) -> str | None:
    if pattern is None:
        return None
    if both and "{source}" not in pattern:
        raise ControlError("--record used with both sources must include {source} in the path")
    path = Path(pattern.format(source=source))
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(path)


def _wait_for_selection(client: ControlClient, selected: list[str], timeout: float = 15.0) -> dict[str, Any]:
    client.send({"cmd": "select", "sources": selected})
    deadline = time.monotonic() + timeout
    errors: list[str] = []
    while time.monotonic() < deadline:
        event = client.receive(max(0.01, deadline - time.monotonic()))
        if event.get("event") == "error":
            errors.append(f"{event.get('source', '')} {event.get('code')}: {event.get('message')}")
        elif event.get("event") == "status":
            return {"status": event, "errors": errors}
    raise ControlError("timed out waiting for TX selection status")


def _select_sources(client: ControlClient, args: argparse.Namespace) -> tuple[list[str], dict[str, Any]]:
    ready = client.connect()
    if ready.get("event") != "ready":
        raise ControlError(f"unexpected TX response: {ready}")
    if args.token:
        client.send({"cmd": "hello", "token": args.token})
        ready = client.wait_event({"ready"}, 5.0)
    available = ready.get("sources")
    if not isinstance(available, list) or not all(isinstance(item, str) for item in available):
        raise ControlError("TX ready event has an invalid sources list")
    if args.list_sources:
        print("TX sources: " + (", ".join(available) if available else "none"))
        return [], {"status": {}}
    selected = choose_sources(available, args.source)
    result = _wait_for_selection(client, selected)
    return selected, result


def run(args: argparse.Namespace) -> int:
    try:
        host = resolve_host(args.tx_host)
        control_port = validate_port(args.control_port, "--control-port")
        ports = {
            "go2": validate_port(args.go2_port, "--go2-port"),
            "thermal": validate_port(args.thermal_port, "--thermal-port"),
        }
        token = resolve_token(args.token)
    except RxConfigError as exc:
        print(f"rx: {exc}", file=sys.stderr)
        return 2

    Gst.init(None)
    client = ControlClient(host, control_port)
    runtimes: dict[str, ReceiveRuntime] = {}
    should_stop = False
    owns_selection = False
    try:
        selected, result = _select_sources(client, argparse.Namespace(**{**vars(args), "token": token}))
        if args.list_sources:
            return 0
        owns_selection = True
        status = result["status"]
        for message in result["errors"]:
            print(f"[rx] TX error: {message}", file=sys.stderr)
        active = status.get("active", [])
        for source in selected:
            if source not in active:
                info = status.get("streams", {}).get(source, {})
                message = info.get("error") or info.get("message") or "TX did not activate source"
                print(f"[rx] {source} unavailable: {message}", file=sys.stderr)
                continue
            path = record_path(args.record, source, len(selected) > 1)
            runtimes[source] = ReceiveRuntime(source, args.bind, ports[source], args.headless, path)
            print(f"[rx] receiving {source} from udp://{args.bind}:{ports[source]}")
        if not runtimes:
            return 2

        print("[rx] press q or ESC in this terminal, or Ctrl+C, to stop")
        while not should_stop:
            control_event = client.poll_event()
            if control_event and control_event.get("event") == "error":
                print(
                    f"[rx] TX error {control_event.get('code')}: "
                    f"{control_event.get('message', 'no details')}",
                    file=sys.stderr,
                )
                if control_event.get("code") == "source_error":
                    failed = control_event.get("source")
                    runtime = runtimes.pop(failed, None)
                    if runtime:
                        runtime.stop()
            for source, runtime in list(runtimes.items()):
                kind, detail = runtime.poll()
                if kind:
                    print(f"[rx] {source} {kind}: {detail}", file=sys.stderr)
                    runtime.stop()
                    del runtimes[source]
                elif args.headless and time.monotonic() - runtime.last_report >= 1.0:
                    print(runtime.stats(), flush=True)
                    runtime.last_report = time.monotonic()
            if sys.stdin.isatty():
                readable, _, _ = select.select([sys.stdin], [], [], 0.1)
                if readable:
                    key = sys.stdin.read(1)
                    should_stop = key in ("q", "Q", "\x1b")
            else:
                time.sleep(0.1)
            if not runtimes:
                break
        return 0
    except (ControlError, OSError, RuntimeError) as exc:
        print(f"rx: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 0
    finally:
        for runtime in runtimes.values():
            runtime.stop()
        try:
            if owns_selection:
                client.send({"cmd": "stop"})
        except ControlError:
            pass
        client.close()


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
