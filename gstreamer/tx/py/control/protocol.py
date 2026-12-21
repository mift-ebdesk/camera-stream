"""JSON-line control protocol for the GStreamer TX engine."""

from __future__ import annotations

import json
from typing import Any

SOURCE_IDS = ("go2", "thermal")
COMMANDS = ("hello", "select", "stop", "status", "ping")


class ProtocolError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def event(self) -> dict[str, Any]:
        return {"event": "error", "code": self.code, "message": self.message}


def encode_message(message: dict[str, Any]) -> bytes:
    return (
        json.dumps(message, separators=(",", ":"), ensure_ascii=False) + "\n"
    ).encode("utf-8")


def decode_message(line: bytes) -> dict[str, Any]:
    try:
        text = line.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProtocolError("invalid_encoding", "message must be UTF-8") from exc
    try:
        message = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProtocolError("invalid_json", f"invalid JSON: {exc.msg}") from exc
    if not isinstance(message, dict):
        raise ProtocolError("invalid_message", "message must be a JSON object")
    return message


def validate_command(message: dict[str, Any]) -> str:
    command = message.get("cmd")
    if not isinstance(command, str) or not command.strip():
        raise ProtocolError("invalid_command", "'cmd' must be a non-empty string")
    if command not in COMMANDS:
        raise ProtocolError("unknown_command", f"unknown command '{command}'")
    if command == "select":
        sources = message.get("sources")
        if not isinstance(sources, list) or not sources:
            raise ProtocolError(
                "invalid_sources", "'sources' must be a non-empty array"
            )
        for source in sources:
            if not isinstance(source, str) or source not in SOURCE_IDS:
                raise ProtocolError(
                    "invalid_source",
                    f"unknown source '{source}'; expected one of: "
                    f"{', '.join(SOURCE_IDS)}",
                )
    if command == "hello" and "token" in message:
        if not isinstance(message.get("token"), str):
            raise ProtocolError("invalid_token", "'token' must be a string")
    return command
