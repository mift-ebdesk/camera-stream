"""Synchronous TCP JSON-lines client for the TX control protocol."""

from __future__ import annotations

import socket
import time
from typing import Any

from control.protocol import ControlError, decode_event, encode_message


class ControlClient:
    def __init__(self, host: str, port: int, timeout: float = 5.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self.buffer = b""

    def connect(self) -> dict[str, Any]:
        sock = socket.create_connection((self.host, self.port), self.timeout)
        sock.settimeout(0.5)
        self.sock = sock
        return self.wait_event({"ready", "error"}, self.timeout)

    def close(self) -> None:
        sock, self.sock = self.sock, None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()

    def send(self, message: dict[str, Any]) -> None:
        if self.sock is None:
            raise ControlError("control connection is closed")
        try:
            self.sock.sendall(encode_message(message))
        except OSError as exc:
            raise ControlError(f"cannot send control command: {exc}") from exc

    def receive(self, timeout: float) -> dict[str, Any]:
        if self.sock is None:
            raise ControlError("control connection is closed")
        deadline = time.monotonic() + timeout
        while True:
            if b"\n" in self.buffer:
                line, self.buffer = self.buffer.split(b"\n", 1)
                if line.strip():
                    return decode_event(line.strip())
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ControlError("timed out waiting for TX control event")
            try:
                self.sock.settimeout(min(0.5, remaining))
                data = self.sock.recv(4096)
            except socket.timeout:
                continue
            except OSError as exc:
                raise ControlError(f"TX control connection failed: {exc}") from exc
            if not data:
                raise ControlError("TX closed the control connection")
            self.buffer += data
            if len(self.buffer) > 65536 and b"\n" not in self.buffer:
                raise ControlError("TX control event exceeds 65536 bytes")

    def wait_event(self, expected: set[str], timeout: float) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while True:
            event = self.receive(max(0.01, deadline - time.monotonic()))
            if event["event"] == "error":
                raise ControlError(
                    f"TX error {event.get('code', 'unknown')}: "
                    f"{event.get('message', 'no details')}"
                )
            if event["event"] in expected:
                return event

    def poll_event(self) -> dict[str, Any] | None:
        """Return one immediately available event, or None when no event waits."""
        if self.sock is None:
            raise ControlError("control connection is closed")
        if b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            if line.strip():
                return decode_event(line.strip())
        try:
            self.sock.setblocking(False)
            data = self.sock.recv(4096)
        except BlockingIOError:
            return None
        except OSError as exc:
            raise ControlError(f"TX control connection failed: {exc}") from exc
        finally:
            try:
                self.sock.setblocking(True)
                self.sock.settimeout(0.5)
            except OSError:
                pass
        if not data:
            raise ControlError("TX closed the control connection")
        self.buffer += data
        if len(self.buffer) > 65536 and b"\n" not in self.buffer:
            raise ControlError("TX control event exceeds 65536 bytes")
        if b"\n" not in self.buffer:
            return None
        line, self.buffer = self.buffer.split(b"\n", 1)
        return decode_event(line.strip()) if line.strip() else None
