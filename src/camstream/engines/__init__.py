"""Engine layer: role-to-pipeline builders behind one small interface.

Engines implement the wire contract (see contract.py / docs/CONTRACT.md);
everything shared (config, control, stats, relay) lives outside engines.

- gstreamer: primary engine (Jetson NVMM path), implemented in M3.
- ffmpeg:    subprocess argv engine (M2, behavior baseline).

Use :func:`engine_for` to resolve a concrete engine; unavailable engines
raise :class:`EngineUnavailable` with an actionable hint.
"""

from .base import Engine, EngineUnavailable, Handle, detect_engine


def engine_for(name: str):
    """Resolve a concrete engine name (from spec.engine) to an instance."""
    if name == "gst":
        raise EngineUnavailable(
            "gstreamer engine lands in M3 — see tasks/m3-gstreamer-control.md; "
            "use --engine ffmpeg meanwhile"
        )
    if name == "ffmpeg":
        from camstream.engines.ffmpeg import FfmpegEngine

        return FfmpegEngine()
    raise EngineUnavailable(
        f"unknown engine {name!r}; valid: auto, gst, ffmpeg"
    )


__all__ = ["Engine", "EngineUnavailable", "Handle", "detect_engine", "engine_for"]
