"""ffmpeg RX builder: one process per source, single UDP bind.

Legacy RX ran ffplay (display) and ffmpeg (record) as separate processes,
which forced the documented ``port + 1`` local-bind workaround. v2 resolves
that: one ffmpeg process per source handles display (``-f sdl`` — decoded
inside the C process, never in Python), MP4 stream-copy recording, or both —
from the same single bind.

The UDP input always carries a socket ``timeout`` (M0 finding F2): without
it, a receiver blocked in recvfrom never consults the interrupt callback and
SIGINT shutdown hangs forever.
"""

from __future__ import annotations

from pathlib import Path

FFMPEG = "ffmpeg"


def udp_input_url(bind: str, port: int) -> str:
    return f"udp://{bind}:{port}?buffer_size=262144&timeout=2000000&reuse=1"


def common_flags() -> list[str]:
    # -y: recordings are runtime output; overwrite silently (no stdin prompt)
    return ["-hide_banner", "-loglevel", "warning", "-nostats", "-progress", "pipe:1", "-y"]


def build_rx_argv(
    source_id: str,
    bind: str,
    port: int,
    display: bool,
    record_path: Path | None,
) -> list[str]:
    argv = [FFMPEG, *common_flags(), "-i", udp_input_url(bind, port)]
    wrote_output = False
    if record_path is not None:
        argv += ["-map", "0:v:0", "-c", "copy", "-f", "mp4", str(record_path)]
        wrote_output = True
    if display:
        argv += ["-map", "0:v:0", "-f", "sdl", f"camstream: {source_id}"]
        wrote_output = True
    if not wrote_output:
        # headless without recording: consume and report, discard frames
        argv += ["-map", "0:v:0", "-c", "copy", "-f", "null", "-"]
    return argv


def record_path_for(
    source_id: str, template: str | None, record_dir: Path
) -> Path | None:
    """Resolve ``{source}`` in the record template under the record dir."""
    if not template:
        return None
    filename = template.replace("{source}", source_id)
    return record_dir / filename
