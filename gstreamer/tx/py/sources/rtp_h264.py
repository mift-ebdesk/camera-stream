"""go2 source: RTP/H.264 multicast from the robot, passthrough to MPEG-TS."""

from __future__ import annotations

from typing import Any

from sources.base import Source
from core.config import Go2Config


class Go2RtpSource(Source):
    id = "go2"

    def __init__(self, config: Go2Config) -> None:
        self.config = config

    def describe(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "kind": "rtp_h264",
            "address": self.config.address,
            "source_port": self.config.source_port,
            "latency_ms": self.config.latency_ms,
            "passthrough": True,
        }
        if self.config.interface:
            data["interface"] = self.config.interface
        return data

    def pipeline_head(self) -> str:
        cfg = self.config
        udpsrc = (
            f"udpsrc address={cfg.address} port={cfg.source_port} "
            f"buffer-size={cfg.buffer_size}"
        )
        if cfg.interface:
            udpsrc += f" multicast-iface={cfg.interface}"
        caps = (
            "application/x-rtp,media=video,clock-rate=90000,"
            "encoding-name=H264,payload=96"
        )
        return (
            f"{udpsrc} ! {caps} "
            f"! rtpjitterbuffer latency={cfg.latency_ms} drop-on-latency=true "
            "! rtph264depay "
            "! h264parse config-interval=1"
        )
