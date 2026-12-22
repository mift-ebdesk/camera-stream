"""Shared GStreamer helpers: availability, contract tail, buffer counters.

The contract tail lives HERE and nowhere else (M3 sheet): every TX pipeline
ends in ``mpegtsmux alignment=7 ! udpsink ...`` — alignment 7 produces
7 x 188 = 1316-byte TS datagrams, matching ``pkt_size=1316``.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Sequence


def require_gi_gst():
    """Import PyGObject and initialize GStreamer, with install hints."""
    try:
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gst

        Gst.init(None)
        return gi, Gst
    except Exception as exc:  # ImportError, version error, init failure
        raise EngineInitError(
            "GStreamer (PyGObject) unavailable\n"
            "  Ubuntu/Debian: sudo apt install python3-gi gir1.2-gstreamer-1.0\n"
            "  gstreamer1.0-plugins-{base,good,bad,ugly} gstreamer1.0-libav\n"
            "  or run with --engine ffmpeg"
        ) from exc


class EngineInitError(Exception):
    """GStreamer could not be initialized, with an install hint."""


def element_available(name: str) -> bool:
    """True when a GStreamer element factory exists (probe by make+NULL)."""
    try:
        _, Gst = require_gi_gst()
    except EngineInitError:
        return False
    element = Gst.ElementFactory.make(name, None)
    if element is None:
        return False
    element.set_state(Gst.State.NULL)  # nothing was ever PLAYING
    return True


def resolve_encoder(encoder: str) -> str:
    """Apply the --encoder rule: 'auto' picks NVMM hardware when present."""
    if encoder in ("x264enc", "libx264"):
        return "x264enc"
    if encoder == "nvv4l2h264enc":
        return "nvv4l2h264enc"
    # auto
    if element_available("nvv4l2h264enc") and element_available("nvvidconv"):
        return "nvv4l2h264enc"
    return "x264enc"


def require_encoder(encoder_resolved: str) -> None:
    if not element_available(encoder_resolved):
        hint = (
            "install gstreamer1.0-plugins-ugly (apt) / Gyan.FFmpeg-extra?"
            if encoder_resolved == "x264enc"
            else "nvv4l2h264enc needs Jetson JetPack GStreamer plugins; "
            "this host reports it unavailable"
        )
        raise EngineInitError(
            f"GStreamer element {encoder_resolved!r} not found: {hint}"
        )


def contract_tail(destinations: Sequence[tuple[str, int]], broadcast: bool = False) -> str:
    """mpegtsmux + udpsink(s) for one or many destinations (single encode)."""
    tail = "mpegtsmux alignment=7"
    if len(destinations) == 1:
        ip, port = destinations[0]
        return f"{tail} ! udpsink host={ip} port={port} sync=false"
    # multi-unicast / broadcast-to-one: tee per destination, single encode
    branches = " ".join(
        f"t. ! queue ! udpsink host={ip} port={port} sync=false"
        for ip, port in destinations
    )
    return f"{tail} ! tee name=t {branches}"


class BufferCounter:
    """Pad probe counting buffers + recent timestamps -> frame count and fps."""

    def __init__(self, max_samples: int = 60):
        self.count = 0
        self._times: deque[float] = deque(maxlen=max_samples)
        self._lock = threading.Lock()

    def probe(self, pad, info, user_data=None):  # Gst pad probe signature
        with self._lock:
            self.count += 1
            self._times.append(time.monotonic())
        from gi.repository import Gst

        return Gst.PadProbeReturn.OK

    def stats(self) -> dict:
        with self._lock:
            times = list(self._times)
            frame = self.count
        fps: float | None = None
        if len(times) >= 2:
            span = times[-1] - times[0]
            if span > 0.2:
                fps = round((len(times) - 1) / span, 1)
        return {"frame": frame, "fps": fps}


def unique_element_name(base: str, token: str) -> str:
    safe = "".join(ch if ch.isalnum() else "_" for ch in token)
    return f"{base}_{safe}"
