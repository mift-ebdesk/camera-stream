"""thermal source: local V4L2 capture encoded to H.264."""

from __future__ import annotations

from typing import Any

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst

from sources.base import Source
from core.config import ThermalConfig


class ThermalSource(Source):
    id = "thermal"

    def __init__(self, config: ThermalConfig) -> None:
        self.config = config
        self.encoder = self._choose_encoder(config.encoder)

    @staticmethod
    def _choose_encoder(requested: str) -> str:
        if requested == "x264enc":
            if Gst.ElementFactory.find("x264enc") is None:
                raise RuntimeError("thermal encoder 'x264enc' is not installed.")
            return "x264enc"
        if requested == "nvv4l2h264enc":
            if Gst.ElementFactory.find("nvv4l2h264enc") is None:
                raise RuntimeError(
                    "thermal encoder 'nvv4l2h264enc' is not installed; "
                    "use --thermal-encoder x264enc or auto."
                )
            if Gst.ElementFactory.find("nvvidconv") is None:
                raise RuntimeError("'nvvidconv' is required for nvv4l2h264enc.")
            return "nvv4l2h264enc"
        if (
            Gst.ElementFactory.find("nvv4l2h264enc") is not None
            and Gst.ElementFactory.find("nvvidconv") is not None
        ):
            return "nvv4l2h264enc"
        if Gst.ElementFactory.find("x264enc") is not None:
            return "x264enc"
        raise RuntimeError(
            "no H.264 encoder available; install x264enc or nvv4l2h264enc."
        )

    def describe(self) -> dict[str, Any]:
        cfg = self.config
        return {
            "kind": "v4l2",
            "camera": cfg.camera,
            "profile": cfg.profile,
            "device": cfg.device,
            "capture_width": cfg.capture_width,
            "capture_height": cfg.capture_height,
            "width": cfg.output_width,
            "height": cfg.output_height,
            "fps": cfg.fps,
            "bitrate_kbps": cfg.bitrate_kbps,
            "gop": cfg.gop,
            "encoder": self.encoder,
        }

    def pipeline_head(self) -> str:
        cfg = self.config
        device = cfg.device.replace('"', '\\"')
        raw = (
            f'v4l2src device="{device}" '
            f"! video/x-raw,width={cfg.capture_width},height={cfg.capture_height},"
            f"framerate={cfg.fps}/1 "
            "! videoconvert ! videoscale "
            f"! video/x-raw,width={cfg.output_width},height={cfg.output_height},"
            "format=I420"
        )
        if self.encoder == "x264enc":
            encode = (
                " ! x264enc tune=zerolatency speed-preset=veryfast bframes=0 "
                f"key-int-max={cfg.gop} bitrate={cfg.bitrate_kbps} "
                "! video/x-h264,stream-format=byte-stream,alignment=au"
            )
        else:
            # Untested on hardware: Jetson NVMM path.
            encode = (
                " ! nvvidconv ! video/x-raw(memory:NVMM),format=NV12 "
                f"! nvv4l2h264enc bitrate={cfg.bitrate_kbps * 1000} "
                f"iframeinterval={cfg.gop} insert-sps-pps=true "
                "enable-max-performance=true"
            )
        return f"{raw}{encode} ! h264parse config-interval=1"
