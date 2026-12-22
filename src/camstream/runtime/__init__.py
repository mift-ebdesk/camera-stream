"""Runtime: process supervision, statistics, relay forwarder, error hints.

Public API:

- :class:`camstream.runtime.supervision.SupervisedProcess` — one subprocess
  with progress stats, stderr tail, graceful SIGINT stop.
- :class:`camstream.runtime.supervision.CompositeHandle` — a group acting as
  one engine Handle.
- :class:`camstream.runtime.relay.RelayForwarder` — engine-free MPEG-TS/UDP
  datagram forwarder (tx->rx glue, e.g. on a Raspberry Pi).
- :func:`camstream.runtime.errors.hint_for_stderr` — failure -> hint mapping.
"""

from camstream.runtime.errors import hint_for_stderr
from camstream.runtime.relay import RelayForwarder
from camstream.runtime.supervision import CompositeHandle, SupervisedProcess

__all__ = [
    "CompositeHandle",
    "RelayForwarder",
    "SupervisedProcess",
    "hint_for_stderr",
]
