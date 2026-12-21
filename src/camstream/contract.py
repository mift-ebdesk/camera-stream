"""Wire-format constants and helpers (single source of truth).

Everything that must agree across engines (gstreamer / ffmpeg), roles
(tx / rx / relay) and tools lives here: MPEG-TS datagram sizing, default
ports, the deterministic port-map rule, MPEG-TS payload validation,
destination address restrictions, and the total-bitrate link guard.

The normative document is docs/CONTRACT.md; this module is its executable
form. No vendor or link-specific symbols may appear here (P6).
"""

from __future__ import annotations

import ipaddress
from typing import Iterable, Sequence

# --- MPEG-TS / UDP datagram sizing -----------------------------------------

TS_PACKET_SIZE = 188
TS_PACKETS_PER_DATAGRAM = 7
TS_DATAGRAM_SIZE = TS_PACKET_SIZE * TS_PACKETS_PER_DATAGRAM  # 1316 bytes
TS_SYNC_BYTE = 0x47

# --- Stream contract ---------------------------------------------------------

VIDEO_CODEC = "h264"
PIXEL_FORMAT = "yuv420p"
KEYFRAME_INTERVAL_S = 1.0  # GOP = fps unless overridden
NO_B_FRAMES = True

# --- Default ports -----------------------------------------------------------

DEFAULT_MEDIA_BASE_PORT = 1234
DEFAULT_CONTROL_PORT = 1236

# --- Default link budget -----------------------------------------------------

DEFAULT_MAX_LINK_MBPS = 24


class ContractError(ValueError):
    """A wire-rule violation with an actionable message."""


def media_ports(
    source_ids: Iterable[str],
    base: int = DEFAULT_MEDIA_BASE_PORT,
    overrides: dict[str, int] | None = None,
) -> dict[str, int]:
    """Deterministic per-source media ports.

    Port rule (CONTRACT v2): each source id gets ``base + stable_index``,
    where ``stable_index`` is the position of the id in the **sorted** set of
    source ids. Determinism means a static (no-control) deployment can compute
    the same map on both sides without negotiation; interactive deployments
    get the same map advertised over the control channel.

    ``overrides`` maps source id -> explicit port (CLI ``--source-port
    ID=PORT``) and wins over the computed port.
    """
    ids = sorted(set(source_ids))
    overrides = dict(overrides or {})
    ports: dict[str, int] = {}
    for index, sid in enumerate(ids):
        ports[sid] = int(overrides.get(sid, base + index))
    if len(set(ports.values())) != len(ports):
        collide = _find_port_collision(ports)
        raise ContractError(
            f"port map collision at port(s) {collide}; "
            f"adjust --port BASE or --source-port ID=PORT (map: {ports})"
        )
    return ports


def _find_port_collision(ports: dict[str, int]) -> list[int]:
    seen: dict[int, str] = {}
    collisions: set[int] = set()
    for sid, port in ports.items():
        if port in seen:
            collisions.add(port)
        seen[port] = sid
    return sorted(collisions)


def is_mpegts_payload(payload: bytes) -> bool:
    """True when the datagram is a whole number of TS packets, all sync'd."""
    if not payload or len(payload) % TS_PACKET_SIZE != 0:
        return False
    return all(
        payload[i] == TS_SYNC_BYTE for i in range(0, len(payload), TS_PACKET_SIZE)
    )


def is_private_ipv4(text: str) -> bool:
    """True for private or loopback IPv4 addresses (relay destination rule)."""
    try:
        ip = ipaddress.ip_address(text.strip("[]"))
    except ValueError:
        return False
    if ip.version != 4:
        return False
    return bool(ip.is_loopback or ip.is_private)


def check_total_bitrate(
    bitrates_kbps: Sequence[int | None],
    max_mbps: int = DEFAULT_MAX_LINK_MBPS,
) -> tuple[bool, float | None, str]:
    """Guard the sum of known source bitrates against the link budget.

    Sources with unknown bitrate (rtp passthrough, test) are excluded from the
    sum but reported. Returns ``(ok, total_mbps_or_None, message)``.
    """
    known = [int(b) for b in bitrates_kbps if b]
    unknown_count = sum(1 for b in bitrates_kbps if not b)
    total_mbps = round(sum(known) / 1000.0, 2) if known else None

    parts: list[str] = []
    if total_mbps is not None:
        parts.append(f"known total {total_mbps} Mbps of {max_mbps} Mbps budget")
    else:
        parts.append(f"no known-bitrate sources (budget {max_mbps} Mbps)")
    if unknown_count:
        parts.append(f"{unknown_count} source(s) with unknown bitrate excluded")
    message = "; ".join(parts)

    ok = total_mbps is None or total_mbps <= max_mbps
    if not ok:
        message += (
            f"; OVER BUDGET: reduce profiles/bitrate or destinations "
            f"(total {total_mbps} Mbps > {max_mbps} Mbps)"
        )
    return ok, total_mbps, message
