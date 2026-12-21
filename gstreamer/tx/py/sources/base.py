"""Source interface for the GStreamer TX engine."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Source(ABC):
    """A camera source that produces an H.264 elementary stream."""

    id: str = ""

    @abstractmethod
    def describe(self) -> dict[str, Any]:
        """Return metadata used in status events and dry-run output."""

    @abstractmethod
    def pipeline_head(self) -> str:
        """Return the GStreamer description up to (and including) h264parse."""
