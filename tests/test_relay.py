"""Relay forwarder tests: forward, drop invalid, loop prevention (pure sockets)."""

import socket
import time

from camstream.runtime import RelayForwarder

TS_PACKET = bytes([0x47]) + bytes(187)
VALID = TS_PACKET * 7  # 1316 bytes, contract datagram
INVALID = bytes(1316)  # wrong sync byte

BASE = 5100  # tests use 5101..5104


def _udp(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    sock.settimeout(2.0)
    return sock


def _send_sock():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(2.0)
    return sock


def _drain(sock, expected_min=0, window=1.5):
    packets = []
    deadline = time.monotonic() + window
    while time.monotonic() < deadline:
        try:
            data, _ = sock.recvfrom(65535)
            packets.append(data)
        except socket.timeout:
            if len(packets) >= expected_min:
                break
    return packets


def test_forward_valid_drop_invalid():
    rx = _udp(BASE + 1)
    fwd = RelayForwarder(
        source_ip="127.0.0.1",
        source_port=BASE,
        destinations=[("127.0.0.1", BASE + 1)],
        bind="127.0.0.1",
        listen_port=BASE + 2,
    )
    fwd.start()
    assert fwd.wait_ready(), "relay did not bind in time"
    sender = _send_sock()
    try:
        for _ in range(5):
            sender.sendto(VALID, ("127.0.0.1", BASE + 2))
        for _ in range(3):
            sender.sendto(INVALID, ("127.0.0.1", BASE + 2))
        packets = _drain(rx, expected_min=5)
        assert len(packets) == 5
        assert all(p == VALID for p in packets)
        deadline = time.monotonic() + 1.0
        while fwd.status()["dropped_invalid"] < 3 and time.monotonic() < deadline:
            time.sleep(0.05)
        stats = fwd.status()
        assert stats["forwarded"] == 5
        assert stats["dropped_invalid"] == 3
        assert stats["bytes"] == 5 * len(VALID)
    finally:
        fwd.stop()
        rx.close()
        sender.close()


def test_loop_prevention_echo_to_sender():
    # dest port == sender port: relay must not echo the datagram back
    sender = _udp(BASE + 1)  # bound on the destination port (acts as both)
    fwd = RelayForwarder(
        source_ip="127.0.0.1",
        source_port=BASE,
        destinations=[("127.0.0.1", BASE + 1)],
        bind="127.0.0.1",
        listen_port=BASE + 3,
    )
    fwd.start()
    assert fwd.wait_ready(), "relay did not bind in time"
    try:
        for _ in range(4):
            sender.sendto(VALID, ("127.0.0.1", BASE + 3))
        time.sleep(0.5)
        stats = fwd.status()
        assert stats["dropped_loop"] == 4
        assert stats["forwarded"] == 0
        # and nothing arrived back on the "destination" socket beyond what
        # the sender itself sent (0 echo copies)
        echo = _drain(sender, expected_min=0, window=0.5)
        assert echo == []
    finally:
        fwd.stop()
        sender.close()


def test_stop_is_clean():
    fwd = RelayForwarder(
        source_ip="127.0.0.1",
        source_port=BASE,
        destinations=[("127.0.0.1", BASE + 1)],
        bind="127.0.0.1",
        listen_port=BASE + 4,
    )
    fwd.start()
    time.sleep(0.3)
    fwd.stop()
    assert fwd.status()["state"] == "stopped"
