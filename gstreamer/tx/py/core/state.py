"""TX state machine and per-source pipeline runtime."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst

from core.config import OutputPlan
from core.pipeline import build_pipeline
from sources.base import Source

KNOWN_SOURCE_IDS = ("go2", "thermal")


class SourceRuntime:
    def __init__(self, source: Source, output: OutputPlan) -> None:
        self.source = source
        self.output = output
        self.pipeline: Gst.Pipeline | None = None
        self.status = "idle"
        self.error: str | None = None

    def _shutdown_pipeline(self) -> None:
        pipeline = self.pipeline
        self.pipeline = None
        if pipeline is not None:
            try:
                pipeline.set_state(Gst.State.NULL)
            except Exception:
                pass

    def start(self) -> None:
        self._shutdown_pipeline()
        self.status = "starting"
        self.error = None
        pipeline = build_pipeline(self.source, self.output)
        result = pipeline.set_state(Gst.State.PLAYING)
        if result == Gst.StateChangeReturn.FAILURE:
            try:
                pipeline.set_state(Gst.State.NULL)
            except Exception:
                pass
            self.status = "error"
            self.error = "pipeline failed to start"
            raise RuntimeError(self.error)
        self.pipeline = pipeline
        self.status = "streaming"

    def stop(self) -> None:
        self._shutdown_pipeline()
        self.status = "idle"
        self.error = None

    def check_bus(self) -> str | None:
        pipeline = self.pipeline
        if pipeline is None:
            return None
        bus = pipeline.get_bus()
        if bus is None:
            return None
        message = bus.pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
        if message is None:
            return None
        if message.type == Gst.MessageType.ERROR:
            err, debug = message.parse_error()
            text = err.message if err is not None else str(err)
            if debug:
                text = f"{text} ({debug})"
        else:
            text = "pipeline reached EOS"
        self._shutdown_pipeline()
        self.status = "error"
        self.error = text
        return text


class TxState:
    def __init__(
        self,
        sources: dict[str, Source],
        outputs: dict[str, OutputPlan],
        grace_seconds: float = 5.0,
        unavailable: dict[str, str] | None = None,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self.sources = dict(sources)
        self.outputs = dict(outputs)
        self.runtimes = {
            source_id: SourceRuntime(source, self.outputs[source_id])
            for source_id, source in self.sources.items()
        }
        self.grace_seconds = max(0.0, float(grace_seconds))
        self.grace_deadline: float | None = None
        self.unavailable = dict(unavailable or {})
        self._log = log or (lambda message: print(message, flush=True))

    @property
    def configured(self) -> list[str]:
        return [sid for sid in KNOWN_SOURCE_IDS if sid in self.sources]

    def _active_locked(self) -> list[str]:
        return [
            sid
            for sid in KNOWN_SOURCE_IDS
            if sid in self.runtimes and self.runtimes[sid].status == "streaming"
        ]

    def _status_payload_locked(self) -> dict[str, Any]:
        streams: dict[str, Any] = {}
        for sid in KNOWN_SOURCE_IDS:
            if sid in self.sources:
                info: dict[str, Any] = {"available": True}
                info.update(self.sources[sid].describe())
                info.update(self.outputs[sid].describe())
                runtime = self.runtimes[sid]
                info["status"] = runtime.status
                if runtime.error:
                    info["error"] = runtime.error
                streams[sid] = info
            else:
                streams[sid] = {
                    "available": False,
                    "status": "unavailable",
                    "message": self.unavailable.get(
                        sid, f"source '{sid}' is not configured"
                    ),
                }
        active = self._active_locked()
        return {
            "event": "status",
            "state": "streaming" if active else "idle",
            "active": active,
            "streams": streams,
        }

    def status_payload(self) -> dict[str, Any]:
        with self._lock:
            return self._status_payload_locked()

    def top_state(self) -> str:
        with self._lock:
            return "streaming" if self._active_locked() else "idle"

    def select(self, requested: list[str]) -> dict[str, Any]:
        with self._lock:
            self.grace_deadline = None
            requested_ids = list(dict.fromkeys(requested))
            stopped: list[str] = []
            started: list[str] = []
            errors: list[dict[str, Any]] = []

            for sid in KNOWN_SOURCE_IDS:
                runtime = self.runtimes.get(sid)
                if runtime is None:
                    continue
                if sid not in requested_ids and runtime.status != "idle":
                    was_active = runtime.status in ("streaming", "starting")
                    runtime.stop()
                    if was_active:
                        stopped.append(sid)

            for sid in requested_ids:
                runtime = self.runtimes.get(sid)
                if runtime is None:
                    errors.append(
                        {
                            "event": "error",
                            "code": "source_unavailable",
                            "source": sid,
                            "message": self.unavailable.get(
                                sid, f"source '{sid}' is not configured"
                            ),
                        }
                    )
                    continue
                if runtime.status == "streaming":
                    continue
                if runtime.status == "error":
                    runtime.stop()
                try:
                    runtime.start()
                    started.append(sid)
                except Exception as exc:
                    errors.append(
                        {
                            "event": "error",
                            "code": "source_error",
                            "source": sid,
                            "message": str(exc),
                        }
                    )
            return {"started": started, "stopped": stopped, "errors": errors}

    def _stop_all_locked(self) -> list[str]:
        self.grace_deadline = None
        stopped: list[str] = []
        for sid in KNOWN_SOURCE_IDS:
            runtime = self.runtimes.get(sid)
            if runtime is None or runtime.status == "idle":
                continue
            was_active = runtime.status in ("streaming", "starting")
            runtime.stop()
            if was_active:
                stopped.append(sid)
        return stopped

    def stop_all(self) -> dict[str, Any]:
        with self._lock:
            stopped = self._stop_all_locked()
            return {"stopped": stopped, "errors": []}

    def cancel_grace(self) -> None:
        with self._lock:
            self.grace_deadline = None

    def schedule_grace_stop(self, seconds: float | None = None) -> None:
        with self._lock:
            if not self._active_locked():
                self.grace_deadline = None
                return
            delay = self.grace_seconds if seconds is None else max(0.0, float(seconds))
            if delay <= 0:
                self._stop_all_locked()
            else:
                self.grace_deadline = time.monotonic() + delay

    def poll(self) -> list[dict[str, Any]]:
        """Poll running pipelines and timers; return events for the controller."""
        with self._lock:
            events: list[dict[str, Any]] = []
            changed = False
            for sid in KNOWN_SOURCE_IDS:
                runtime = self.runtimes.get(sid)
                if runtime is None or runtime.status != "streaming":
                    continue
                error = runtime.check_bus()
                if error:
                    events.append(
                        {
                            "event": "error",
                            "code": "source_error",
                            "source": sid,
                            "message": error,
                        }
                    )
                    changed = True
            if (
                self.grace_deadline is not None
                and time.monotonic() >= self.grace_deadline
            ):
                self._log("[tx] control grace expired; stopping streams")
                self._stop_all_locked()
                changed = True
            if changed:
                events.append(self._status_payload_locked())
            return events

    def shutdown(self) -> None:
        with self._lock:
            self.grace_deadline = None
            for runtime in self.runtimes.values():
                runtime.stop()
