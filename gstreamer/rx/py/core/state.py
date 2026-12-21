"""Lifecycle and bus monitoring for per-source receive pipelines."""

from __future__ import annotations

import time
from typing import Any

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst

from core.pipeline import build_pipeline


class ReceiveRuntime:
    def __init__(
        self, source: str, bind: str, port: int, headless: bool, record: str | None
    ) -> None:
        self.source = source
        self.recording = record is not None
        self.pipeline = build_pipeline(source, bind, port, headless, record)
        self.started_at = time.monotonic()
        self.buffers = 0
        self.last_report = self.started_at
        self.error: str | None = None
        self.pipeline.set_state(Gst.State.PLAYING)
        parser = self.pipeline.get_by_name(f"h264-parser-{source}")
        if parser is not None:
            pad = parser.get_static_pad("src")
            if pad is not None:
                pad.add_probe(Gst.PadProbeType.BUFFER, self._count_buffer)

    def _count_buffer(self, _pad: Gst.Pad, _info: Gst.PadProbeInfo) -> Gst.PadProbeReturn:
        self.buffers += 1
        return Gst.PadProbeReturn.OK

    def poll(self) -> tuple[str | None, str | None]:
        bus = self.pipeline.get_bus()
        message = bus.pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
        if message is None:
            return None, None
        if message.type == Gst.MessageType.ERROR:
            error, debug = message.parse_error()
            detail = error.message if error else "unknown GStreamer error"
            if debug:
                detail += f" ({debug})"
            self.error = detail
            return "error", detail
        return "eos", "input stream ended"

    def stats(self) -> str:
        elapsed = max(time.monotonic() - self.started_at, 0.001)
        return f"{self.source}: {self.buffers / elapsed:.1f} buffers/s ({self.buffers} buffers)"

    def stop(self) -> None:
        if self.recording:
            self.pipeline.send_event(Gst.Event.new_eos())
            bus = self.pipeline.get_bus()
            bus.timed_pop_filtered(3 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        self.pipeline.set_state(Gst.State.NULL)
