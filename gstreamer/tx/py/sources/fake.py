"""Fake source using videotestsrc for verification without camera hardware."""

from __future__ import annotations

from typing import Any

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst

from sources.base import Source


class FakeSource(Source):
    def __init__(
        self,
        source_id: str,
        width: int = 640,
        height: int = 360,
        fps: int = 30,
        bitrate_kbps: int = 1000,
        gop: int = 30,
    ) -> None:
        if Gst.ElementFactory.find("x264enc") is None:
            raise RuntimeError("fake source requires x264enc.")
        self.id = source_id
        self.width = width
        self.height = height
        self.fps = fps
        self.bitrate_kbps = bitrate_kbps
        self.gop = gop

    def describe(self) -> dict[str, Any]:
        return {
            "kind": "fake",
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "bitrate_kbps": self.bitrate_kbps,
            "gop": self.gop,
            "encoder": "x264enc",
        }

    def pipeline_head(self) -> str:
        return (
            "videotestsrc is-live=true pattern=smpte "
            f"! video/x-raw,width={self.width},height={self.height},"
            f"framerate={self.fps}/1 "
            "! videoconvert ! video/x-raw,format=I420 "
            "! x264enc tune=zerolatency speed-preset=veryfast bframes=0 "
            f"key-int-max={self.gop} bitrate={self.bitrate_kbps} "
            "! video/x-h264,stream-format=byte-stream,alignment=au "
            "! h264parse config-interval=1"
        )
