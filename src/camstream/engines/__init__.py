"""Engine layer: role-to-pipeline builders behind one small interface.

Engines implement the wire contract (see contract.py / docs/CONTRACT.md);
everything shared (config, control, stats, relay) lives outside engines.

- gstreamer: primary engine (Jetson NVMM path), implemented in M3.
- ffmpeg:    subprocess argv engine, implemented in M2 (behavior baseline).
"""

from .base import Engine, Handle, detect_engine

__all__ = ["Engine", "Handle", "detect_engine"]
