"""GStreamer RX pipeline builders — caps fixed per the legacy caps fix
(`video/mpegts,systemstream=true` matching tsdemux sink caps).

One output mode per source pipeline (record XOR display/headless), matching
legacy gst RX; the ffmpeg engine provides the combined display+record path.
`tsdemux` -> parser uses the parser's delayed-linking support in parse_launch.
"""

from __future__ import annotations

from pathlib import Path

COUNTER_ELEMENT = "h264parse"


def describe_rx_pipeline(
    port: int,
    bind: str,
    display: bool,
    record_path: Path | None,
) -> str:
    address = f"address={bind} " if bind and bind != "0.0.0.0" else ""
    head = (
        f"udpsrc {address}port={port} buffer-size=524288 "
        'caps="video/mpegts,systemstream=true" '
        "! tsdemux ! h264parse config-interval=1"
    )
    if record_path is not None:
        return f"{head} ! mp4mux ! filesink location={record_path}"
    if display:
        return f"{head} ! decodebin ! videoconvert ! autovideosink sync=false"
    return f"{head} ! fakesink"


def record_path_for(source_id: str, template: str | None, record_dir: Path) -> Path | None:
    if not template:
        return None
    return record_dir / template.replace("{source}", source_id)
