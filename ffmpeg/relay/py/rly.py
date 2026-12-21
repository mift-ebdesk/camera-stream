#!/usr/bin/env python3
"""Forward MPEG-TS UDP datagrams from an allowed source to local destinations."""

import argparse
import importlib.util
import ipaddress
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Sequence


TS_PACKET_SIZE = 188
MAX_UDP_PAYLOAD = 65507


def _load_config():
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "tools" / "config" / "load.py"
        if candidate.is_file():
            spec = importlib.util.spec_from_file_location("config_load", candidate)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise RuntimeError("tools/config/load.py was not found.")


config = _load_config()


class RelayError(Exception):
    """An operational relay error that should be shown to the user."""


def parse_ipv4(
    value: str,
    label: str,
    allow_broadcast: bool = False,
    allow_unspecified: bool = False,
) -> str:
    try:
        address = ipaddress.IPv4Address(value)
    except ipaddress.AddressValueError as exc:
        raise ValueError(f"{label} harus berupa alamat IPv4: {value}") from exc

    if address.is_multicast or (address.is_unspecified and not allow_unspecified):
        raise ValueError(f"{label} tidak boleh multicast atau unspecified: {value}")

    if allow_broadcast and address == ipaddress.IPv4Address("255.255.255.255"):
        return str(address)

    if not (address.is_private or address.is_loopback):
        raise ValueError(f"{label} harus alamat privat atau loopback: {value}")

    return str(address)


def split_destinations(values: Sequence[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        result.extend(part.strip() for part in value.split(",") if part.strip())
    return result


def parse_endpoint(value: str, default_port: int) -> tuple[str, int]:
    if value.count(":") > 1:
        raise ValueError(f"Tujuan hanya mendukung IPv4, bukan IPv6: {value}")

    host, separator, port_text = value.rpartition(":")
    if not separator:
        host = value
        port = default_port
    else:
        if not host or not re.fullmatch(r"[0-9]+", port_text):
            raise ValueError(f"Tujuan harus berupa IP atau IP:PORT: {value}")
        port = int(port_text)

    host = parse_ipv4(host, "Alamat tujuan")
    if not 1 <= port <= 65535:
        raise ValueError(f"Port tujuan harus antara 1 dan 65535: {port}")
    return host, port


def is_mpegts_datagram(payload: bytes) -> bool:
    return (
        len(payload) >= TS_PACKET_SIZE
        and len(payload) % TS_PACKET_SIZE == 0
        and all(payload[offset] == 0x47 for offset in range(0, len(payload), TS_PACKET_SIZE))
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Teruskan paket MPEG-TS/UDP dari satu sumber yang diizinkan."
    )
    parser.add_argument("--bind", default="0.0.0.0", help="Alamat lokal untuk menerima input")
    parser.add_argument("--listen-port", type=int, default=1234, help="Port UDP input")
    parser.add_argument("--source", default=None, help="IP sumber TX yang diizinkan (default TX_HOST)")
    parser.add_argument(
        "--dest",
        action="append",
        default=[],
        metavar="IP[:PORT]",
        help="Tujuan unicast; bisa diulang atau dipisah koma",
    )
    parser.add_argument("--port", type=int, default=1234, help="Port default tujuan")
    parser.add_argument("--broadcast", action="store_true", help="Teruskan ke alamat broadcast")
    parser.add_argument(
        "--broadcast-address",
        default=None,
        help="Alamat broadcast IPv4 subnet; wajib bersama --broadcast",
    )
    parser.add_argument("--check", action="store_true", help="Tampilkan salinan stream di ffplay")
    parser.add_argument("--preview-port", type=int, default=1235, help="Port loopback untuk preview")
    parser.add_argument(
        "--duration",
        type=float,
        default=0,
        help="Lama relay dalam detik; 0 berjalan sampai Ctrl+C",
    )
    parser.add_argument("--dry-run", action="store_true", help="Cetak konfigurasi tanpa membuka socket")
    args = parser.parse_args(argv)

    try:
        bind_value = config.resolve_credential(args.bind)
        if not bind_value:
            raise ValueError("--bind must not be empty")
        args.bind = parse_ipv4(bind_value, "Alamat bind", allow_unspecified=True)
        source_value = args.source
        if source_value is None or str(source_value).strip() == "":
            source_value = config.resolve_credential("", "TX_HOST")
            if not source_value:
                raise ValueError("--source is required")
        else:
            source_value = config.resolve_credential(source_value)
        args.source = parse_ipv4(source_value, "Alamat sumber")
        for label, port in (
            ("Port input", args.listen_port),
            ("Port tujuan", args.port),
            ("Port preview", args.preview_port),
        ):
            if not 1 <= port <= 65535:
                raise ValueError(f"{label} harus antara 1 dan 65535: {port}")
        if args.duration < 0:
            raise ValueError("--duration tidak boleh negatif")

        raw_destinations = split_destinations(args.dest)
        if args.broadcast:
            if raw_destinations:
                raise ValueError("--broadcast tidak boleh digabung dengan --dest")
            broadcast_value = args.broadcast_address
            if broadcast_value is None:
                broadcast_value = config.resolve_credential("", "BROADCAST_ADDRESS")
            elif not str(broadcast_value).strip():
                raise ValueError("--broadcast-address must not be empty")
            else:
                broadcast_value = config.resolve_credential(broadcast_value)
            if not broadcast_value:
                raise ValueError("--broadcast-address is required with --broadcast")
            args.broadcast_address = parse_ipv4(
                broadcast_value, "Alamat broadcast", allow_broadcast=True
            )
            args.destinations = [(args.broadcast_address, args.port)]
        else:
            if args.broadcast_address is not None:
                if not str(args.broadcast_address).strip():
                    raise ValueError("--broadcast-address must not be empty")
                raise ValueError("--broadcast-address hanya boleh dipakai bersama --broadcast")
            if not raw_destinations:
                default_dest = config.resolve_credential("", "RX_HOST")
                if default_dest:
                    raw_destinations = [default_dest]
            if not raw_destinations:
                raise ValueError("--dest is required, or use --broadcast")
            raw_destinations = [
                config.resolve_endpoint(value) for value in raw_destinations
            ]
            args.destinations = [
                parse_endpoint(value, args.port) for value in raw_destinations
            ]

        if args.check and args.preview_port == args.listen_port:
            raise ValueError("--preview-port harus berbeda dari --listen-port")
        if args.check and args.broadcast and args.preview_port == args.port:
            raise ValueError("--preview-port harus berbeda dari port broadcast")
        if args.check and ("127.0.0.1", args.preview_port) in args.destinations:
            raise ValueError("Tujuan unicast tidak boleh memakai port preview lokal")
    except config.CredentialError as exc:
        parser.error(str(exc))
    except ValueError as exc:
        parser.error(str(exc))

    return args


def preview_command(port: int, ffplay: str) -> list[str]:
    input_url = (
        f"udp://127.0.0.1:{port}?fifo_size=500000&overrun_nonfatal=1"
    )
    return [
        ffplay,
        "-hide_banner",
        "-loglevel",
        "warning",
        "-fflags",
        "nobuffer",
        "-flags",
        "low_delay",
        "-framedrop",
        "-i",
        input_url,
    ]


def print_plan(args: argparse.Namespace) -> None:
    destinations = ", ".join(f"{host}:{port}" for host, port in args.destinations)
    preview = f"127.0.0.1:{args.preview_port}" if args.check else "nonaktif"
    print(
        f"input=udp://{args.bind}:{args.listen_port} source={args.source} "
        f"output={destinations} preview={preview}"
    )


def stop_viewer(viewer: subprocess.Popen[bytes] | None) -> None:
    if viewer is None or viewer.poll() is not None:
        return
    try:
        viewer.terminate()
    except OSError:
        if viewer.poll() is not None:
            return
        raise
    try:
        viewer.wait(timeout=3)
    except subprocess.TimeoutExpired:
        viewer.kill()
        viewer.wait()


def run_relay(args: argparse.Namespace) -> int:
    receive_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        output_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    except OSError:
        receive_socket.close()
        raise
    preview_socket: socket.socket | None = None
    viewer: subprocess.Popen[bytes] | None = None

    try:
        if args.broadcast:
            output_socket.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        receive_socket.bind((args.bind, args.listen_port))
        receive_socket.settimeout(0.2)

        if args.check:
            ffplay = shutil.which("ffplay")
            if not ffplay:
                raise RelayError("ffplay tidak ditemukan di PATH; jalankan tanpa --check.")
            preview_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            viewer = subprocess.Popen(
                preview_command(args.preview_port, ffplay),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
            )
            time.sleep(0.25)
            if viewer.poll() is not None:
                raise RelayError("ffplay berhenti saat membuka port preview.")

        print_plan(args)
        print("Relay aktif; Ctrl+C untuk berhenti.", flush=True)

        started = time.monotonic()
        last_status = started
        received_packets = 0
        forwarded_packets = 0
        received_bytes = 0
        forwarded_bytes = 0
        rejected_sources = 0
        rejected_payloads = 0
        self_packets = 0
        window_forwarded_bytes = 0
        self_endpoints: set[tuple[str, int]] = set()

        while True:
            now = time.monotonic()
            if args.duration and now - started >= args.duration:
                break
            if viewer is not None and viewer.poll() is not None:
                raise RelayError("ffplay berhenti saat relay masih berjalan.")

            try:
                payload, sender = receive_socket.recvfrom(MAX_UDP_PAYLOAD)
            except socket.timeout:
                payload = b""
                sender = ("", 0)
            except OSError as exc:
                raise RelayError(f"Gagal menerima UDP: {exc}") from exc

            if payload:
                received_packets += 1
                received_bytes += len(payload)

                if sender in self_endpoints:
                    self_packets += 1
                elif sender[0] != args.source:
                    rejected_sources += 1
                elif not is_mpegts_datagram(payload):
                    rejected_payloads += 1
                else:
                    for destination in args.destinations:
                        try:
                            output_socket.sendto(payload, destination)
                        except OSError as exc:
                            raise RelayError(
                                f"Gagal meneruskan UDP ke {destination[0]}:{destination[1]}: {exc}"
                            ) from exc
                        forwarded_packets += 1
                        forwarded_bytes += len(payload)
                        window_forwarded_bytes += len(payload)
                        self_endpoints.add(output_socket.getsockname())

                    if preview_socket is not None:
                        try:
                            preview_socket.sendto(
                                payload, ("127.0.0.1", args.preview_port)
                            )
                        except OSError as exc:
                            raise RelayError(f"Gagal mengirim salinan preview: {exc}") from exc

            now = time.monotonic()
            if now - last_status >= 1.0:
                elapsed = now - last_status
                kbps = window_forwarded_bytes * 8 / elapsed / 1000
                print(
                    f"rx={received_packets} out={forwarded_packets} "
                    f"kbps={kbps:.1f} source_rejected={rejected_sources} "
                    f"invalid_ts={rejected_payloads} loop_dropped={self_packets}",
                    flush=True,
                )
                last_status = now
                window_forwarded_bytes = 0

        print(
            f"summary rx={received_packets} rx_bytes={received_bytes} "
            f"out={forwarded_packets} out_bytes={forwarded_bytes} "
            f"source_rejected={rejected_sources} invalid_ts={rejected_payloads} "
            f"loop_dropped={self_packets}"
        )
        return 0
    finally:
        stop_viewer(viewer)
        receive_socket.close()
        output_socket.close()
        if preview_socket is not None:
            preview_socket.close()


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.dry_run:
        print_plan(args)
        return 0

    try:
        return run_relay(args)
    except KeyboardInterrupt:
        print("\nRelay dihentikan.")
        return 0
    except (OSError, RelayError) as exc:
        print(f"Error relay: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
