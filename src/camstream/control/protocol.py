"""Control channel protocol v2: line-delimited JSON over TCP.

Commands (RX -> TX):  hello, select, stop, status, ping
Events  (TX -> RX):   ready, status, error, pong

v2 facts (docs/CONTRACT.md):
- `ready` and `status` carry the advertised port map ``{source_id: port}``
- one exclusive **controller** (may select/stop) + any number of read-only
  **viewers** (status/ping only) — replaces v1's busy-and-close
- error codes: busy, unauthorized, source_unavailable, source_error,
  bad_command
"""

from __future__ import annotations

import json
from typing import Any

COMMANDS = ("hello", "select", "stop", "status", "ping")
EVENTS = ("ready", "status", "error", "pong")
ERROR_CODES = ("busy", "unauthorized", "source_unavailable", "source_error", "bad_command")
CONTROLLER_ONLY = ("select", "stop")
VIEWER_ALLOWED = ("status", "ping")
MAX_SOURCES_PER_SELECT = 8


class ProtocolError(Exception):
    """A malformed command/event with an actionable message."""


class ProtocolCodes:
    BUSY = "busy"
    UNAUTHORIZED = "unauthorized"
    SOURCE_UNAVAILABLE = "source_unavailable"
    SOURCE_ERROR = "source_error"
    BAD_COMMAND = "bad_command"


def encode_message(message: dict[str, Any]) -> bytes:
    """JSON-encode one protocol message as a newline-terminated line."""
    return (json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8")


def decode_command(line: str) -> dict[str, Any]:
    """Parse and validate one command line. Raises ProtocolError on junk."""
    try:
        message = json.loads(line)
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"invalid JSON: {exc}") from exc
    if not isinstance(message, dict):
        raise ProtocolError("command must be a JSON object")
    command = message.get("cmd")
    if command not in COMMANDS:
        raise ProtocolError(
            f"unknown cmd {command!r}; valid: {', '.join(COMMANDS)}"
        )
    if command == "select":
        sources = message.get("sources")
        if not isinstance(sources, list) or not sources:
            raise ProtocolError("select needs a non-empty 'sources' list")
        if len(sources) > MAX_SOURCES_PER_SELECT:
            raise ProtocolError(f"select accepts at most {MAX_SOURCES_PER_SELECT} sources")
        if any(not isinstance(s, str) or not s for s in sources):
            raise ProtocolError("select sources must be non-empty strings")
        if len(set(sources)) != len(sources):
            raise ProtocolError("select sources must be unique")
    if command == "hello" and "token" in message and not isinstance(message["token"], str):
        raise ProtocolError("hello token must be a string")
    return message


def ready_event(
    sources: list[str], state: str, ports: dict[str, int]
) -> dict[str, Any]:
    return {
        "event": "ready",
        "sources": list(sources),
        "state": state,
        "ports": dict(ports),
    }


def status_event(
    state: str, active: list[str], ports: dict[str, int], per_source: dict[str, str]
) -> dict[str, Any]:
    return {
        "event": "status",
        "state": state,
        "active": list(active),
        "ports": dict(ports),
        "per_source": dict(per_source),
    }


def error_event(code: str, message: str, source: str | None = None) -> dict[str, Any]:
    if code not in ERROR_CODES:
        raise ValueError(f"unknown error code {code!r}")
    event: dict[str, Any] = {"event": "error", "code": code, "message": message}
    if source:
        event["source"] = source
    return event


def pong_event() -> dict[str, Any]:
    return {"event": "pong"}
