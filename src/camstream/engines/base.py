"""Engine protocol, handle lifecycle, and engine detection.

The interface is intentionally minimal and extracted from the two real
engines (ARCHITECTURE D5) — no speculative generality:

    Engine.build_tx(TxSpec) -> Handle     # one handle per active source set
    Engine.build_rx(RxSpec) -> Handle

A ``Handle`` owns its pipelines/processes: start, stop, status snapshots and
termination. Supervision, statistics and relay live in ``camstream.runtime``
(milestones M2/M3), not inside engines.
"""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:  # annotation-only; avoids the spec <-> engines import cycle
    from camstream.spec import RxSpec, TxSpec


@runtime_checkable
class Handle(Protocol):
    """A started, stoppable piece of media work owned by one engine."""

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def status(self) -> dict[str, Any]: ...

    def wait(self, timeout: float | None = None) -> int: ...


@runtime_checkable
class Engine(Protocol):
    """Role-to-pipeline builder implementing the wire contract."""

    name: str

    def build_tx(self, spec: TxSpec) -> Handle: ...

    def build_rx(self, spec: RxSpec) -> Handle: ...


def _gst_available() -> bool:
    try:
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gst  # noqa: F401  (import proves bindings)

        Gst.init(None)
        return True
    except Exception:
        return False


def detect_engine(requested: str = "auto") -> str:
    """Resolve 'auto|gst|ffmpeg' to a concrete engine name.

    Raises ConfigError-style ``EngineUnavailable`` with an install hint when a
    specifically requested engine is missing, or when 'auto' finds neither.
    """
    if requested == "auto":
        if _gst_available():
            return "gst"
        if shutil.which("ffmpeg"):
            return "ffmpeg"
        raise EngineUnavailable(
            "no engine available\n"
            "  install GStreamer (apt: gstreamer1.0-tools gstreamer1.0-plugins-good\n"
            "  gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly) or ffmpeg\n"
            "  (apt: ffmpeg / winget: Gyan.FFmpeg), then run: camstream doctor"
        )
    if requested == "gst":
        if not _gst_available():
            raise EngineUnavailable(
                "GStreamer (PyGObject) unavailable\n"
                "  Ubuntu/Debian: sudo apt install python3-gi gir1.2-gstreamer-1.0\n"
                "  gstreamer1.0-plugins-{base,good,bad,ugly}\n"
                "  or run with --engine ffmpeg"
            )
        return "gst"
    if requested == "ffmpeg":
        if not shutil.which("ffmpeg"):
            raise EngineUnavailable(
                "ffmpeg not found on PATH\n"
                "  Ubuntu/Debian: sudo apt install ffmpeg\n"
                "  Windows: winget install Gyan.FFmpeg\n"
                "  or run with --engine gst"
            )
        return "ffmpeg"
    raise EngineUnavailable(
        f"unknown engine {requested!r}; valid: auto, gst, ffmpeg"
    )


class EngineUnavailable(Exception):
    """The requested engine is not usable, with an install hint."""
