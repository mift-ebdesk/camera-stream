"""Control server (TX side): one exclusive controller + read-only viewers.

Connection lifecycle:
1. accept -> send `ready` (configured sources, state, advertised port map)
2. client authenticates with `hello` when a token is configured; a wrong
   token answers `unauthorized` and closes the connection
3. the FIRST authenticated connection to issue `select` (or `stop`) takes
   the controller slot; later contenders receive `busy` and stay connected
   as read-only viewers
4. viewers may always `status` / `ping`
5. when the controller disconnects while sources stream, an idle timer
   (``--idle-timeout``, default 5 s) stops all sources; a new controller
   cancels the timer

Source lifecycle is delegated to a TxRuntime; the server never touches
engines directly.
"""

from __future__ import annotations

import logging
import socket
import threading
from typing import Any

from camstream.runtime.tx_runtime import TxRuntime

from .protocol import (
    ProtocolCodes,
    ProtocolError,
    CONTROLLER_ONLY,
    decode_command,
    encode_message,
    error_event,
    pong_event,
    ready_event,
    status_event,
)

log = logging.getLogger("camstream.control")


class ControlServer:
    def __init__(
        self,
        host: str,
        port: int,
        runtime: TxRuntime,
        token: str | None = None,
        idle_timeout: float = 5.0,
    ):
        self.host = host
        self.port = port
        self.runtime = runtime
        self.token = token
        self.idle_timeout = idle_timeout
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._accept_thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._controller: dict[str, Any] | None = None  # {"conn": socket, "addr": ...}
        self._clients: list[dict[str, Any]] = []
        self._idle_timer: threading.Timer | None = None
        self._listen_sock: socket.socket | None = None

    # -- lifecycle -------------------------------------------------------------

    def start(self) -> None:
        self._accept_thread = threading.Thread(
            target=self._accept_loop, name="camstream-control", daemon=True
        )
        self._accept_thread.start()
        if not self._ready.wait(timeout=5.0):
            raise RuntimeError("control server failed to bind in time")

    def wait_ready(self, timeout: float = 5.0) -> bool:
        return self._ready.wait(timeout)

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            clients = list(self._clients)
            self._controller = None
        for client in clients:
            self._close_conn(client["conn"])
        if self._listen_sock is not None:
            try:
                self._listen_sock.close()
            except OSError:
                pass
        if self._accept_thread:
            self._accept_thread.join(timeout=2.0)

    # -- accept loop --------------------------------------------------------------

    def _accept_loop(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, self.port))
        sock.listen(8)
        sock.settimeout(0.5)
        self._listen_sock = sock
        self._ready.set()
        log.info("control: listening on %s:%d", self.host, self.port)
        while not self._stop.is_set():
            try:
                conn, address = sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            # blocking read on purpose: shutdown closes client sockets to
            # unblock readline (a read timeout here would drop idle-but-
            # healthy controllers after every poll interval)
            client = {"conn": conn, "addr": address, "authenticated": False}
            with self._lock:
                self._clients.append(client)
            threading.Thread(
                target=self._client_loop, args=(client,), daemon=True
            ).start()

    # -- client handling ------------------------------------------------------------

    def _send(self, conn: socket.socket, message: dict[str, Any]) -> bool:
        try:
            conn.sendall(encode_message(message))
            return True
        except OSError:
            return False

    def _close_conn(self, conn: socket.socket) -> None:
        try:
            conn.close()
        except OSError:
            pass

    def _client_loop(self, client: dict[str, Any]) -> None:
        conn = client["conn"]
        fileobj = conn.makefile("r", encoding="utf-8", newline="\n")
        try:
            self._send(
                conn,
                ready_event(
                    sorted(self.runtime.sources),
                    self.runtime.overall_state(),
                    self.runtime.port_map,
                ),
            )
            while not self._stop.is_set():
                try:
                    line = fileobj.readline()
                except socket.timeout:
                    continue  # idle poll: the stop event is checked each pass
                if not line:
                    break  # disconnect
                line = line.strip()
                if not line:
                    continue
                response = self._handle_command(client, line)
                if response is not None:
                    if not self._send(conn, response):
                        break
        except (ConnectionError, OSError, ValueError):
            # socket.timeout (idle poll) is handled above; remaining OSErrors
            # (reset, EBADF during shutdown) mean the connection is gone
            pass
        finally:
            self._on_disconnect(client)

    def _handle_command(self, client: dict[str, Any], line: str) -> dict[str, Any] | None:
        try:
            command = decode_command(line)
        except ProtocolError as exc:
            return error_event(ProtocolCodes.BAD_COMMAND, str(exc))

        name = command["cmd"]

        # token auth gate (hello itself is the auth handshake)
        if self.token and name != "hello" and not client.get("authenticated"):
            return error_event(
                ProtocolCodes.UNAUTHORIZED,
                "send hello with the token first",
            )
        if name == "hello":
            provided = command.get("token")
            if self.token and provided != self.token:
                # wrong token: unauthorized and close
                response = error_event(
                    ProtocolCodes.UNAUTHORIZED, "invalid token"
                )
                self._send(client["conn"], response)
                self._close_conn(client["conn"])
                return None
            client["authenticated"] = True
            return pong_event()

        if name in CONTROLLER_ONLY:
            with self._lock:
                is_controller = self._controller is client
            if not is_controller:
                if self._controller is not None:
                    return error_event(
                        ProtocolCodes.BUSY,
                        "another receiver is the active controller; "
                        "this connection stays connected as a read-only viewer",
                    )
                if not client.get("authenticated") and self.token:
                    return error_event(
                        ProtocolCodes.UNAUTHORIZED, "send hello first"
                    )
                with self._lock:
                    self._controller = client  # claim the slot
            self._cancel_idle_timer()

        if name == "select":
            return self._do_select(command["sources"])
        if name == "stop":
            stopped = self.runtime.stop_all()
            log.info("control: stop -> stopped=%s", stopped or "-")
            return status_event(**self.runtime.status())
        if name == "status":
            return status_event(**self.runtime.status())
        if name == "ping":
            return pong_event()
        return error_event(ProtocolCodes.BAD_COMMAND, f"unhandled {name!r}")

    def _do_select(self, sources: list[str]) -> dict[str, Any]:
        unknown = [sid for sid in sources if sid not in self.runtime.sources]
        if unknown:
            return error_event(
                ProtocolCodes.SOURCE_UNAVAILABLE,
                f"source(s) not configured on this TX: {', '.join(unknown)}; "
                f"configured: {', '.join(sorted(self.runtime.sources))}",
            )
        active = set(self.runtime.active_ids())
        requested = set(sources)
        to_start = sorted(requested - active)
        to_stop = sorted(active - requested)
        if to_stop:
            self.runtime.stop_sources(to_stop)
        started, errors = self.runtime.start_sources(to_start)
        log.info(
            "control: select %s -> started=%s stopped=%s errors=%s",
            sources,
            started or "-",
            to_stop or "-",
            errors or "-",
        )
        for sid, message in errors.items():
            self.runtime.note_error(sid, message)
        status = status_event(**self.runtime.status())
        if errors:
            first_sid = next(iter(errors))
            status["last_error"] = {
                "code": ProtocolCodes.SOURCE_ERROR,
                "message": errors[first_sid],
                "source": first_sid,
            }
        return status

    def _on_disconnect(self, client: dict[str, Any]) -> None:
        self._close_conn(client["conn"])
        with self._lock:
            if client in self._clients:
                self._clients.remove(client)
            was_controller = self._controller is client
            if was_controller:
                self._controller = None
        if was_controller and self.runtime.active_ids():
            log.info(
                "control: controller left with active sources; idle timeout %.1fs",
                self.idle_timeout,
            )
            timer = threading.Timer(self.idle_timeout, self._idle_stop)
            timer.daemon = True
            with self._lock:
                self._idle_timer = timer
            timer.start()
    def _idle_stop(self) -> None:
        with self._lock:
            if self._stop.is_set():
                return
            if self._controller is not None:
                # a new controller took over between arm and fire: stale timer
                self._idle_timer = None
                return
            self._idle_timer = None
        stopped = self.runtime.stop_all()
        log.info("control: idle timeout -> stopped=%s", stopped or "-")

    def _cancel_idle_timer(self) -> None:
        with self._lock:
            if self._idle_timer is not None:
                self._idle_timer.cancel()
                self._idle_timer = None

    def status(self) -> dict[str, Any]:
        return self.runtime.status()

    def controller_connected(self) -> bool:
        with self._lock:
            return self._controller is not None
