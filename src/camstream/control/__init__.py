"""Control channel (TCP JSON-lines protocol v2).

Delivered in M3:

- :mod:`protocol` — message schema, validation, event builders
- :class:`server.ControlServer` — TX side: exclusive controller + read-only
  viewers, token auth, idle-timeout grace
- :class:`client.ControlClient` — RX side: connect/ready, select, stop

See docs/CONTRACT.md (v2) and ARCHITECTURE section 8.
"""

from .client import ControlClient, ControlClientError, ControlRequestError
from .protocol import (
    ERROR_CODES,
    EVENTS,
    ProtocolCodes,
    ProtocolError,
    decode_command,
    encode_message,
    error_event,
    pong_event,
    ready_event,
    status_event,
)
from .server import ControlServer

__all__ = [
    "ERROR_CODES",
    "EVENTS",
    "ControlClient",
    "ControlClientError",
    "ControlRequestError",
    "ControlServer",
    "ProtocolCodes",
    "ProtocolError",
    "decode_command",
    "encode_message",
    "error_event",
    "pong_event",
    "ready_event",
    "status_event",
]
