"""JSON-lines event handling for the GStreamer RX control client."""

from __future__ import annotations

import json
from typing import Any


class ControlError(Exception):
    """Raised for invalid or unsuccessful TX control events."""


def encode_message(message: dict[str, Any]) -> bytes:
    return (json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8")


def decode_event(line: bytes) -> dict[str, Any]:
    try:
        event = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ControlError(f"invalid event from TX: {exc}") from exc
    if not isinstance(event, dict) or not isinstance(event.get("event"), str):
        raise ControlError("invalid event from TX: expected an event object")
    return event
