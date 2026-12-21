"""TCP control server for the GStreamer TX engine."""

from __future__ import annotations

import socket
import threading
from dataclasses import dataclass, field
from typing import Any, Callable

from control.protocol import (
    ProtocolError,
    decode_message,
    encode_message,
    validate_command,
)

MAX_LINE_BYTES = 65536


@dataclass
class _Client:
    sock: socket.socket
    addr: tuple[str, int]
    send_lock: threading.Lock = field(default_factory=threading.Lock)
    authenticated: bool = False


class ControlServer:
    def __init__(
        self,
        state: Any,
        port: int,
        token: str | None = None,
        grace_seconds: float = 5.0,
        host: str = "0.0.0.0",
        log: Callable[[str], None] | None = None,
    ) -> None:
        self.state = state
        self.port = port
        self.token = token
        self.grace_seconds = max(0.0, float(grace_seconds))
        self.host = host
        self._log = log or (lambda message: print(message, flush=True))
        self._listener: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._conn_lock = threading.Lock()
        self._current: _Client | None = None

    def start(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, self.port))
        sock.listen(5)
        sock.settimeout(0.5)
        self._listener = sock
        self._thread = threading.Thread(
            target=self._accept_loop, name="tx-control", daemon=True
        )
        self._thread.start()
        self._log(f"[control] listening on tcp://{self.host}:{self.port}")

    def stop(self) -> None:
        self._stop.set()
        listener = self._listener
        self._listener = None
        if listener is not None:
            try:
                listener.close()
            except OSError:
                pass
        with self._conn_lock:
            client = self._current
            self._current = None
        if client is not None:
            try:
                client.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                client.sock.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2)

    def _ready_payload(self) -> dict[str, Any]:
        return {
            "event": "ready",
            "sources": self.state.configured,
            "state": self.state.top_state(),
        }

    def _send(self, client: _Client, message: dict[str, Any]) -> None:
        data = encode_message(message)
        with client.send_lock:
            client.sock.sendall(data)

    def _safe_send(self, client: _Client, message: dict[str, Any]) -> None:
        try:
            self._send(client, message)
        except OSError:
            pass

    def send_events(self, events: list[dict[str, Any]]) -> None:
        if not events:
            return
        with self._conn_lock:
            client = self._current
        if client is None:
            return
        for event in events:
            try:
                self._send(client, event)
            except OSError:
                break

    def _accept_loop(self) -> None:
        listener = self._listener
        if listener is None:
            return
        while not self._stop.is_set():
            try:
                conn, addr = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            conn.settimeout(0.5)
            client = _Client(conn, (addr[0], int(addr[1])))
            client.authenticated = self.token is None
            with self._conn_lock:
                busy = self._current is not None
                if not busy:
                    self._current = client
            if busy:
                self._safe_send(
                    client,
                    {
                        "event": "error",
                        "code": "busy",
                        "message": "another controller is already connected",
                    },
                )
                try:
                    conn.close()
                except OSError:
                    pass
                self._log(
                    f"[control] rejected {client.addr[0]}:{client.addr[1]} (busy)"
                )
                continue
            self.state.cancel_grace()
            self._log(
                f"[control] controller connected: {client.addr[0]}:{client.addr[1]}"
            )
            try:
                self._send(client, self._ready_payload())
            except OSError:
                self._release(client)
                continue
            threading.Thread(
                target=self._handle_connection,
                args=(client,),
                name="tx-control-client",
                daemon=True,
            ).start()

    def _release(self, client: _Client) -> None:
        schedule = False
        with self._conn_lock:
            if self._current is client:
                self._current = None
                schedule = True
        try:
            client.sock.close()
        except OSError:
            pass
        if schedule and not self._stop.is_set():
            self.state.schedule_grace_stop(self.grace_seconds)

    def _handle_connection(self, client: _Client) -> None:
        buffer = b""
        try:
            while not self._stop.is_set():
                try:
                    data = client.sock.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not data:
                    break
                buffer += data
                if len(buffer) > MAX_LINE_BYTES and b"\n" not in buffer:
                    self._safe_send(
                        client,
                        ProtocolError(
                            "message_too_large", "message line is too long"
                        ).event(),
                    )
                    break
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    if not self._process_line(client, line):
                        return
        finally:
            self._log(
                f"[control] controller disconnected: "
                f"{client.addr[0]}:{client.addr[1]}"
            )
            self._release(client)

    def _process_line(self, client: _Client, line: bytes) -> bool:
        try:
            message = decode_message(line)
            command = validate_command(message)
        except ProtocolError as exc:
            self._safe_send(client, exc.event())
            return True

        if command == "hello":
            if self.token is not None and message.get("token") != self.token:
                self._safe_send(
                    client,
                    ProtocolError("unauthorized", "invalid token").event(),
                )
                return False
            client.authenticated = True
            self._safe_send(client, self._ready_payload())
            return True

        if not client.authenticated:
            self._safe_send(
                client,
                ProtocolError(
                    "unauthorized", "send hello with a valid token first"
                ).event(),
            )
            return True

        if command == "ping":
            self._safe_send(client, {"event": "pong"})
        elif command == "status":
            self._safe_send(client, self.state.status_payload())
        elif command == "stop":
            result = self.state.stop_all()
            self._log(
                f"[tx] stop requested: stopped={','.join(result['stopped']) or '-'}"
            )
            self._safe_send(client, self.state.status_payload())
        elif command == "select":
            requested = list(message.get("sources", []))
            result = self.state.select(requested)
            for error in result["errors"]:
                self._safe_send(client, error)
            self._log(
                f"[tx] select {','.join(requested)}: "
                f"started={','.join(result['started']) or '-'} "
                f"stopped={','.join(result['stopped']) or '-'} "
                f"errors={len(result['errors'])}"
            )
            self._safe_send(client, self.state.status_payload())
        return True
