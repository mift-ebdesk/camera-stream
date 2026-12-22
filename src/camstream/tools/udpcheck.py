"""One-way UDP loss/throughput check (20-byte little-endian header: magic
VDLT, uint32 sequence, uint64 send timestamp ms, uint32 payload length,
zero padding)."""

from __future__ import annotations

import argparse
import socket
import struct
import sys
import time

from camstream.config.loader import CamStreamEnv

HEADER = struct.Struct("<4sIQI")
MAGIC = b"VDLT"


def send(args) -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    bind = getattr(args, "bind", None) or "0.0.0.0"
    try:
        sock.bind((bind, 0))
        sock.connect((args.peer, args.port))
    except OSError as exc:
        print(
            f"udpcheck: cannot send to {args.peer}:{args.port} ({exc})\n"
            f"  hint: check the route/IP (`ip route get {args.peer}`) and that "
            f"the receiver is listening",
            file=sys.stderr,
        )
        return 2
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
        try:
            sock.send(header + (b"\0" * (args.payload - HEADER.size)))
        except OSError:
            # refused/unreachable peer: keep the probe alive, count it
            time.sleep(0.05)
            next_send += interval
            continue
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
    print(
        f"send summary: packets={packet_count} bytes={bytes_sent} "
        f"duration={elapsed:.2f}s "
        f"mbps={bytes_sent * 8.0 / elapsed / 1_000_000.0:.2f}"
    )
    return 0


def recv(args) -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((args.bind, args.port))
    except OSError as exc:
        print(
            f"udpcheck: cannot bind {args.bind}:{args.port} ({exc})\n"
            f"  hint: another process holds the port — stop it or pick another "
            f"--port",
            file=sys.stderr,
        )
        return 2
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
            print(
                f"recv: packets={packets_received} (+{interval_packets}) "
                f"bytes={bytes_received} "
                f"mbps={interval_bytes * 8.0 / (now - last_status) / 1_000_000.0:.2f} "
                f"loss={loss_percent:.2f}%"
            )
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
    print(
        f"recv summary: packets={packets_received} bytes={bytes_received} "
        f"duration={elapsed:.2f}s "
        f"mbps={bytes_received * 8.0 / elapsed / 1_000_000.0:.2f} "
        f"loss={loss_percent:.2f}%"
    )
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="camstream udpcheck",
        description="one-way UDP loss/throughput check (no video encoding)",
    )
    sub = parser.add_subparsers(dest="udpcheck_command", required=True)
    send_p = sub.add_parser("send", help="send test datagrams")
    send_p.add_argument("--dest", required=True, metavar="IP[:PORT]",
                        help="destination (literal or credential key RX_HOST)")
    send_p.add_argument("--port", type=int, default=1234)
    send_p.add_argument("--bind", default="0.0.0.0",
                        help="local interface for the sender socket")
    send_p.add_argument("--mbps", type=float, default=8)
    send_p.add_argument("--seconds", type=float, default=15)
    send_p.add_argument("--payload", type=int, default=1316,
                        help="payload bytes (default 1316, min 20)")
    recv_p = sub.add_parser("recv", help="receive test datagrams and report loss")
    recv_p.add_argument("--port", type=int, default=1234)
    recv_p.add_argument("--bind", default="0.0.0.0")
    recv_p.add_argument("--seconds", type=float, default=0,
                        help="exit after SEC (0 = forever)")
    return parser


def _execute(args) -> int:
    env = CamStreamEnv()
    args.bind = env.resolve(getattr(args, "bind", None) or "0.0.0.0")[0] or "0.0.0.0"
    if args.udpcheck_command == "send":
        peer = env.resolve(args.dest, "RX_HOST")[0]
        if not peer:
            print(
                f"cannot resolve --dest {args.dest!r}: literal IP or a key "
                f"from config/local.env (keys: "
                f"{', '.join(sorted(env.values)) or 'none loaded'})",
                file=sys.stderr,
            )
            return 2
        host, _, port_text = peer.partition(":")
        if port_text:
            if not port_text.isdigit():
                print(f"invalid --dest port in {peer!r}", file=sys.stderr)
                return 2
            args.port = int(port_text)
        args.peer = host
        return send(args)
    return recv(args)


def run(args) -> int:
    argv = list(getattr(args, "udpcheck_args", []) or [])
    if not argv or argv[0] in ("-h", "--help"):
        print(
            "usage: camstream udpcheck send|recv [flags]\n"
            "  send    send test datagrams (--dest required)\n"
            "  recv    receive test datagrams and report loss\n"
            "  try: camstream udpcheck send --help",
            file=sys.stderr,
        )
        return 2
    try:
        parsed = _parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 2)
    return _execute(parsed)


def main(argv=None) -> int:
    return _execute(_parser().parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
