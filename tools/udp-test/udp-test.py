import argparse
import importlib.util
import socket
import struct
import time
from pathlib import Path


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

HEADER = struct.Struct("<4sIQI")
MAGIC = b"VDLT"


def send(args):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.connect((args.peer, args.port))
    packet_count = 0
    bytes_sent = 0
    interval = args.payload * 8.0 / (args.mbps * 1_000_000.0)
    start = time.monotonic()
    next_send = start
    end = start + args.seconds
    last_status = start

    while time.monotonic() < end:
        now = time.monotonic()
        if now < next_send:
            time.sleep(min(next_send - now, 0.001))
            continue
        timestamp_ms = int(time.time() * 1000)
        header = HEADER.pack(MAGIC, packet_count, timestamp_ms, args.payload)
        sock.send(header + (b"\0" * (args.payload - HEADER.size)))
        packet_count += 1
        bytes_sent += args.payload
        next_send += interval
        elapsed = time.monotonic() - start
        if time.monotonic() - last_status >= 1.0:
            mbps = bytes_sent * 8.0 / elapsed / 1_000_000.0
            print(f"send: packets={packet_count} bytes={bytes_sent} mbps={mbps:.2f}")
            last_status = time.monotonic()

    sock.close()
    elapsed = max(time.monotonic() - start, 0.001)
    print(f"send summary: packets={packet_count} bytes={bytes_sent} duration={elapsed:.2f}s "
          f"mbps={bytes_sent * 8.0 / elapsed / 1_000_000.0:.2f}")


def recv(args):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((args.bind, args.port))
    sock.settimeout(0.25)

    start = time.monotonic()
    end = start + args.seconds
    last_status = start
    last_packet_count = 0
    last_bytes = 0
    bytes_received = 0
    packets_received = 0
    unique = set()
    minimum = None
    maximum = None

    while time.monotonic() < end:
        try:
            packet, _ = sock.recvfrom(65535)
        except socket.timeout:
            pass
        else:
            if len(packet) < HEADER.size:
                continue
            magic, sequence, timestamp_ms, payload_length = HEADER.unpack_from(packet)
            if magic != MAGIC:
                continue
            packets_received += 1
            bytes_received += len(packet)
            unique.add(sequence)
            minimum = sequence if minimum is None else min(minimum, sequence)
            maximum = sequence if maximum is None else max(maximum, sequence)

        now = time.monotonic()
        if now - last_status >= 1.0:
            interval_packets = packets_received - last_packet_count
            interval_bytes = bytes_received - last_bytes
            elapsed = now - start
            if minimum is None:
                loss_percent = 0.0
            else:
                expected = maximum - minimum + 1
                loss_percent = (expected - len(unique)) * 100.0 / expected
            print(f"recv: packets={packets_received} (+{interval_packets}) bytes={bytes_received} "
                  f"mbps={interval_bytes * 8.0 / (now - last_status) / 1_000_000.0:.2f} "
                  f"loss={loss_percent:.2f}%")
            last_status = now
            last_packet_count = packets_received
            last_bytes = bytes_received

    sock.close()
    elapsed = max(time.monotonic() - start, 0.001)
    if minimum is None:
        loss_percent = 0.0
    else:
        expected = maximum - minimum + 1
        loss_percent = (expected - len(unique)) * 100.0 / expected
    print(f"recv summary: packets={packets_received} bytes={bytes_received} duration={elapsed:.2f}s "
          f"mbps={bytes_received * 8.0 / elapsed / 1_000_000.0:.2f} loss={loss_percent:.2f}%")


def main():
    parser = argparse.ArgumentParser(description="VDLINK UDP throughput test")
    parser.add_argument("--mode", choices=("send", "recv"), required=True)
    parser.add_argument("--peer")
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=1234)
    parser.add_argument("--mbps", type=float, default=8)
    parser.add_argument("--seconds", type=int, default=15)
    parser.add_argument("--payload", type=int, default=1316)
    args = parser.parse_args()

    try:
        args.bind = config.resolve_credential(args.bind)
        if args.mode == "send":
            if not args.peer:
                args.peer = config.resolve_credential("", "RX_HOST")
            else:
                args.peer = config.resolve_credential(args.peer)
    except config.CredentialError as exc:
        parser.error(str(exc))
    if not args.bind:
        parser.error("--bind must not be empty")
    if args.payload < HEADER.size:
        parser.error("--payload must be at least 20")
    if args.mode == "send":
        if not args.peer:
            parser.error("--peer is required in send mode")
        send(args)
    else:
        recv(args)


if __name__ == "__main__":
    main()
