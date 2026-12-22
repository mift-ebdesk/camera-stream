"""GStreamer TX pipeline builders.

Contract tail (mpegtsmux alignment=7 -> udpsink) comes from gstcommon only.
`h264parse` carries the counter-element placeholder so handles can attach a
buffer probe without parsing the pipeline string themselves.
"""

from __future__ import annotations

from typing import Sequence

from camstream.cameras import ResolvedProfile
from camstream.spec import SourceSpec, TxSpec

from .gstcommon import contract_tail, resolve_encoder, require_encoder

COUNTER_ELEMENT = "h264parse"  # placeholder name consumed by GstSourceHandle

# Output alignment: one buffer = one access unit (picture). Without this,
# NAL-aligned passthrough streams (rtp) yield ~2 buffers per picture and the
# fps statistic counts NAL units, not pictures.
AU_OUT = "video/x-h264,stream-format=byte-stream,alignment=au"


def _parse_tail(counter=True) -> str:
    if counter:
        return f"{COUNTER_ELEMENT} config-interval=1"
    return "h264parse config-interval=1"


def x264_branch(resolved: ResolvedProfile) -> str:
    return (
        f"x264enc tune=zerolatency speed-preset=veryfast bframes=0 "
        f"key-int-max={resolved.gop} bitrate={resolved.bitrate_kbps} "
        f"! video/x-h264,stream-format=byte-stream,alignment=au "
        f"! {_parse_tail()}"
    )


def nv_branch(resolved: ResolvedProfile) -> str:
    # nvv4l2h264enc bitrate is in bits/s (not kbps)
    return (
        f"nvvidconv ! video/x-raw(memory:NVMM),format=NV12 "
        f"! nvv4l2h264enc bitrate={resolved.bitrate_kbps * 1000} "
        f"iframeinterval={resolved.gop} insert-sps-pps=true "
        f"enable-max-performance=true ! {_parse_tail()}"
    )


def describe_tx_pipeline(
    source: SourceSpec,
    resolved: ResolvedProfile,
    encoder_request: str | None,
    destinations: Sequence[tuple[str, int]],
    broadcast: bool = False,
) -> str:
    """Launch string for one TX source. Raises EngineInitError when the
    resolved encoder element is missing (actionable hint)."""
    tail = contract_tail(destinations, broadcast)
    encoder = resolve_encoder(encoder_request or "auto")
    require_encoder(encoder)

    if source.type == "test" or source.fake:
        return (
            f"videotestsrc is-live=true "
            f"! video/x-raw,width={resolved.output_width},"
            f"height={resolved.output_height},framerate={resolved.fps}/1 "
            f"! videoconvert ! {x264_branch(resolved)} ! {AU_OUT} ! {tail}"
        )
    if source.type == "v4l2":
        device = source.device or source.camera
        cap = (
            f"video/x-raw,width={resolved.capture_width},"
            f"height={resolved.capture_height},framerate={resolved.fps}/1"
        )
        scale = (
            f"videoconvert ! videoscale "
            f"! video/x-raw,width={resolved.output_width},"
            f"height={resolved.output_height},format=I420 ! "
        )
        body = (
            f"v4l2src device={device} ! {cap} ! {scale}"
            + (nv_branch(resolved) if encoder == "nvv4l2h264enc" else x264_branch(resolved))
        )
        return f"{body} ! {AU_OUT} ! {tail}"
    if source.type == "rtp":
        iface = f" multicast-iface={source.iface}" if source.iface else ""
        return (
            f"udpsrc address={source.address} port={source.port}{iface} "
            f"buffer-size=524288 "
            f"! application/x-rtp,media=video,clock-rate=90000,"
            f"encoding-name=H264,payload=96 "
            f"! rtpjitterbuffer latency={source.latency_ms} drop-on-latency=true "
            f"! rtph264depay ! {_parse_tail()} ! {AU_OUT} ! {tail}"
        )
    raise ValueError(f"unknown source type {source.type!r}")


def describe_tx_processes(spec: TxSpec) -> list[tuple[str, str]]:
    """All TX pipelines for a spec as (name, launch-string) pairs."""
    processes: list[tuple[str, str]] = []
    for source in spec.sources:
        resolved = spec.resolved_profiles.get(source.id)
        if resolved is None:
            from camstream.cameras import resolve_profile

            resolved = resolve_profile(None, "hd")
        destinations: list[tuple[str, int]] = []
        for dest in spec.destinations:
            port = dest.port if dest.port is not None else spec.port_map[source.id]
            destinations.append((dest.ip, port))
        name = f"tx:{source.id}"
        launch = describe_tx_pipeline(
            source,
            resolved,
            source.encoder,
            destinations,
            spec.broadcast,
        )
        processes.append((name, launch))
    return processes
