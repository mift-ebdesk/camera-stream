"""GStreamer source handle: one pipeline, polling supervision, pad-probe stats.

Supervision model: pipelines are driven without a GLib MainLoop — the handle
runs a light poll thread that pops bus messages (ERROR / EOS) and refreshes
stats from a pad-probe buffer counter. Restart policy: none (parity with the
ffmpeg engine).
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from .gstcommon import BufferCounter, require_gi_gst, unique_element_name

log = logging.getLogger("camstream.gst")

POLL_S = 0.5


class GstSourceHandle:
    """One GStreamer pipeline as a Handle (duck-compatible with CompositeHandle)."""

    def __init__(self, name: str, launch: str, counter_element: str | None):
        self.name = name
        self.launch = launch
        self._counter_element_name = counter_element
        self._pipeline = None
        self._counter = BufferCounter()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._state = "starting"
        self._error: str | None = None
        self._id = id(self)

    # -- lifecycle -------------------------------------------------------------

    def start(self) -> None:
        _, Gst = require_gi_gst()
        # unique counter element name per handle instance
        launch = self.launch
        if self._counter_element_name:
            unique = unique_element_name(self._counter_element_name, str(self._id))
            launch = launch.replace(
                f"{self._counter_element_name} ",
                f"{self._counter_element_name} name={unique} ",
                1,
            )
            self._counter_element_name = unique
        self._pipeline = Gst.parse_launch(launch)
        if self._counter_element_name:
            element = self._pipeline.get_by_name(self._counter_element_name)
            if element is not None:
                pad = element.get_static_pad("src") or element.get_static_pad("sink")
                if pad is not None:
                    pad.add_probe(Gst.PadProbeType.BUFFER, self._counter.probe, None)
        ret = self._pipeline.set_state(Gst.State.PLAYING)
        if ret == Gst.StateChangeReturn.FAILURE:
            self._state = "failed"
            self._error = "pipeline refused to reach PLAYING (element/negotiation error)"
            log.error("%s: %s", self.name, self._error)
            return
        self._thread = threading.Thread(
            target=self._monitor, name=f"gst-{self.name}", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._pipeline is not None:
            _, Gst = require_gi_gst()
            self._pipeline.set_state(Gst.State.NULL)
        if self._thread:
            self._thread.join(timeout=2.0)

    def wait(self, timeout: float | None = None) -> int | None:
        if self._thread:
            self._thread.join(timeout=timeout)
        return 0 if self._state != "failed" else 1

    # -- monitor -----------------------------------------------------------------

    def _monitor(self) -> None:
        _, Gst = require_gi_gst()
        bus = self._pipeline.get_bus()
        while not self._stop_event.is_set():
            message = bus.pop_filtered(
                Gst.MessageType.ERROR | Gst.MessageType.EOS | Gst.MessageType.STREAM_STATUS
            )
            if message is not None:
                if message.type == Gst.MessageType.ERROR:
                    error, debug = message.parse_error()
                    with self._lock:
                        self._state = "failed"
                        self._error = f"{error.message} ({debug})" if debug else str(error.message)
                    log.error("%s: %s", self.name, self._error)
                    return
                if message.type == Gst.MessageType.EOS:
                    with self._lock:
                        self._state = "exited"
                        self._error = "end-of-stream"
                    return
                # STREAM_STATUS messages are informational here
            # refresh state from the pipeline itself (negotiation delays etc.)
            _, state, _pending = self._pipeline.get_state(0)
            if state == Gst.State.PLAYING:
                with self._lock:
                    if self._state in ("starting",):
                        self._state = "running"
            self._stop_event.wait(POLL_S)

    # -- introspection -----------------------------------------------------------

    def status(self) -> dict[str, Any]:
        with self._lock:
            state = self._state
            error = self._error
        stats = self._counter.stats()
        return {
            "name": self.name,
            "state": state,
            "exit_code": 1 if state == "failed" else None,
            "stats": stats,
            "stderr_tail": [error] if error else [],
            "argv": [self.launch],
        }
