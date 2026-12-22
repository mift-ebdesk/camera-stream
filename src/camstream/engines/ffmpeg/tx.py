"""ffmpeg TX builder: contract-exact argv per (source, destinations).

One process per source; a single encode feeds N destinations via the tee
muxer (CONTRACT rule: "multi-unicast uses one encode and duplicates
packets"). Contract tail is assembled here and nowhere else:
``-f mpegts -muxdelay 0 udp://IP:PORT?pkt_size=1316`` (+ ``broadcast=1``).

Not supported on this engine (honest limitation, see docs/ffmpeg-engine.md):
``rtp`` sources — they need the gstreamer engine's passthrough path.
"""

from __future__ import annotations

from typing import Sequence

from camstream.cameras import ResolvedProfile
from camstream.spec import SourceSpec, TxSpec

FFMPEG = "ffmpeg"


class TxArgvError(Exception):
    """A source cannot be expressed on the ffmpeg engine."""


def udp_output_url(ip: str, port: int, broadcast: bool = False) -> str:
    params = ["pkt_size=1316"]
    if broadcast:
        params.append("broadcast=1")
    return f"udp://{ip}:{port}?" + "&".join(params)


def input_args(source: SourceSpec, resolved: ResolvedProfile) -> list[str]:
    """Realtime input block for one source."""
    if source.type == "test" or source.fake:
        size = source.size or f"{resolved.output_width}x{resolved.output_height}"
        rate = resolved.fps
        return ["-re", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate={rate}"]
    if source.type == "v4l2":
        args = ["-f", "v4l2"]
        args += [
            "-video_size",
            f"{resolved.capture_width}x{resolved.capture_height}",
            "-framerate",
            str(resolved.fps),
        ]
        device = source.device or source.camera
        if not device:
            raise TxArgvError(
                f"v4l2 source {source.id!r} has no device or camera profile"
            )
        args += ["-i", device]
        return args
    if source.type == "rtp":
        raise TxArgvError(
            f"rtp source {source.id!r} is not supported by the ffmpeg engine: "
            f"RTP/H.264 passthrough requires the gstreamer engine "
            f"(--engine gst)"
        )
    raise TxArgvError(f"unknown source type {source.type!r}")


def encode_args(resolved: ResolvedProfile) -> list[str]:
    """H.264 encode block, flag-for-flag identical to the legacy contract.

    Verified legacy parity markers: ``libx264``, ``-pix_fmt yuv420p``,
    ``-g <gop>``, ``-bf 0``, ``-map 0:v:0``, ``pkt_size=1316``.
    """
    kbps = resolved.bitrate_kbps
    return [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-tune",
        "zerolatency",
        "-bf",
        "0",
        "-sc_threshold",
        "0",
        "-pix_fmt",
        "yuv420p",
        "-g",
        str(resolved.gop),
        "-b:v",
        f"{kbps}k",
        "-maxrate",
        f"{kbps}k",
        "-bufsize",
        f"{kbps * 2}k",
    ]


def output_args(destinations: Sequence[tuple[str, int]], broadcast: bool) -> list[str]:
    """MPEG-TS contract tail for one or many destinations (tee muxer)."""
    urls = [
        udp_output_url(ip, port, broadcast=broadcast) for ip, port in destinations
    ]
    if len(urls) == 1:
        return ["-map", "0:v:0", "-an", "-f", "mpegts", "-muxdelay", "0", urls[0]]
    tee_stream = "|".join(f"[f=mpegts:onfail=ignore]{url}" for url in urls)
    return ["-map", "0:v:0", "-an", "-f", "tee", tee_stream]


def common_flags() -> list[str]:
    return ["-hide_banner", "-loglevel", "warning", "-nostats", "-progress", "pipe:1"]


def build_tx_argv(
    source: SourceSpec,
    resolved: ResolvedProfile,
    destinations: Sequence[tuple[str, int]],
    broadcast: bool = False,
) -> list[str]:
    """The exact argv one TX process is spawned with."""
    return [
        FFMPEG,
        *common_flags(),
        *input_args(source, resolved),
        *encode_args(resolved),
        *output_args(destinations, broadcast),
    ]


def describe_tx_processes(spec: TxSpec) -> list[tuple[str, list[str]]]:
    """All TX processes for a spec, as (name, argv) pairs, in start order.

    Used by the engine to spawn AND by ``--dry-run --print-argv`` — the two
    cannot drift because both go through this function.
    """
    processes: list[tuple[str, list[str]]] = []
    for source in spec.sources:
        resolved = spec.resolved_profiles.get(source.id)
        if resolved is None:
            # test / fake sources encode with built-in hd defaults
            from camstream.cameras import resolve_profile

            resolved = resolve_profile(None, "hd")
        dests: list[tuple[str, int]] = []
        for dest in spec.destinations:
            port = dest.port if dest.port is not None else spec.port_map[source.id]
            dests.append((dest.ip, port))
        name = f"tx:{source.id}"
        processes.append((name, build_tx_argv(source, resolved, dests, spec.broadcast)))
    return processes
