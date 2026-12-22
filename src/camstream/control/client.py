"""Control client (RX side): connect, select, follow the stream lifecycle.

Blocking, single-threaded by design — the RX CLI is the only consumer in M3.
"""

from __future__ import annotations

import json
import socket
from typing import Any

from .protocol import ProtocolError, encode_message


class ControlClientError(Exception):
    """A control-channel problem with an actionable message."""


class ControlClient:
    def __init__(self, host: str, port: int, timeout: float = 5.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._fileobj = None

    # -- lifecycle ---------------------------------------------------------------

    def connect(self) -> dict[str, Any]:
        """Connect and consume the `ready` event. Returns it."""
        try:
            self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        except OSError as exc:
            raise ControlClientError(
                f"cannot reach TX control at {self.host}:{self.port} ({exc}); "
                f"is the TX running in interactive mode?"
            ) from exc
        self._sock.settimeout(self.timeout)
        self._fileobj = self._sock.makefile("r", encoding="utf-8", newline="\n")
        ready = self.read_event()
        if ready.get("event") != "ready":
            raise ControlClientError(
                f"expected 'ready' as first event, got {ready.get('event')!r}"
            )
        return ready

    def read_event(self) -> dict[str, Any]:
        assert self._fileobj is not None
        line = self._fileobj.readline()
        if not line:
            raise ControlClientError("control connection closed by TX")
        message = json_loads(line)
        if message.get("event") == "error":
            raise ControlRequestError(message)
        return message

    # -- commands --------------------------------------------------------------------

    def hello(self, token: str | None = None) -> dict[str, Any]:
        message: dict[str, Any] = {"cmd": "hello"}
        if token:
            message["token"] = token
        self._send_command(message)
        return self.read_event()  # pong (or raises on unauthorized)

    def select(self, sources: list[str]) -> dict[str, Any]:
        self._send_command({"cmd": "select", "sources": sources})
        return self.read_event()  # status event (may carry last_error)

    def status(self) -> dict[str, Any]:
        self._send_command({"cmd": "status"})
        return self.read_event()

    def ping(self) -> dict[str, Any]:
        self._send_command({"cmd": "ping"})
        return self.read_event()

    def send_stop(self) -> None:
        """Best-effort stop on exit; errors ignored (TX may already be gone)."""
        if self._sock is None:
            return  # never connected
        try:
            self._send_command({"cmd": "stop"})
            self.read_event()
        except (ControlClientError, OSError, ProtocolError):
            pass

    def close(self) -> None:
        try:
            if self._fileobj:
                self._fileobj.close()
        except OSError:
            pass
        try:
            if self._sock:
                self._sock.close()
        except OSError:
            pass

    # -- internals ---------------------------------------------------------------------

    def _send_command(self, message: dict[str, Any]) -> None:
        assert self._sock is not None
        try:
            self._sock.sendall(encode_message(message))
        except OSError as exc:
            raise ControlClientError(f"control send failed: {exc}") from exc


class ControlRequestError(ControlClientError):
    """The TX answered a command with an `error` event."""

    def __init__(self, event: dict[str, Any]):
        self.event = event
        code = event.get("code", "unknown")
        message = event.get("message", "")
        source = event.get("source")
        text = f"{code}: {message}"
        if source:
            text += f" (source: {source})"
        super().__init__(text)


def json_loads(line: str) -> dict[str, Any]:
    try:
        return json.loads(line)
    except json.JSONDecodeError as exc:
        raise ControlClientError(f"invalid JSON from TX: {exc}") from exc
