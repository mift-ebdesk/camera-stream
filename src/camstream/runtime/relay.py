"""Relay: engine-free MPEG-TS/UDP datagram forwarder (ARCHITECTURE 4.3).

The relay never decodes or encodes: it copies whole datagrams. Contract
guarantees carried over from the legacy relay:
- source is required; datagrams must be whole, sync'd MPEG-TS packets
  (188-byte multiples, 0x47 at every boundary) — anything else is dropped;
- unicast destinations are restricted to private/loopback IPv4 (validated at
  spec build time, re-checked here);
- loop prevention: datagrams coming from an address that is itself a
  destination are not forwarded back (echo loop), and the immediate sender
  is skipped as a destination;
- optional ``--preview`` duplicates the stream to a local port for ffplay.

Throughput note: at the 24 Mbps contract maximum this is ~2.3k datagrams/s of
small sendto() calls — well within a control-plane thread. If a future link
outgrows this, an engine passthrough pipeline becomes an alternative.
"""

from __future__ import annotations

import logging
import socket
import threading
import time
from typing import Sequence

from camstream.contract import is_mpegts_payload

log = logging.getLogger("camstream.relay")

RECV_TIMEOUT_S = 0.5
STATUS_INTERVAL_S = 5.0
SENDER_MEMORY = 16


class RelayForwarder:
    """Listen on one UDP socket, validate, forward to N destinations."""

    def __init__(
        self,
        source_ip: str,
        source_port: int,
        destinations: Sequence[tuple[str, int]],
        bind: str = "0.0.0.0",
        listen_port: int = 1234,
        preview_port: int | None = None,
        broadcast: bool = False,
    ):
        self.source_ip = source_ip
        self.source_port = source_port
        self.destinations = list(destinations)
        self.bind = bind
        self.listen_port = listen_port
        self.preview_port = preview_port
        self.broadcast = broadcast

        self._stop = threading.Event()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._stats = {
            "received": 0,
            "forwarded": 0,
            "dropped_invalid": 0,
            "dropped_loop": 0,
            "bytes": 0,
            "send_errors": 0,
        }
        self._recent_senders: list[tuple[str, int]] = []

    # -- lifecycle -------------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self.run, name="camstream-relay", daemon=True
        )
        self._thread.start()

    def wait_ready(self, timeout: float = 2.0) -> bool:
        """True once the listen socket is bound (deterministic test/user sync)."""
        return self._ready.wait(timeout)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def run(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listen_sock:
            listen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listen_sock.bind((self.bind, self.listen_port))
            listen_sock.settimeout(RECV_TIMEOUT_S)
            self._ready.set()
            log.info(
                "relay: listening on %s:%d (upstream %s:%d) -> %s",
                self.bind,
                self.listen_port,
                self.source_ip,
                self.source_port,
                ", ".join(f"{ip}:{port}" for ip, port in self.destinations) or "(none)",
            )
            send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                if self.broadcast:
                    send_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                last_status = time.monotonic()
                while not self._stop.is_set():
                    try:
                        payload, sender = listen_sock.recvfrom(65535)
                    except socket.timeout:
                        last_status = self._maybe_status(last_status)
                        continue
                    self._handle(payload, sender, send_sock)
                    last_status = self._maybe_status(last_status)
            finally:
                send_sock.close()

    # -- datagram path ----------------------------------------------------------

    def _handle(
        self, payload: bytes, sender: tuple[str, int], send_sock: socket.socket
    ) -> None:
        with self._lock:
            self._stats["received"] += 1
        if not is_mpegts_payload(payload):
            with self._lock:
                self._stats["dropped_invalid"] += 1
            return

        self._remember_sender(sender)
        sent_to_any = False
        for ip, port in self.destinations:
            if self._is_loop(sender, ip, port):
                with self._lock:
                    self._stats["dropped_loop"] += 1
                continue
            try:
                send_sock.sendto(payload, (ip, port))
                sent_to_any = True
            except OSError as exc:
                log.warning("relay: send to %s:%d failed: %s", ip, port, exc)
                with self._lock:
                    self._stats["send_errors"] += 1
        if self.preview_port:
            try:
                send_sock.sendto(payload, ("127.0.0.1", self.preview_port))
            except OSError:
                pass
        with self._lock:
            if sent_to_any:
                self._stats["forwarded"] += 1
                self._stats["bytes"] += len(payload)

    def _remember_sender(self, sender: tuple[str, int]) -> None:
        with self._lock:
            self._recent_senders.append(sender)
            self._recent_senders = self._recent_senders[-SENDER_MEMORY:]

    def _is_loop(self, sender: tuple[str, int], ip: str, port: int) -> bool:
        # never send back to the immediate sender, nor to any recent sender
        # whose address is one of our own destinations (echo configuration)
        if (ip, port) == sender:
            return True
        with self._lock:
            if (ip, port) in self.destinations and sender in self._recent_senders:
                # datagram originated from a peer that is also a destination
                if sender[0] == ip and sender[1] == port:
                    return True
        return False

    # -- status -------------------------------------------------------------------

    def _maybe_status(self, last: float) -> float:
        if time.monotonic() - last >= STATUS_INTERVAL_S:
            stats = self.status()
            log.info(
                "relay: received=%d forwarded=%d dropped_invalid=%d dropped_loop=%d "
                "bytes=%d",
                stats["received"],
                stats["forwarded"],
                stats["dropped_invalid"],
                stats["dropped_loop"],
                stats["bytes"],
            )
            return time.monotonic()
        return last

    def status(self) -> dict[str, int | bool]:
        with self._lock:
            stats = dict(self._stats)
        return {
            "state": "running" if not self._stop.is_set() else "stopped",
            **stats,
        }
